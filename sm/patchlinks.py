"""The Patches section's ties to Studio Manager (spec 0.4, section 10).

- first_start(): copy the Patch Manager's database into Studio Manager on the first start (spec 10.2).
- SongLinks: what the Patches window asks about songs — which songs use a patch, the Songs smart lists, opening a
  card (spec 10.4).
"""
from __future__ import annotations

import os
import re
import sqlite3

from sm import genres

from sm.patches.library import db as pdb

SONG_SOUND = re.compile(r"^[A-Z]{2}\d{2}[A-Z]?$", re.I)     # PT01, PT01A: a sound saved under a song's ID


def old_db_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "PatchManager", "library.db")


def patch_manager_running() -> bool:
    try:
        import psutil
    except ImportError:
        return False
    for p in psutil.process_iter(["name"]):
        if (p.info.get("name") or "").lower() == "patchmanager.exe":
            return True
    return False


def needs_copy(new=None, old=None) -> bool:
    new, old = new or pdb.default_path(), old or old_db_path()
    return not os.path.exists(new) and os.path.exists(old)


def copy_db(new=None, old=None) -> int:
    """Copy the Patch Manager's database (SQLite's own backup, so a half-written file can't be copied).
    The Patch Manager's copy is left as it is. -> the number of patches in the copy."""
    new, old = new or pdb.default_path(), old or old_db_path()
    tmp = new + ".copying"
    if os.path.exists(tmp):
        os.remove(tmp)
    src = sqlite3.connect(f"file:{old}?mode=ro", uri=True)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
        n = dst.execute("SELECT COUNT(*) FROM patch").fetchone()[0]
    finally:
        dst.close(); src.close()
    os.replace(tmp, new)
    return n


