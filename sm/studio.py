"""The Studio folder as the Songs section sees it (spec sections 2.5, 3, 8, 9.3).

- Studio\\Songs: one folder per song, named "<ID> <name>" (TR01 and PS01 already exist from before the app). The card
  is <ID>.song inside it; Deluge, Sheets and Recordings sub-folders hold the Deluge copies, song sheets and recordings.
  Studio\\Songs\\_Studio Manager holds the ID registry (ids.json) and the History.
- Studio\\Patterns\\Claude: the pattern sets (.pmset, read directly; Archive folders are older revisions).
- Studio\\Patches\\_Patch Manager\\index.json and Studio\\Samples\\_Sample Manager\\index.json: the other apps' IDs.

Nothing here writes anywhere but Studio\\Songs — except Copy as new song, which also writes the new song's set into
Studio\\Patterns\\Claude (spec 3.5).
"""
from __future__ import annotations

import glob
import json
import logging
import os
import re
import shutil
import time
from dataclasses import dataclass, field

from sm import genres
from sm import song as S

log = logging.getLogger("sm.studio")
OWN = "_Studio Manager"
SAMPLE_ID = re.compile(r"^([A-Z]{2}\d{4})(?=[ _.\-]|$)")


@dataclass
class PatternSet:
    sid: str
    name: str
    genre: str
    path: str
    data: dict

    @property
    def label(self) -> str:
        return f"{self.sid} {self.name}".strip()

    @property
    def revision(self) -> int:
        return int(self.data.get("revision", 1) or 1)


