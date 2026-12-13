"""The app's database, %LOCALAPPDATA%\\PatternManager\\library.db (spec 10.4). It holds only what can't be read back
from the library folder: ratings, tags and notes; the IDs given to imported and your own patterns; saved smart lists;
and what was found on the Deluge at the last read. Losing it loses ratings, which is why they are also copied to each
set's feedback.json (spec 4.4)."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time

from sm.patterns.settings import app_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, rating INTEGER DEFAULT 0, tags TEXT DEFAULT '',
                                 notes TEXT DEFAULT '', played INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS ids (hash TEXT PRIMARY KEY, id TEXT UNIQUE, source TEXT);
CREATE TABLE IF NOT EXISTS id_last (code TEXT PRIMARY KEY, n INTEGER);
CREATE TABLE IF NOT EXISTS smart (name TEXT PRIMARY KEY, query TEXT, builtin INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS deluge (path TEXT PRIMARY KEY, size INTEGER, mtime REAL, hash TEXT, kind TEXT,
                                   problem TEXT, data BLOB);
CREATE TABLE IF NOT EXISTS state (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS assign (hash TEXT PRIMARY KEY, genre TEXT, part TEXT);
CREATE TABLE IF NOT EXISTS verdict (key TEXT PRIMARY KEY, song TEXT, verdict TEXT, why TEXT,
                                    decided TEXT);
"""