class SongLinks:
    """Answers the Patches window's questions about songs, from the Songs section's cards."""

    def __init__(self, studio_fn, open_song=None, win=None):
        self.studio_fn = studio_fn            # -> the current Studio (rescans replace it)
        self.open_song_fn = open_song
        self.win = win                        # Studio Manager's window (1.1: song copies go on the cards)
        self.db = None                        # the Patches database, set when the window is built

    # songs (1.1, spec 15.3)
    def songs(self) -> list:
        return [(s.sid, s.label) for s in sorted(self._songs(), key=lambda s: s.sid)]

    def label(self, sid: str) -> str:
        st = self.studio_fn()
        s = st.song(sid) if st else None
        return s.label if s else sid

    def current_song(self) -> str:
        c = getattr(self.win, "current", None)
        return c[1] if c and c[0] == "song" else ""

    def made_copy(self, sid: str, path: str, origin_row: dict):
        """A patch song copy written in the app: its line on the song's card."""
        if self.win is not None:
            self.win.link_patch_copies(only=sid, origin={path: origin_row.get("pid", "")})

    def kept_song_sounds(self):
        """Get from synth kept song sounds: each joins its song's card."""
        if self.win is not None:
            self.win.link_patch_copies()

    def replaced(self, pairs) -> int:
        """1.67: a song copy replaced by a newer version (Sync 7000s took the Iridium's in). pairs: {old hash: new
        hash}. A card line on the old sound moves to the new one, rather than pointing at a sound that is gone while
        link_patch_copies adds a second line for the new one. -> lines moved."""
        st = self.studio_fn()
        if st is None or not pairs:
            return 0
        n = 0
        for song in st.songs:
            dirty = False
            for line in song.sounds():
                if line.get("hash") in pairs:
                    line["hash"] = pairs[line["hash"]]
                    line.pop("origin", None)          # follow_ids gives it the new sound's ID
                    dirty = True; n += 1
            if dirty:
                song.save()
        if n and self.win is not None and self.db is not None:
            from sm.patches.library import index as patch_index
            st.patches = patch_index.build(self.db)
            for song in st.songs:
                fixed = False
                for line in song.sounds():
                    if not line.get("origin") and line.get("hash"):
                        q = st.patch_by_hash(line["hash"])
                        if q:
                            line["origin"] = q["id"]; fixed = True
                if fixed:
                    song.save()
        return n

    def id_moves(self) -> tuple[dict, set]:
        """1.68.2: ({old song ID: the ID it is now}, {every ID with a card}), from Studio's history.txt - what a
        preset named by an old ID follows to its song."""
        st = self.studio_fn()
        if st is None:
            return {}, set()
        from sm.patterns.songmove import id_changes
        return id_changes(st.history(limit=10 ** 6)), {s.sid.upper() for s in st.songs}

    def _songs(self):
        st = self.studio_fn()
        return st.songs if st else []

    def using(self, pid: str, h: str = "") -> list:
        """[(song ID, 'PT01 Obsidian Current')] for the songs whose cards use the patch (by ID or sound hash)."""
        out = []
        for s in self._songs():
            if any((pid and x.get("origin") == pid) or (h and x.get("hash") == h) for x in s.sounds()):
                out.append((s.sid, s.label))
        return out

    def used(self) -> tuple[set, set]:
        ids, hashes = set(), set()
        for s in self._songs():
            for x in s.sounds():
                if x.get("origin"):
                    ids.add(x["origin"])
                if x.get("hash"):
                    hashes.add(x["hash"])
        return ids, hashes

    def counts(self, db) -> dict:
        """How many patches are in each Songs smart list: {'in': n, 'none': n, 'sounds': n}."""
        from sm.patches.library import ids as pids
        rows = [{"pid": pids.fmt(r["code"], r["num"]) if r["code"] else "", "hash": r["hash"], "name": r["name"],
                 "kind": r["kind"]}
                for r in db.q("SELECT p.hash, p.name, p.kind, pid.code, pid.num FROM patch p "
                              "LEFT JOIN pid ON pid.hash=p.hash WHERE p.kind='sound'")]
        self.db = self.db or db
        return {k: len(self.filter(k, rows)) for k in ("in", "none", "sounds", "copies")}

    def filter(self, key: str, rows):
        """The Songs smart lists: 'sounds' (named with a song ID), 'in' (a card uses it), 'none' (no card does)."""
        if key == "sounds":
            return [r for r in rows if SONG_SOUND.match((r["name"] or "").strip())]
        if key == "copies":
            from sm.patches.library import songcopy
            hs = songcopy.all_copy_hashes(self.db) if self.db is not None else set()
            return [r for r in rows if r["hash"] in hs]
        ids, hashes = self.used()

        def inside(r):
            return (r["pid"] and r["pid"] in ids) or r["hash"] in hashes
        if key == "in":
            return [r for r in rows if inside(r)]
        if key == "none":
            return [r for r in rows if r["kind"] == "sound" and not inside(r)]
        return rows

    def open_song(self, sid: str):
        if self.open_song_fn:
            self.open_song_fn(sid)


# ---------------------------------------------------------------------------------------------- Patterns (0.5)
def old_patterns_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "PatternManager")


def pattern_manager_running() -> bool:
    try:
        import psutil
    except ImportError:
        return False
    return any((p.info.get("name") or "").lower() == "patternmanager.exe" for p in psutil.process_iter(["name"]))


def patterns_need_copy(new_dir=None, old_dir=None) -> bool:
    from sm.patterns.settings import app_dir
    new_dir, old_dir = new_dir or app_dir(), old_dir or old_patterns_dir()
    return not os.path.exists(os.path.join(new_dir, "library.db")) and os.path.exists(os.path.join(old_dir, "library.db"))


def copy_patterns(new_dir=None, old_dir=None) -> int:
    """Spec 11.1.3: copy the Pattern Manager's database (ratings, tags, notes, IM/US IDs, smart lists, Send history) and
    its settings once. -> the number of ratings, tags and notes rows copied (for the message)."""
    import shutil
    from sm.patterns.settings import app_dir
    new_dir, old_dir = new_dir or app_dir(), old_dir or old_patterns_dir()
    os.makedirs(new_dir, exist_ok=True)
    new = os.path.join(new_dir, "library.db")
    tmp = new + ".copying"
    if os.path.exists(tmp):
        os.remove(tmp)
    src = sqlite3.connect(f"file:{os.path.join(old_dir, 'library.db')}?mode=ro", uri=True)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
        n = dst.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        try:
            n = dst.execute("SELECT COUNT(*) FROM meta").fetchone()[0]
        except sqlite3.Error:
            pass
    finally:
        dst.close(); src.close()
    os.replace(tmp, new)
    old_settings = os.path.join(old_dir, "settings.json")
    if os.path.exists(old_settings) and not os.path.exists(os.path.join(new_dir, "settings.json")):
        shutil.copy2(old_settings, os.path.join(new_dir, "settings.json"))
    return n