@dataclass
class Studio:
    root: str
    songs: list = field(default_factory=list)            # Song
    folders: dict = field(default_factory=dict)          # song ID → folder with no card yet (TR01, PS01)
    sets: dict = field(default_factory=dict)             # set ID → PatternSet
    patches: list = field(default_factory=list)          # lines of the Patch Manager's index
    samples: list = field(default_factory=list)          # lines of the Sample Manager's index
    problems: list = field(default_factory=list)         # (path, reason)
    notes: list = field(default_factory=list)            # what is missing, for the status bar
    deluge_names: set = field(default_factory=set)       # song files last seen on the Deluge (for next_id)
    scanned_at: float = 0.0
    patch_db: object = None                              # 0.4: the Patches section's database (else its index file)
    sample_db: object = None                             # 0.6: the Samples section's database (else its index file)

    # ---------------------------------------------------------------- places
    @property
    def songs_dir(self) -> str:
        return os.path.join(self.root, "Songs")

    @property
    def own_dir(self) -> str:
        return os.path.join(self.songs_dir, OWN)

    @property
    def patterns_dir(self) -> str:
        return os.path.join(self.root, "Patterns")

    def patch_index_path(self) -> str:
        return os.path.join(self.root, "Patches", "_Patch Manager", "index.json")

    def sample_index_path(self) -> str:
        return os.path.join(self.root, "Samples", "_Sample Manager", "index.json")

    # ---------------------------------------------------------------- scan
    def scan(self) -> "Studio":
        self.songs, self.folders, self.sets, self.problems, self.notes = [], {}, {}, [], []
        os.makedirs(self.own_dir, exist_ok=True)
        for d in sorted(os.listdir(self.songs_dir)):
            full = os.path.join(self.songs_dir, d)
            if not os.path.isdir(full) or d.startswith("_"):
                continue
            files = sorted(glob.glob(os.path.join(full, "*" + S.EXT)))
            if files:
                try:
                    self.songs.append(S.load(files[0]))
                except S.SongError as e:
                    self.problems.append((files[0], str(e)))
            elif S.id_in(d):
                self.folders[S.id_in(d)] = full
        for path in sorted(glob.glob(os.path.join(self.patterns_dir, "Claude", "**", "*.pmset"), recursive=True)):
            if "archive" in [p.lower() for p in os.path.relpath(path, self.patterns_dir).split(os.sep)]:
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    d = json.load(f)
                sid = d["id"]
            except (OSError, ValueError, KeyError, TypeError) as e:
                self.problems.append((path, f"Can't read the set: {e}"))
                continue
            old = self.sets.get(sid)
            if old is None or int(d.get("revision", 1) or 1) > old.revision:
                self.sets[sid] = PatternSet(sid, d.get("name", ""), d.get("genre", ""), path, d)
        if self.patch_db is not None:                    # 0.4: straight from the Patches section (spec 2.5)
            from sm.patches.library import index as patch_index
            try:
                self.patches = patch_index.build(self.patch_db)
            except Exception as e:  # noqa: BLE001
                self.problems.append(("Patches", f"Can't read the patch library: {e}"))
                self.patches = []
        if not self.patches:                             # no Patches database yet, or it hasn't scanned: the file
            self.patches = self._index(self.patch_index_path(), "patches", "Patch Manager 0.13")
        self.follow_ids()
        self.samples = []
        if self.sample_db is not None:                   # 0.6: straight from the Samples section
            from sm.samples.library import index as sample_index
            try:
                self.samples = sample_index.build(self.sample_db)
            except Exception as e:  # noqa: BLE001
                self.problems.append(("Samples", f"Can't read the sample library: {e}"))
        if not self.samples:
            self.samples = self._index(self.sample_index_path(), "samples", "Sample Manager 1.1")
        self.scanned_at = time.time()
        return self

    def _index(self, path, key, app):
        try:
            with open(path, encoding="utf-8") as f:
                return list(json.load(f).get(key) or [])
        except FileNotFoundError:
            self.notes.append(f"No {key} index yet: install {app} or later and let it scan once.")
        except (OSError, ValueError) as e:
            self.problems.append((path, f"Can't read: {e}"))
        return []

    # ---------------------------------------------------------------- lookups
    def song(self, sid: str):
        return next((s for s in self.songs if s.sid == sid), None)

    def sketches(self) -> list:
        """Sets with no card yet (spec 3.3)."""
        have = {s.sid for s in self.songs}
        return [p for k, p in sorted(self.sets.items()) if k not in have]

    def patch(self, pid: str):
        return next((p for p in self.patches if p.get("id") == pid), None)

    def patch_by_hash(self, h: str):
        return next((p for p in self.patches if h and p.get("hash") == h), None) if h else None

    def follow_ids(self) -> list:
        """0.4 (spec 10.4): each sound line keeps its patch's sound hash too. A line whose patch ID is gone (Set type
        gave the patch a new one) is moved to the ID its hash now has; a line with no hash yet gets one. Returns
        [(song ID, old ID, new ID)] for the IDs that changed."""
        if not self.patches:
            return []
        changed = []
        for song in self.songs:
            dirty = False
            for line in song.sounds():
                pid = line.get("origin")
                if not pid:
                    continue
                p = self.patch(pid)
                if p and line.get("hash") != p.get("hash"):
                    line["hash"] = p.get("hash"); dirty = True
                elif not p and line.get("hash"):
                    q = self.patch_by_hash(line["hash"])
                    if q:
                        line["origin"] = q["id"]; dirty = True
                        changed.append((song.sid, pid, q["id"]))
                        self.journal("patch ID followed", song.sid, f"{pid} → {q['id']}")
            if dirty:
                try:
                    song.save()
                except OSError as e:
                    self.problems.append((song.path, f"Can't save: {e}"))
        return changed

    def sample(self, sid: str):
        return next((p for p in self.samples if p.get("id") == sid), None)

    def label_for(self, ident: str) -> str:
        """'BS014 Rolling Sub' for a patch, 'HO0046 Fun Hat' for a sample, 'PG04 Ember Gate' for a set or song."""
        p = self.patch(ident)
        if p:
            return f"{p['id']} {p.get('name', '')}"
        smp = self.sample(ident)
        if smp:
            return smp.get("label") or smp["id"]
        s = self.song(ident) or self.sets.get(ident)
        return s.label if s else ident

    def songs_using(self, ident: str) -> list:
        ident = (ident or "").strip().upper()
        return [s for s in self.songs if ident in {u.upper() for u in s.uses()}]

    def genre_groups(self) -> dict:
        """{genre name: [Song or PatternSet]} — cards and sketches, by ID."""
        out: dict = {}
        for s in self.songs:
            out.setdefault(self._genre_name(s.sid, s.genre), []).append(s)
        for p in self.sketches():
            out.setdefault(self._genre_name(p.sid, p.genre), []).append(p)
        return {g: sorted(v, key=lambda x: x.sid) for g, v in sorted(out.items())}

    @staticmethod
    def _genre_name(sid, genre):
        code, _ = S.split_id(sid)
        return genres.genre_for(code) or (genre or "No genre").title()

    # ---------------------------------------------------------------- where a sound is on its synth
    def slots_of(self, line) -> list:
        """The user slots where the Patch Manager last saw this sound on its synth: [[bank, slot], …]."""
        p = self.patch(line.get("origin", "")) if line.get("origin") else None
        synth = line.get("synth")
        out = []
        for x in (p or {}).get("slots") or []:
            sl = S.parse_slot(synth, x.get("place", ""))
            if sl and sl not in out:
                out.append(sl)
        return out

    def name_of(self, line) -> str:
        """The sound's name: the patch's own name from the Patch Manager (e.g. PT01A), else what the card says."""
        p = self.patch(line.get("origin", "")) if line.get("origin") else None
        return (p or {}).get("name") or line.get("name", "")

    def slot_of(self, line):
        """The one slot to show for a sound line: the first user slot it was seen in, or None."""
        found = self.slots_of(line)
        return found[0] if found else None

    # ---------------------------------------------------------------- the ID registry (spec 9.3)
    def _registry_path(self):
        return os.path.join(self.own_dir, "ids.json")

    def registry(self) -> dict:
        try:
            with open(self._registry_path(), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"last": {}}

    def used_numbers(self, code: str) -> set:
        ids = {s.sid for s in self.songs} | set(self.sets) | set(self.folders)
        ids |= {S.id_in(n) for n in self.deluge_names}
        for path in glob.glob(os.path.join(self.patterns_dir, "Claude", "**", "*.pmset"), recursive=True):
            ids.add(S.id_in(os.path.basename(path)))
        out = set()
        for i in ids:
            c, n = S.split_id(i or "")
            if c == code:
                out.add(n)
        return out

    def next_id(self, code: str) -> str:
        reg = self.registry()
        last = max([int(reg.get("last", {}).get(code, 0))] + list(self.used_numbers(code)) + [0])
        return S.fmt_id(code, last + 1)

    def take_id(self, sid: str):
        code, num = S.split_id(sid)
        reg = self.registry()
        last = reg.setdefault("last", {})
        last[code] = max(int(last.get(code, 0)), num)
        os.makedirs(self.own_dir, exist_ok=True)
        tmp = self._registry_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=1, sort_keys=True)
        os.replace(tmp, self._registry_path())

    def sync_registry(self):
        """First run (spec 11.1): start the registry from the IDs already in use."""
        reg = self.registry()
        last = reg.setdefault("last", {})
        for code in set(genres.GENRES) | set(genres.EXTRA_SERIES):
            used = self.used_numbers(code)
            if used and max(used) > int(last.get(code, 0)):
                last[code] = max(used)
        os.makedirs(self.own_dir, exist_ok=True)
        with open(self._registry_path(), "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=1, sort_keys=True)

    # ---------------------------------------------------------------- making cards (spec 11.2)
    def folder_for(self, sid: str, name: str) -> str:
        if sid in self.folders:
            return self.folders[sid]
        for s in self.songs:
            if s.sid == sid and s.folder:
                return s.folder
        safe = re.sub(r'[<>:"/\\|?*]', "", f"{sid} {name}".strip()).rstrip(". ")
        return os.path.join(self.songs_dir, safe or sid)

    def _add(self, s) -> "S.Song":
        if self.song(s.sid):
            raise S.SongError(f"{s.sid} already has a card")
        folder = self.folder_for(s.sid, s.name)
        for sub in ("Deluge", "Sheets", "Recordings"):
            os.makedirs(os.path.join(folder, sub), exist_ok=True)
        s.save(os.path.join(folder, s.sid + S.EXT))
        self.take_id(s.sid)
        self.songs.append(s)
        self.folders.pop(s.sid, None)
        self.journal("make card", s.sid, s.path)
        return s

    def make_song(self, sid: str) -> "S.Song":
        """Make song on a sketch: a card with the set's ID, name, key, tempo, arrangement and kit."""
        p = self.sets.get(sid)
        if not p:
            raise S.SongError(f"No pattern set {sid}")
        return self._add(S.from_set(p.data))

    def new_song(self, genre_code: str, name: str) -> "S.Song":
        sid = self.next_id(genre_code)
        return self._add(S.new(sid, name, genres.genre_for(genre_code)))

    def card_for_folder(self, sid: str) -> "S.Song":
        """A song folder from before the app (TR01, PS01): a card in it, with its set if there is one."""
        if sid in self.sets:
            return self.make_song(sid)
        name = os.path.basename(self.folders.get(sid, sid))[len(sid):].strip()
        code, _ = S.split_id(sid)
        return self._add(S.new(sid, name, genres.genre_for(code)))

    def copy_as_new(self, src, name: str = "") -> "S.Song":
        """Copy as new song (spec 3.5): next free number, a copy of the set, the card pointing at the same patches."""
        code, _ = S.split_id(src.sid)
        sid = self.next_id(code)
        name = name or src.name
        s = src.clone()
        s.d.update({"id": sid, "name": name, "from": src.sid, "status": "in-progress", "deluge": {},
                    "started": time.strftime("%Y-%m-%d"), "recordings": []})
        p = self.sets.get(src.sid)
        if p:
            new = self._copy_set(p, sid, name)
            s.d["set"] = {"id": sid, "revision": 1}
            self.sets[sid] = new
        else:
            s.d["set"] = None
        return self._add(s)

    def _copy_set(self, p: PatternSet, sid: str, name: str) -> PatternSet:
        d = json.loads(json.dumps(p.data))
        old = p.sid
        d.update({"id": sid, "name": name, "revision": 1, "from": old})
        for pat in d.get("patterns") or []:
            if isinstance(pat.get("id"), str) and pat["id"].startswith(old):
                pat["id"] = sid + pat["id"][len(old):]
        made = d.setdefault("made", {})
        if isinstance(made, dict):
            made["request"] = f"Copy of {old} as a new song"
            made["date"] = time.strftime("%Y-%m-%d")
        genre_dir = os.path.dirname(os.path.dirname(p.path))
        safe = re.sub(r'[<>:"/\\|?*]', "", f"{sid} {name}").rstrip(". ")
        folder = os.path.join(genre_dir, safe)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, sid + ".pmset")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, ensure_ascii=False)
        self.journal("copy set", sid, path)
        return PatternSet(sid, name, d.get("genre", ""), path, d)

    def rename(self, s, name: str):
        s.d["name"] = name
        s.save()

    # ---------------------------------------------------------------- history
    def journal(self, action: str, sid: str, path: str):
        try:
            os.makedirs(self.own_dir, exist_ok=True)
            with open(os.path.join(self.own_dir, "history.txt"), "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{action}\t{sid}\t{path}\n")
        except OSError:
            pass

    def history(self, limit=200) -> list[str]:
        try:
            with open(os.path.join(self.own_dir, "history.txt"), encoding="utf-8") as f:
                return f.read().splitlines()[-limit:][::-1]
        except OSError:
            return []


def is_studio(root: str) -> bool:
    return bool(root) and os.path.isdir(root) and any(
        os.path.isdir(os.path.join(root, d)) for d in ("Songs", "Patterns", "Patches", "Samples"))


def open_studio(root: str, patch_db=None, sample_db=None) -> Studio:
    os.makedirs(os.path.join(root, "Songs"), exist_ok=True)
    return Studio(root, patch_db=patch_db, sample_db=sample_db).scan()


def copy_file(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