class DB:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(app_dir(), "library.db")
        self.lock = threading.RLock()
        self.c = sqlite3.connect(self.path, check_same_thread=False)
        self.c.executescript(SCHEMA)
        self.c.commit()

    # ---------------------------------------------------------------- ratings, tags, notes
    def meta(self, key: str) -> dict:
        with self.lock:
            r = self.c.execute("SELECT rating, tags, notes, played FROM meta WHERE key=?", (key,)).fetchone()
        if not r:
            return {"rating": 0, "tags": [], "notes": "", "played": 0}
        return {"rating": r[0] or 0, "tags": [t for t in (r[1] or "").split(",") if t], "notes": r[2] or "",
                "played": r[3] or 0}

    def all_meta(self) -> dict:
        with self.lock:
            rows = self.c.execute("SELECT key, rating, tags, notes, played FROM meta").fetchall()
        return {k: {"rating": r or 0, "tags": [t for t in (tg or "").split(",") if t], "notes": n or "",
                    "played": p or 0} for k, r, tg, n, p in rows}

    def set_meta(self, key: str, rating=None, tags=None, notes=None):
        m = self.meta(key)
        if rating is not None:
            m["rating"] = int(rating)
        if tags is not None:
            m["tags"] = sorted({t.strip().lower() for t in tags if t.strip()})
        if notes is not None:
            m["notes"] = notes.strip()
        with self.lock:
            self.c.execute("INSERT OR REPLACE INTO meta (key, rating, tags, notes, played) VALUES (?,?,?,?,?)",
                           (key, m["rating"], ",".join(m["tags"]), m["notes"], m["played"]))
            self.c.commit()
        return m

    # ---------------------------------------------------------------- the verdict on a song's pattern (1.53)
    # Nigel, 12 Dec 2026: *request a pattern for a song, save it to the deluge, try it out, then either keep it
    # or delete it* and *give feedback such as: too busy, not enough percussion*. A verdict is "kept" or "gone",
    # with his own words for why. Keyed by pattern ID, like `meta`.
    #
    # A GONE pattern's row is the only thing left of it: the file has been moved to the library's trash, which
    # every scanner skips, so nothing can rebuild this from the disk. That is why `library.write_song_feedback`
    # copies it into the song's own feedback.json and the scan reads it back — the file is the copy that counts,
    # as tags.json is in Samples.
    def verdict(self, key: str) -> dict:
        with self.lock:
            r = self.c.execute("SELECT verdict, why, decided, song FROM verdict WHERE key=?", (key,)).fetchone()
        if not r:
            return {"verdict": "", "why": "", "decided": "", "song": ""}
        return {"verdict": r[0] or "", "why": r[1] or "", "decided": r[2] or "", "song": r[3] or ""}

    def all_verdicts(self) -> dict:
        with self.lock:
            rows = self.c.execute("SELECT key, verdict, why, decided, song FROM verdict").fetchall()
        return {k: {"verdict": v or "", "why": w or "", "decided": d or "", "song": sg or ""}
                for k, v, w, d, sg in rows}

    def verdicts_for(self, song: str) -> dict:
        with self.lock:
            rows = self.c.execute("SELECT key, verdict, why, decided FROM verdict WHERE song=?", (song,)).fetchall()
        return {k: {"verdict": v or "", "why": w or "", "decided": d or ""} for k, v, w, d in rows}

    def set_verdict(self, key: str, song: str, verdict: str, why: str = "", decided: str = ""):
        """verdict: "kept", "gone", or "" to take it back to undecided."""
        if not verdict:
            with self.lock:
                self.c.execute("DELETE FROM verdict WHERE key=?", (key,))
                self.c.commit()
            return {"verdict": "", "why": "", "decided": "", "song": song}
        row = (key, song, verdict, (why or "").strip(), decided or time.strftime("%Y-%m-%d %H:%M"))
        with self.lock:
            self.c.execute("INSERT OR REPLACE INTO verdict (key, song, verdict, why, decided) VALUES (?,?,?,?,?)",
                           row)
            self.c.commit()
        return {"verdict": row[2], "why": row[3], "decided": row[4], "song": song}

    # ---------------------------------------------------------------- IDs for imported and user patterns
    def id_for(self, h: str, code: str, source: str) -> str:
        """A stable ID per pattern content: IM0001, US0001 … numbers are never reused."""
        from sm import idfile
        path = getattr(self, "ids_path", None)       # Studio Manager 1.0: _Pattern Manager\ids.json (spec 13.2)
        with self.lock:
            r = self.c.execute("SELECT id FROM ids WHERE hash=?", (h,)).fetchone()
            if r and r[0].startswith(code):
                return r[0]
            kept, kept_last = idfile.read(path)
            k = kept.get(h)
            last = self.c.execute("SELECT n FROM id_last WHERE code=?", (code,)).fetchone()
            n = max((last[0] if last else 0), kept_last.get(code, 0))
            if k and k.startswith(code) and not self.c.execute("SELECT 1 FROM ids WHERE id=?", (k,)).fetchone():
                new = k                                  # the ID another PC gave this pattern
                n = max(n, idfile.split(k)[1])
            else:
                n = max(n, self.used.get(code, 0)) + 1
                new = f"{code}{n:04d}" if len(code) == 2 else f"{code}{n:03d}"    # 1.1: PCBS014
            self.c.execute("INSERT OR REPLACE INTO id_last (code, n) VALUES (?,?)", (code, n))
            self.c.execute("INSERT OR REPLACE INTO ids (hash, id, source) VALUES (?,?,?)", (h, new, source))
            self.c.commit()
            if path:
                mine = {hh: i for hh, i in self.c.execute("SELECT hash, id FROM ids")}
                idfile.save(path, mine, {c: nn for c, nn in self.c.execute("SELECT code, n FROM id_last")})
            return new

    used: dict = {}        # 1.1: the highest number per code among the library's own patterns (set by the scan)

    def next_ids(self, code: str, count: int = 1) -> list[str]:
        """1.1 (spec 11.4): the next free pattern IDs for a code (PCBS), without handing them out: for Request
        patterns. Claude writes them; the scan then sees them as used."""
        from sm import idfile
        _kept, kept_last = idfile.read(getattr(self, "ids_path", None))
        with self.lock:
            last = self.c.execute("SELECT n FROM id_last WHERE code=?", (code,)).fetchone()
        n = max(last[0] if last else 0, kept_last.get(code, 0), self.used.get(code, 0))
        return [f"{code}{n + i:03d}" for i in range(1, count + 1)]

    def note_used(self, used: dict):
        """1.1: the library's own IDs, so a number Claude used is never handed out again; kept in ids.json too."""
        from sm import idfile
        self.used = dict(used)
        path = getattr(self, "ids_path", None)
        with self.lock:
            for code, n in used.items():
                r = self.c.execute("SELECT n FROM id_last WHERE code=?", (code,)).fetchone()
                if not r or r[0] < n:
                    self.c.execute("INSERT OR REPLACE INTO id_last (code, n) VALUES (?,?)", (code, n))
            self.c.commit()
            if path:
                mine = {hh: i for hh, i in self.c.execute("SELECT hash, id FROM ids")}
                idfile.save(path, mine, {c: nn for c, nn in self.c.execute("SELECT code, n FROM id_last")})

    def rekey(self, old: str, new: str) -> bool:
        """1.58: move an imported pattern's ID and genre from the hash it had to the hash it has now. A MIDI
        drum import lands in the library's own rows, and DRUMS-3 replacing DRUMS-2 moved every row index, so
        the same file hashes differently - and both tables are keyed on that hash. Never overwrites: a new hash
        that already has its own ID or genre keeps them. -> whether anything moved."""
        from sm import idfile
        if not old or not new or old == new:
            return False
        path = getattr(self, "ids_path", None)
        with self.lock:
            moved = False
            if not self.c.execute("SELECT 1 FROM assign WHERE hash=?", (new,)).fetchone():
                moved |= self.c.execute("UPDATE assign SET hash=? WHERE hash=?", (new, old)).rowcount > 0
            if not self.c.execute("SELECT 1 FROM ids WHERE hash=?", (new,)).fetchone():
                moved |= self.c.execute("UPDATE ids SET hash=? WHERE hash=?", (new, old)).rowcount > 0
            self.c.commit()
            if moved and path:
                mine = {hh: i for hh, i in self.c.execute("SELECT hash, id FROM ids")}
                idfile.save(path, mine, {c: nn for c, nn in self.c.execute("SELECT code, n FROM id_last")})
        return moved

    # ---------------------------------------------------------------- genre and part of imported and kept patterns
    def assignment(self, h: str):
        with self.lock:
            r = self.c.execute("SELECT genre, part FROM assign WHERE hash=?", (h,)).fetchone()
        return (r[0], r[1]) if r else None

    def assign(self, h: str, genre: str, part: str):
        with self.lock:
            self.c.execute("INSERT OR REPLACE INTO assign (hash, genre, part) VALUES (?,?,?)", (h, genre, part))
            self.c.commit()

    # ---------------------------------------------------------------- smart lists
    def smart_lists(self) -> list[tuple[str, str]]:
        with self.lock:
            return self.c.execute("SELECT name, query FROM smart WHERE builtin=0 ORDER BY name").fetchall()

    def save_smart(self, name: str, query: str):
        with self.lock:
            self.c.execute("INSERT OR REPLACE INTO smart (name, query, builtin) VALUES (?,?,0)", (name, query))
            self.c.commit()

    def delete_smart(self, name: str):
        with self.lock:
            self.c.execute("DELETE FROM smart WHERE name=?", (name,))
            self.c.commit()

    # ---------------------------------------------------------------- the Deluge, as last read
    def save_deluge(self, files: list[dict], when: float, how: str):
        with self.lock:
            self.c.execute("DELETE FROM deluge")
            self.c.executemany("INSERT INTO deluge (path, size, mtime, hash, kind, problem, data) VALUES (?,?,?,?,?,?,?)",
                               [(f["path"], f["size"], f["mtime"], f.get("hash", ""), f.get("kind", ""),
                                 f.get("problem", ""), f.get("data", b"")) for f in files])
            self.set_state("deluge_read", json.dumps({"when": when, "how": how}))
            self.c.commit()

    def load_deluge(self) -> tuple[list[dict], dict]:
        with self.lock:
            rows = self.c.execute("SELECT path, size, mtime, hash, kind, problem, data FROM deluge ORDER BY path").fetchall()
        files = [dict(path=p, size=s, mtime=m, hash=h, kind=k, problem=pr, data=d or b"")
                 for p, s, m, h, k, pr, d in rows]
        try:
            info = json.loads(self.state("deluge_read") or "{}")
        except ValueError:
            info = {}
        return files, info

    # ---------------------------------------------------------------- small state
    def state(self, k: str) -> str | None:
        with self.lock:
            r = self.c.execute("SELECT v FROM state WHERE k=?", (k,)).fetchone()
        return r[0] if r else None

    def set_state(self, k: str, v: str):
        with self.lock:
            self.c.execute("INSERT OR REPLACE INTO state (k, v) VALUES (?,?)", (k, v))
            self.c.commit()

    def close(self):
        with self.lock:
            self.c.close()


def now() -> float:
    return time.time()