class PatternHooks:
    """What the Patterns window asks of Studio Manager (spec 11.3, 11.4)."""

    def __init__(self, win):
        self.win = win

    # the Deluge, one section at a time
    def deluge_busy(self, who):
        return self.win.deluge_user not in (None, who)

    def take_deluge(self, who):
        return self.win.take_deluge(who)

    def give_deluge(self, who):
        self.win.give_deluge(who)

    # songs (1.1, spec 11.5, 15.1)
    def songs(self) -> list:
        st = self.win.studio
        return [(s.sid, s.label) for s in sorted(st.songs, key=lambda s: s.sid)] if st else []

    def current_song(self) -> str:
        c = getattr(self.win, "current", None)
        return c[1] if c and c[0] == "song" else ""

    def song_label(self, sid) -> str:
        st = self.win.studio
        s = st.song(sid) if st else None
        return s.label if s else sid

    def song_cards(self) -> list:
        """Every song card itself (1.55), for `tosongs`: it needs each card's `patterns[]` lines to work out
        which library pattern a song names, and `songs()` gives only ids and labels."""
        st = self.win.studio
        return sorted(st.songs, key=lambda s: s.sid) if st else []

    def song_facts(self, sid) -> dict:
        """What a song's card says that a pattern written for it has to match (1.51): its key, its scale and
        its tempo. A pattern in a key the song is not in is a misfit the card would report, so the request
        carries the song's own rather than asking Nigel to retype them."""
        st = self.win.studio
        s = st.song(sid) if st else None
        if not s:
            return {}
        k = s.d.get("key") or {}
        bpm = s.d.get("bpm")
        return {"id": s.sid, "label": s.label, "key": str(k.get("root") or ""),
                "scale": str(k.get("scale") or ""), "bpm": str(bpm) if bpm else "",
                # 1.59: the genre the song's ID names, so the Request dialog can show it rather than grey
                # out whatever genre it happened to open on
                "genre": genres.genre_for(s.sid[:2]),
                "sketch": genres.is_sketch(s.sid)}

    def songs_using(self, pid) -> list:
        st = self.win.studio
        if not st or not pid:
            return []
        return [(s.sid, s.label) for s in st.songs if any(x.get("id") == pid for x in s.patterns())]

    def rematch_songs(self, sids) -> list:
        """Ask Songs to work out these songs' pattern lines again (1.56.1), after the take-back has changed
        a pattern on disk that their lines were matched against."""
        return self.win.rematch_songs(sids)

    def add_to_song(self, sid, pid, origin=""):
        self.win.add_pattern_to_song(sid, pid, origin)

    def remove_from_song(self, sid, pid):
        self.win.remove_pattern_from_song(sid, pid)

    def remove_section(self, sid, section, pids):
        """1.61: a section taken out of a song — its pattern lines and its place in the arrangement."""
        self.win.remove_section_from_song(sid, section, pids)

    def open_song(self, sid):
        self.win.open_song(sid)

    def read_all(self):
        self.win.read_deluge()


# ---------------------------------------------------------------------------------------------- Samples (0.6)
# "syntakt-cache" stays in this list for ever, like marker.OLD: the folder may still be on a PC that ran an
# older app, and a stale cache must never be copied into the new library's folder (spec 12.2).
SAMPLE_CACHES = {"cache", "usbcache", "syntakt-cache", "logs"}     # fill again as needed: not copied


def old_samples_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "SampleManager")


def sample_manager_running() -> bool:
    try:
        import psutil
    except ImportError:
        return False
    return any((p.info.get("name") or "").lower() == "samplemanager.exe" for p in psutil.process_iter(["name"]))


def samples_need_copy(new_dir=None, old_dir=None) -> bool:
    from sm.samples.settings import app_dir
    new_dir, old_dir = new_dir or app_dir(), old_dir or old_samples_dir()
    return not os.path.exists(os.path.join(new_dir, "library.db")) and os.path.exists(os.path.join(old_dir, "library.db"))


def copy_samples(new_dir=None, old_dir=None) -> list:
    """Spec 12.2: copy %LOCALAPPDATA%\\SampleManager — database (with SQLite's backup), settings, journal (Undo),
    mapping, backups and any device record — leaving the caches and logs behind. -> the names copied."""
    import shutil
    from sm.samples.settings import app_dir
    new_dir, old_dir = new_dir or app_dir(), old_dir or old_samples_dir()
    os.makedirs(new_dir, exist_ok=True)
    copied = []
    for e in sorted(os.scandir(old_dir), key=lambda e: e.name):
        if e.name in SAMPLE_CACHES or e.name.startswith("library.db"):
            continue
        dest = os.path.join(new_dir, e.name)
        if os.path.exists(dest):
            continue
        if e.is_dir():
            shutil.copytree(e.path, dest)
        else:
            shutil.copy2(e.path, dest)
        copied.append(e.name)
    new = os.path.join(new_dir, "library.db")
    tmp = new + ".copying"
    if os.path.exists(tmp):
        os.remove(tmp)
    src = sqlite3.connect(f"file:{os.path.join(old_dir, 'library.db')}?mode=ro", uri=True)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
    finally:
        dst.close(); src.close()
    os.replace(tmp, new)
    return ["library.db"] + copied


class SampleHooks:
    """What the Samples window asks of Studio Manager (spec 12.3, 12.4)."""

    def __init__(self, win):
        self.win = win

    def take(self, dev):
        return self.win.take_device(dev, "samples")

    def give(self, dev):
        self.win.give_device(dev, "samples")

    def holder(self, dev):
        return {"songs": "Songs", "patterns": "Patterns", "patches": "Presets"}.get(self.win.holders.get(dev), "another "
                                                                                                             "section")

    def open_song(self, sid):
        self.win.open_song(sid)

    def deluge_chosen(self, where):
        """The Card box in Samples opened the Deluge another way: that becomes Studio Manager's Deluge setting."""
        self.win.set_deluge(where)

    def kits_root(self) -> str:
        """`Studio\\Kits`, so Get from the MPC can ask Kits how each pack was acquired (1.43).

        Samples must not keep its own copy of that decision: twenty-one packs placed twice is twenty-one
        chances for the two sections to disagree about one of them. `section_root` is the one answer.
        """
        return self.win.section_root("kits") or ""

    # song copies (1.1, spec 15.4)
    def songs(self) -> list:
        st = self.win.studio
        return [(s.sid, s.label) for s in sorted(st.songs, key=lambda s: s.sid)] if st else []

    def current_song(self) -> str:
        c = getattr(self.win, "current", None)
        return c[1] if c and c[0] == "song" else ""

    def song_label(self, sid) -> str:
        st = self.win.studio
        s = st.song(sid) if st else None
        return s.label if s else sid

    def add_sample_to_song(self, sid, cid, path, origin=""):
        self.win.add_sample_to_song(sid, cid, path, origin)

    def remove_sample_from_song(self, sid, cid):
        self.win.remove_sample_from_song(sid, cid)

    def songs_using_sample(self, sid, rel=""):
        st = self.win.studio
        if not st:
            return []
        out = []
        for s in st.songs:
            if any((sid and x.get("id") == sid) or (rel and (x.get("path") or "").lower() == rel.lower())
                   for x in s.samples()):
                out.append((s.sid, s.label))
        return out

    def used_sample_ids(self) -> set:
        st = self.win.studio
        return {x.get("id") for s in (st.songs if st else []) for x in s.samples() if x.get("id")}
