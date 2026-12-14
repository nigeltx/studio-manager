"""The library folder, Studio\\Patterns (spec 11, Studio Manager 1.1): a library of single patterns.

    AI\\Claude\\<Genre>\\<Sub-genre>\\<Part>\\PCBS014 Velvet Roll.pmpat   what Claude wrote: a source per AI
                                                      since 1.10, split by genre and sub-genre since 1.12
    AI\\Claude\\Archive\\Sets\\…                              the pattern sets of 0.5–1.0, retired (spec 11.8)
    Imported\\…, User\\…                                 Deluge pattern files and MIDI files; you give each a genre and
                                                       part, and it gets an ID from the same series (spec 11.3)
    Songs\\PG01 Ember Gate\\PG01 DR.pmpat               song copies (spec 11.5)
    _Pattern Manager\\ids.json                          the last number used in each series, shared across PCs

Scanning reads and checks; the only writes are making missing folders, feedback.json in a genre-and-part folder,
feedback.json in a song's folder (1.53),
Keep on PC (a Deluge pattern copied into User), song copies, and moves into Archive.
"""
from __future__ import annotations
from sm import marker

import glob
import json
import logging
import os
import re
import shutil
import time
from dataclasses import dataclass, field

from sm import genres as _genres
from sm.patterns import model as m
from sm.patterns import standards as S
from sm.patterns.db import DB

log = logging.getLogger("sm.patterns.library")

AI, AI_WHO = "AI", "Claude"                 # 1.10: a source per AI, under one AI heading (spec 19.1)
CLAUDE = os.path.join(AI, AI_WHO)           # what used to be the top-level "Claude" folder
SOURCES = (CLAUDE, "Imported", "User", "Songs")
OWN = marker.NAME                       # 1.19: was "_Pattern Manager"; see sm/marker.py
SET_EXT = ".pmset"
EXT = m.PATTERN_EXT
MIDI_EXTS = (".mid", ".midi")


@dataclass
class Problem:
    path: str
    reason: str
    source: str


@dataclass
class Library:
    root: str
    claude: list = field(default_factory=list)            # Pattern: the library proper, current revision of each
    imports: list = field(default_factory=list)           # Pattern (source imported or user)
    copies: list = field(default_factory=list)            # Pattern (source song): song copies
    problems: list = field(default_factory=list)
    old_hashes: dict = field(default_factory=dict)        # content hash → pattern ID, for older revisions
    retired: set = field(default_factory=set)             # content hashes of the retired sets' patterns
    song_folders: dict = field(default_factory=dict)      # song ID → its folder under Songs
    scanned_at: float = 0.0
    sets: list = field(default_factory=list)              # always empty since 1.1 (kept for older callers)
    _translated: dict = None                              # 1.21: lazy {hash: (pattern, standard)}

    def patterns(self) -> list:
        return self.claude + self.imports + self.copies

    def by_hash(self) -> dict:
        out = {}
        for p in self.patterns():
            out.setdefault(p.hash, p)
        return out

    def translated_index(self) -> dict:
        """1.21: {hash: (pattern, standard)} — every pattern by the hash of the file it makes in each standard it
        can be sent to the Deluge in. What lets the grid name a GM1 file as its pattern instead of calling it one of
        Nigel's own."""
        if self._translated is None:
            out: dict = {}
            for p in self.patterns():
                for h, std in m.all_translated_hashes(p).items():
                    out.setdefault(h, (p, std))
            self._translated = out
        return self._translated

    def find(self, pid: str):
        for p in self.patterns():
            if p.pid == pid:
                return p
        return None

    def set(self, sid: str):                              # sets are retired (1.1)
        return None

    def genres(self) -> dict:
        """{'Psychill': {'bass': [patterns]}} for LIBRARY, imported and kept patterns included once they have a
        genre and part."""
        g: dict = {}
        for p in sorted(self.claude + [x for x in self.imports if x.pid], key=lambda p: p.pid):
            g.setdefault(p.genre_title or "No genre", {}).setdefault(p.part or "", []).append(p)
        return {k: dict(sorted(v.items(), key=lambda kv: list(m.PARTS).index(kv[0]) if kv[0] in m.PARTS else 99))
                for k, v in sorted(g.items())}

    def unassigned(self) -> list:
        return [p for p in self.imports if not p.pid]

    def copies_of(self, song: str) -> list:
        return [p for p in self.copies if p.song == song]

    def used_numbers(self) -> dict:
        used: dict = {}
        for p in self.claude + self.imports:
            sp = m.split_pattern_id(p.pid)
            if sp:
                code = p.pid[:4]
                used[code] = max(used.get(code, 0), sp[2])
        for h, pid in self.old_hashes.items():
            sp = m.split_pattern_id(pid)
            if sp:
                used[pid[:4]] = max(used.get(pid[:4], 0), sp[2])
        return used


def _remember_old(lib, p) -> None:
    """1.21: an older revision is remembered by the hash of every standard it could have been sent in, not just its
    own. Without that, an older GM1 file on the card matches nothing the library knows and the plan calls it a file
    of Nigel's own instead of a revision to replace."""
    for h in m.all_translated_hashes(p):
        lib.old_hashes.setdefault(h, p.pid)
    _remember_drums2(lib, p)


def _remember_drums2(lib, p) -> None:
    """1.58: and by the hash it had in DRUMS-2's rows, which is what every untranslated send before 1.58 wrote
    to the card. Without it a pattern's own pre-1.58 file reads as one of Nigel's and the send blocks on it."""
    h = m.hash_in_old_rows(p, "DRUMS-2")
    if h and h != p.hash:
        lib.old_hashes.setdefault(h, p.pid)


def split_genre_folders(root: str) -> list[str]:
    """1.12's one-time move: a whole-genre folder becomes genre\\sub-genre — Psychill becomes Psy\\Chill.

    Only a folder whose name the genre list knows is touched, and only when the split would actually change
    it, so a folder of your own is left where it is. Pattern IDs are the genre, the part and a number — the
    folder has never been part of one — so nothing is renumbered and nothing is read again (spec 3.2).
    Safe to run at every start: with nothing to move it does nothing. -> what moved, as "was -> is"."""
    base = os.path.join(root, CLAUDE)
    if not os.path.isdir(base):
        return []
    moved = []
    for name in sorted(os.listdir(base)):
        old = os.path.join(base, name)
        if not os.path.isdir(old) or name.lower() == "archive":
            continue
        code = _genres.code_for(name)
        parts = _genres.folder_parts(code) if code else ()
        if not parts or os.path.join(*parts) == name:
            continue                                    # not a genre we know, or already in two parts
        dest = os.path.join(base, *parts)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if not os.path.exists(dest):
            os.rename(old, dest)
            moved.append(f"{name} -> {os.path.join(*parts)}")
            continue
        for inner in sorted(os.listdir(old)):           # the sub-genre folder is already there: fold in
            src, to = os.path.join(old, inner), os.path.join(dest, inner)
            if not os.path.exists(to):
                os.rename(src, to)
                moved.append(f"{os.path.join(name, inner)} -> {os.path.join(*parts, inner)}")
        if not os.listdir(old):
            os.rmdir(old)
    return moved


def make_folders(root: str) -> list[str]:
    made = []
    for d in (*SOURCES, OWN):
        p = os.path.join(root, d)
        if not os.path.isdir(p):
            os.makedirs(p, exist_ok=True)
            made.append(d)
    return made


def is_library(root: str) -> bool:
    """A library made before 1.10 has a top-level Claude folder rather than AI\\Claude; both count."""
    return bool(root) and (os.path.isdir(os.path.join(root, CLAUDE)) or os.path.isdir(os.path.join(root, AI_WHO)))


def old_claude_dir(root: str) -> str | None:
    """The pre-1.10 top-level Claude folder, if it is still there with something in it."""
    old = os.path.join(root, AI_WHO)
    if os.path.isdir(old) and os.listdir(old):
        return old
    return None


def move_to_ai(root: str) -> list[str]:
    """1.10's one-time move: Patterns\\Claude becomes Patterns\\AI\\Claude (spec 19.3).

    Pattern IDs are the genre, the part and a number — the folder has never been part of one — so nothing is
    renumbered and nothing is read again. The Archive of retired sets moves with it. Safe to run at every
    start: with nothing to move it does nothing. -> what moved, relative to the root."""
    old = old_claude_dir(root)
    if not old:
        return []
    dest = os.path.join(root, CLAUDE)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    moved = []
    if not os.path.exists(dest):
        os.rename(old, dest)
        moved.append(AI_WHO)
    else:                                        # AI\Claude already there: fold the old one into it
        for name in sorted(os.listdir(old)):
            src, to = os.path.join(old, name), os.path.join(dest, name)
            if os.path.exists(to):
                continue
            os.rename(src, to)
            moved.append(os.path.join(AI_WHO, name))
        if not os.listdir(old):
            os.rmdir(old)
    return moved


def set_files(root: str) -> list[str]:
    return sorted(glob.glob(os.path.join(root, CLAUDE, "**", "*" + SET_EXT), recursive=True))


def signature(root: str) -> tuple:
    """Cheap fingerprint of every pattern and import file, for noticing changes while the app is open."""
    out = []
    for d in SOURCES:
        for dirpath, _dirs, files in os.walk(os.path.join(root, d)):
            for f in files:
                if f.lower().endswith((EXT, SET_EXT, ".xml", *MIDI_EXTS)):
                    p = os.path.join(dirpath, f)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    out.append((p, st.st_size, int(st.st_mtime)))
    return tuple(sorted(out))


def _archived(path: str) -> bool:
    return any(x.lower() == "archive" for x in path.replace("\\", "/").split("/"))


def _song_of(folder: str) -> str:
    mt = re.match(r"^([A-Z]{2}\d{2})\b", folder)
    return mt.group(1) if mt else ""


# ------------------------------------------------------------------ retiring the sets (spec 11.8)
def retire_sets(root: str) -> list[str]:
    """Move every pattern set (.pmset) outside an Archive folder into Claude\\Archive\\Sets, with its folder when the
    folder is the set's own. -> what was moved (relative paths). Safe to run every start: nothing to do is a no-op."""
    moved = []
    dest_root = os.path.join(root, CLAUDE, "Archive", "Sets")
    for f in set_files(root):
        if _archived(os.path.relpath(f, root)):
            continue
        folder = os.path.dirname(f)
        # the set's own folder: one inside the genre folders, which are two deep since 1.12 and were one before
        own = os.path.basename(folder).lower() not in {x.lower() for x in m.PART_TITLES.values()}
        src = folder if own else f
        if not os.path.exists(src):
            continue
        os.makedirs(dest_root, exist_ok=True)
        dst = os.path.join(dest_root, os.path.basename(src))
        k = 2
        while os.path.exists(dst):
            dst = os.path.join(dest_root, f"{os.path.basename(src)} ({k})")
            k += 1
        shutil.move(src, dst)
        moved.append(os.path.relpath(src, root))
        log.info("Retired the set %s to %s", src, dst)
    return moved


# ------------------------------------------------------------------ scanning
def scan(root: str, db: DB, progress=None) -> Library:
    lib = Library(root=root, scanned_at=time.time())
    db.ids_path = os.path.join(root, OWN, "ids.json")    # Studio Manager 1.0 (spec 13.2)
    files = sorted(glob.glob(os.path.join(root, CLAUDE, "**", "*" + EXT), recursive=True))
    by_id: dict = {}
    for i, f in enumerate(files):
        if progress:
            progress(i, len(files), os.path.basename(f))
        rel = os.path.relpath(f, root)
        try:
            p = m.load_pattern(f)
        except m.SetError as e:
            lib.problems.append(Problem(rel, str(e), "Claude"))
            continue
        if _archived(rel):
            _remember_old(lib, p)
            continue
        sp = m.split_pattern_id(p.pid)
        if not sp:
            lib.problems.append(Problem(rel, f"'{p.pid}' isn't a pattern ID (genre + part + number, like PCBS014)",
                                        "Claude"))
            continue
        if not p.genre:
            p.genre = sp[0]
        if (p.genre, p.part) != sp[:2]:
            lib.problems.append(Problem(rel, f"{p.pid} says {p.genre} {p.part}, but its ID is {sp[0]} {sp[1]}; "
                                             "the ID is used", "Claude"))
            p.genre, p.part = sp[0], sp[1]
        dup = by_id.get(p.pid)
        if dup is not None:
            keep, drop = (dup, p) if dup.revision >= p.revision else (p, dup)
            _remember_old(lib, drop)
            if dup.revision == p.revision:
                lib.problems.append(Problem(rel, f"a second {p.pid}; the one in {os.path.relpath(keep.path, root)} "
                                                 "is used", "Claude"))
            by_id[p.pid] = keep
            continue
        by_id[p.pid] = p
    lib.claude = sorted(by_id.values(), key=lambda p: p.pid)
    for f in set_files(root):                          # the retired sets: their files on the Deluge say "retired"
        if not _archived(os.path.relpath(f, root)):
            lib.problems.append(Problem(os.path.relpath(f, root), "pattern sets are retired (1.1): it moves to "
                                                                  "AI › Claude › Archive › Sets at the next start", "Claude"))
        try:
            for p in m.load_set(f).patterns:
                lib.retired.add(p.hash)
        except m.SetError:
            pass
    db.note_used(lib.used_numbers())
    for src in ("Imported", "User"):
        for dirpath, _dirs, names in os.walk(os.path.join(root, src)):
            for n in sorted(names):
                f = os.path.join(dirpath, n)
                rel = os.path.relpath(f, root)
                if _archived(rel):
                    continue
                low = n.lower()
                try:
                    if low.endswith(".xml"):
                        hint = "drum" if "/drum/" in rel.replace("\\", "/").lower() else ""
                        p = m.read_deluge(open(f, "rb").read(), _name(n), hint)
                    elif low.endswith(MIDI_EXTS):
                        from sm.patterns.midifile import read_midi
                        p = read_midi(f)
                    else:
                        continue
                except Exception as e:  # noqa: BLE001 — any unreadable file is a Problem, never a crash
                    lib.problems.append(Problem(rel, str(e), src))
                    continue
                p.source = src.lower()
                p.path = f
                if low.endswith(MIDI_EXTS) and p.kind in ("kit", "drum") and not db.assignment(p.hash):
                    # 1.58: a MIDI drum import is read into the library's rows, which moved from DRUMS-2 to
                    # DRUMS-3, so the same file hashes differently and its ID and genre are under the old hash.
                    db.rekey(m.hash_in_old_rows(p, "DRUMS-2"), p.hash)
                a = db.assignment(p.hash)
                if a:
                    p.genre, p.part = a
                    code = m.pattern_code(*a)
                    p.pid = db.id_for(p.hash, code, p.source) if code else ""
                else:
                    p.pid = ""                       # needs a genre and part (spec 11.3)
                lib.imports.append(p)
    songs_dir = os.path.join(root, "Songs")
    if os.path.isdir(songs_dir):
        for folder in sorted(os.listdir(songs_dir)):
            sid = _song_of(folder)
            full = os.path.join(songs_dir, folder)
            if not sid or not os.path.isdir(full):
                continue
            lib.song_folders[sid] = full
            for f in sorted(glob.glob(os.path.join(full, "*" + EXT))):
                try:
                    p = m.load_pattern(f, "song")
                except m.SetError as e:
                    lib.problems.append(Problem(os.path.relpath(f, root), str(e), "Songs"))
                    continue
                p.song = p.song or sid
                lib.copies.append(p)
    for p in lib.claude + lib.copies:   # 1.58: each pattern's own pre-1.58 card file is still its own
        _remember_drums2(lib, p)
    for h, pid in _drums2_record(root).items():
        lib.old_hashes.setdefault(h, pid)
    load_song_verdicts(lib, db)       # 1.53: each song's feedback.json is the copy that counts
    return lib


def _name(filename: str) -> str:
    """'US0012 Tuesday Groove.XML' → 'Tuesday Groove'; 'PCBS014 Velvet Roll.XML' → 'Velvet Roll'."""
    stem = os.path.splitext(filename)[0]
    return re.sub(r"^((IM|US)\d{4}|[A-Z]{2}(DR|BS|CH|LD|PR|AR|FX)\d{3,})\s+", "", stem)


def give_ids(lib: Library, db: DB, picks: list) -> int:
    """picks: [(pattern, genre, part)] for imported and kept patterns (spec 11.3). -> how many got an ID."""
    n = 0
    for p, genre, part in picks:
        code = m.pattern_code(genre, part)
        if not code:
            continue
        db.assign(p.hash, genre, part)
        p.genre, p.part = genre, part
        p.pid = db.id_for(p.hash, code, p.source)
        n += 1
    return n


# ------------------------------------------------------------------ feedback (spec 11.4)
def write_feedback(lib: Library, db: DB, genre: str, part: str) -> str:
    """Ratings, tags and notes for one genre-and-part folder's patterns, for Claude to read before writing more."""
    folder = os.path.join(lib.root, CLAUDE, m.genre_folder(genre), m.PART_TITLES.get(part, part.title()))
    out = {"genre": genre, "part": part, "patterns": {}, "written": time.strftime("%Y-%m-%d %H:%M")}
    for p in lib.claude:
        if p.genre == genre and p.part == part:
            mt = db.meta(p.pid)
            if mt["rating"] or mt["tags"] or mt["notes"]:
                out["patterns"][p.label] = {k: mt[k] for k in ("rating", "tags", "notes")}
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "feedback.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    os.replace(tmp, path)
    return path


# ------------------------------------------------------------------ the keep-or-delete cycle (1.53)
# Nigel, 12 Dec 2026: *request a pattern for a song, save it to the deluge, try it out, then either keep it or
# delete it*, and *give feedback such as: too busy, not enough percussion*.
#
# 1.51 told Claude to read "the feedback.json in that song's folder" and nothing wrote one: `write_feedback`
# only ever wrote a genre-and-part folder, and the window's `_write_feedback` returns early for anything whose
# source is not "claude". So the request pointed at a file that never existed. This is that file.
#
# **A gone pattern's entry is the only record of it.** The file is in the library's trash, which every scanner
# skips, so nothing can rebuild "PT02 DR2 — hats too busy" from the disk; and that line is worth more to the
# next request than any of the kept ones, because it is the mistake not to repeat. So `gone` is MERGED from
# whatever the file already holds rather than rebuilt from the live patterns, and the verdict is written
# BEFORE the delete moves the file — the same ordering `migrations._syntakt_sound_lines` keeps, and for the
# same reason.
#
# **A live pattern wins over a gone entry of the same ID**, which is what makes Undo need no code of its own:
# the file comes back, the scan sees it, and the next write takes it out of `gone`.
FEEDBACK = "feedback.json"


def song_feedback_path(root: str, song_id: str, song_label: str = "") -> str:
    return os.path.join(song_folder(root, song_id, song_label), FEEDBACK)


def read_song_feedback(path: str) -> dict:
    """The song's feedback.json as it stands, or {} — never raising: a hand-edited file must not stop a scan."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def write_song_feedback(lib: Library, db: DB, song_id: str, song_label: str = "", going=()) -> str:
    """One song's patterns, their verdicts and his own words, in its own folder, for Claude to read before
    writing more for that song. -> the file's path.

    `going`: the IDs of patterns being deleted right now. Their files are still on the disk — the record is
    written BEFORE anything moves, the same ordering `migrations._syntakt_sound_lines` keeps — so without
    this they would read as live and the `gone` entry, which is the line the next request actually reads,
    would not appear until some later edit happened to trigger a write.
    """
    folder = lib.song_folders.get(song_id) or song_folder(lib.root, song_id, song_label)
    path = os.path.join(folder, FEEDBACK)
    was = read_song_feedback(path)
    going = {x for x in going if x}
    live, leaving = {}, {}
    for p in lib.copies:
        if p.song != song_id or not p.pid:
            continue
        mt, vd = db.meta(p.pid), db.verdict(p.pid)
        e = {k: mt[k] for k in ("rating", "tags", "notes")}
        if p.section:
            e["section"] = p.section
        if p.origin:
            e["from"] = p.origin
        if vd["verdict"]:
            e["verdict"], e["why"], e["decided"] = vd["verdict"], vd["why"], vd["decided"]
        if p.pid in going or vd["verdict"] == "gone":
            e["hash"] = p.hash          # 1.60: what tells an Undo from a reused ID, below
        # This write NEVER drops a gone verdict, even for a pattern whose file is right there: a caller that
        # forgot `going` would otherwise destroy the one record of why a pattern was thrown away, silently.
        # Fail-safe costs a duplicated line for one write; the scan is what clears a stale verdict, because
        # only the scan can tell "it came back" from "it is on its way out".
        (leaving if (p.pid in going or vd["verdict"] == "gone") else live)[p.pid] = e
    # A gone entry is the only record of a pattern that is no longer in the library, so it is MERGED from
    # what the file already holds rather than rebuilt from the live patterns. Without the merge the first
    # write on a second PC — or after a lost database — would quietly erase every reason he has ever given.
    gone = {}
    for k, v in (was.get("gone") or {}).items():
        if k not in live:
            gone[k] = v
            continue
        # 1.60: IDs are reused (since 1.61 a section has one ID for every pattern it ever has), so a
        # live pattern under a gone entry's ID is either that pattern brought back by Undo, or a NEW pattern
        # with the old one's name. Only the first may drop the entry; the second would erase the only record
        # of why the old one went - the reason the next request reads. Without a hash it cannot be told, so
        # the entry is kept: a duplicated line costs nothing, a lost reason costs a repeated pattern.
        mine = next((p for p in lib.copies if p.pid == k and p.song == song_id), None)
        if isinstance(v, dict) and v.get("hash") and mine is not None and v["hash"] == mine.hash:
            continue
        gone[f"{k} (gone {(v or {}).get('decided') or 'before'})"] = v
    gone.update(leaving)
    for pid, vd in db.verdicts_for(song_id).items():
        if vd["verdict"] == "gone" and pid not in live:
            gone[pid] = dict(gone.get(pid) or {}, verdict="gone", why=vd["why"], decided=vd["decided"])
    out = {"song": song_id, "label": song_label or song_id, "patterns": live, "gone": gone,
           "written": time.strftime("%Y-%m-%d %H:%M")}
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    os.replace(tmp, path)
    return path


def load_song_verdicts(lib: Library, db: DB) -> int:
    """At scan: fill the database from each song's feedback.json. The file is the copy that counts — a lost
    database, or a second PC, still knows what was kept and what was thrown away and why. A newer `decided`
    wins, so this can never undo a verdict given here a moment ago. -> how many were taken in.

    The scan is also where a stale "gone" is cleared. A pattern whose file is on the disk has not been thrown
    away, so an Undo needs no code of its own: the file comes back, the scan sees it, the verdict goes. This
    belongs here and not in the write because only here is the disk the truth — during a delete the file is
    still there while the record is being written, and clearing it then would lose the reason.
    """
    n = 0
    for sid, folder in lib.song_folders.items():
        d = read_song_feedback(os.path.join(folder, FEEDBACK))
        if not d:
            continue
        entries = dict(d.get("patterns") or {})
        for pid, e in (d.get("gone") or {}).items():
            entries.setdefault(pid, dict(e, verdict="gone"))
        for pid, e in entries.items():
            if not isinstance(e, dict) or not e.get("verdict"):
                continue
            have = db.verdict(pid)
            if have["verdict"] and have["decided"] >= (e.get("decided") or ""):
                continue
            db.set_verdict(pid, sid, str(e["verdict"]), str(e.get("why") or ""), str(e.get("decided") or ""))
            n += 1
    # Last, so it also clears a stale "gone" the file just put back: a pattern whose file is on the disk has
    # not been thrown away.
    for p in lib.copies:
        if p.pid and db.verdict(p.pid)["verdict"] == "gone":
            db.set_verdict(p.pid, p.song, "")
    return n


# ------------------------------------------------------------------ Keep on PC (spec 6.5, 11.3)
def keep_on_pc(root: str, db: DB, data: bytes, name: str, kind: str, genre: str = "", part: str = "") -> str:
    """Copy a pattern found on the Deluge into User, with an ID from its genre and part. -> the new file's path."""
    p = m.read_deluge(data, name, "drum" if kind == "drum" else "")
    code = m.pattern_code(genre, part)
    if code:
        db.assign(p.hash, genre, part)
        pid = db.id_for(p.hash, code, "user")
    else:
        pid = ""
    folder = os.path.join(root, "User")
    os.makedirs(folder, exist_ok=True)
    safe = re.sub(r'[<>:"/\\|?*]', "_", _name(name))
    path = os.path.join(folder, f"{pid} {safe}.XML" if pid else f"{safe}.XML")
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(data)
    return path


# ------------------------------------------------------------------ song copies (spec 11.5, 15.1)
def safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", name).strip().rstrip(".")


def song_folder(root: str, song_id: str, song_label: str = "") -> str:
    """Studio\\Patterns\\Songs\\<song label>, the existing folder for the song when there is one."""
    base = os.path.join(root, "Songs")
    if os.path.isdir(base):
        for n in os.listdir(base):
            if _song_of(n) == song_id and os.path.isdir(os.path.join(base, n)):
                return os.path.join(base, n)
    return os.path.join(base, safe_name(song_label or song_id))


def copy_id(folder: str, song_id: str, code: str) -> str:
    """'PG01 DR', then 'PG01 DR2' … for the next free name in the song's folder (Archive counts too)."""
    taken = set()
    for f in glob.glob(os.path.join(folder, "**", "*" + EXT), recursive=True):
        taken.add(os.path.splitext(os.path.basename(f))[0].upper())
    k = 1
    while True:
        pid = f"{song_id} {code}" + (str(k) if k > 1 else "")
        if pid.upper() not in taken:
            return pid
        k += 1


def next_song_ids(root: str, song_id: str, song_label: str, code: str, n: int = 1,
                  section: str = "") -> list[str]:
    """The next `n` free pattern IDs inside a song's own folder — 'PT02 DR', 'PT02 DR2' … (1.51).

    A song's pattern is named for the song and the part, not from the library's `PTDR001` registry: the
    library mints an ID per GENRE, and a song pattern belongs to one song.

    **With a `section` there is exactly one ID, and it has no letter** — `PT02 DR Intro` (1.61, Nigel,
    13 Dec 2026: *It's too difficult to keep track of variations on requests. I just want the request to nail
    a section ... So no more A, B, C*). A song has one pattern per part per section, so the section's ID is
    the same whether or not the file exists yet: `section_exists` is what says New may not use it.
    The section is in the NAME because that is what he reads on the Deluge's file list.
    """
    if section and section.strip():
        return [section_id(song_id, code, section)]
    folder = song_folder(root, song_id, song_label)
    out = []
    taken = set()
    for f in glob.glob(os.path.join(folder, "**", "*" + EXT), recursive=True):
        taken.add(os.path.splitext(os.path.basename(f))[0].upper())
    stem = f"{song_id} {code}"
    k = 1
    while len(out) < max(1, n):
        pid = stem + (str(k) if k > 1 else "")
        if pid.upper() not in taken:
            out.append(pid)
            taken.add(pid.upper())
        k += 1
    return out


def section_id(song_id: str, code: str, section: str) -> str:
    """'PT02', 'DR', 'Intro' -> 'PT02 DR Intro' — the one ID a part of a song's section has (1.61)."""
    return f"{song_id} {code} {(section or '').strip()}".strip()


def section_exists(root: str, song_id: str, song_label: str, pid: str) -> str:
    """The live file a song pattern ID already has, or "" (1.61). Only the TOP of the song's folder counts:
    a deleted pattern is in the library's trash and an Archive holds old revisions, and neither is a pattern
    the song has. This is what makes New refuse a section the song already has and Replace refuse one it
    has not."""
    folder = song_folder(root, song_id, song_label)
    want = (pid or "").upper()
    for f in glob.glob(os.path.join(folder, "*" + EXT)):
        if os.path.splitext(os.path.basename(f))[0].upper() == want:
            return f
    return ""


def section_of(pid: str, song_id: str = "") -> str:
    """The section a song pattern's ID names — 'IM02 DR Intro' -> 'Intro'; '' for 'IM02 DR'. An ID from 1.60
    still reads with its letter ('Intro A'); `plain_section` takes the letter off."""
    bits = (pid or "").split()
    return " ".join(bits[2:]) if len(bits) > 2 and (not song_id or bits[0].upper() == song_id.upper()) else ""


_LETTER = re.compile(r"^[A-Z]{1,2}$")


def plain_section(sec: str) -> str:
    """'Intro A' -> 'Intro', 'Intro' -> 'Intro' (1.61). Only a section word from `model.SECTIONS` followed by
    a letter is a 1.60 lettered section: a section of his own called 'Groove A' was never given a letter by
    the app, and taking its A off would merge it with another."""
    bits = (sec or "").split()
    if len(bits) == 2 and bits[0] in m.SECTIONS and _LETTER.match(bits[1]):
        return bits[0]
    return (sec or "").strip()


def _content_of(path: str) -> str:
    """A song pattern file's content hash, or "" when it cannot be read. Read through `bring_forward` so an
    old file and its DRUMS-3 copy are measured alike."""
    try:
        return m.load_pattern(path).hash
    except Exception:          # noqa: BLE001 - an unreadable file is simply never called a duplicate
        return ""


def _rewrite_ids(path: str, pid: str, sec: str, old_names=()) -> dict:
    """Give a song pattern file its plain ID and section, keeping everything else. -> the JSON written."""
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    d["id"], d["section"] = pid, sec
    if (d.get("name") or "").strip() in ("", *old_names) or (d.get("name") or "").strip().lower() == sec.lower():
        d["name"] = sec
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    os.replace(tmp, path)
    return d


def unletter_sections(studio_root: str) -> list[str]:
    """1.61's one-time tidy (Nigel, 13 Dec 2026: *no more A, B, C* and, for the sections 1.60 lettered,
    *keep the latest*), made thorough in 1.61.1 (*I still have a ton of duplicate patterns in Glass Choir*).
    -> what it did, for the log.

    **Step 1, the letters.** In each song's folder every `<song> <part> <Section> <letter>` pattern is grouped
    by song, part and section, and the LATEST of each group — newest file, then highest letter — becomes the
    plain `<song> <part> <Section>`. If the plain ID is already there AND holds the same notes as one of the
    lettered files, it is a leftover copy of that one (IM02's 1.60 rename wrote the lettered files beside the
    old ones rather than in their place) and is written over by the latest; if it holds anything else it is
    his and the group is left alone.

    **Step 2, duplicates.** Any two patterns at the top of a song's folder with the same notes are one
    pattern: the one with a plain section ID is kept (`IM02 DR Intro` over `IM02 DR`, `IM02 DR Chorus` over
    `IM02 DR Chorus2`), otherwise the first by name. Same notes is the whole test — a different take on a
    section is never a duplicate, however alike the names are.

    Everything that goes, goes through `sm/deletion.py`, so History › Deleted can put it back. The song card's
    lines and the song's feedback.json follow each ID to the pattern it now is; a line for a superseded
    letter is taken off. Nothing on the Deluge's card is touched. Idempotent: a folder with no letters and
    no duplicates is read and nothing is written."""
    from sm import deletion as D
    proot = os.path.join(studio_root, "Patterns")
    songs = os.path.join(proot, "Songs")
    if not os.path.isdir(songs):
        return []
    out: list[str] = []
    renamed: dict = {}            # song ID -> {old ID: the ID it is now}
    dropped: dict = {}            # song ID -> {old ID}
    going: list = []
    for name in sorted(os.listdir(songs)):
        folder = os.path.join(songs, name)
        if not os.path.isdir(folder) or name.lower() in marker.SKIP:
            continue
        ren: dict = {}
        drop: set = set()
        # ---------------------------------------------------------------- step 1: the letters
        groups: dict = {}
        for f in sorted(glob.glob(os.path.join(folder, "*" + EXT))):
            pid = os.path.splitext(os.path.basename(f))[0]
            bits = pid.split()
            if len(bits) != 4 or bits[2] not in m.SECTIONS or not _LETTER.match(bits[3]):
                continue
            groups.setdefault((bits[0], bits[1], bits[2]), []).append((f, pid, bits[3]))
        for (sid, code, sec), files in sorted(groups.items()):
            plain = section_id(sid, code, sec)
            target = os.path.join(folder, plain + EXT)
            files.sort(key=lambda x: (os.path.getmtime(x[0]), len(x[2]), x[2]))
            keep, rest = files[-1], files[:-1]
            if os.path.exists(target):
                there = _content_of(target)
                if not there or there not in {_content_of(x[0]) for x in files}:
                    out.append(f"{name}: {plain} is a pattern of its own, so its lettered ones were left alone")
                    continue
            try:
                _rewrite_ids(keep[0], plain, sec, (keep[1], f"{sec} {keep[2]}"))
            except (OSError, ValueError) as e:
                out.append(f"{name}: {keep[1]} left alone ({e})")
                continue
            # The plain file, when there is one, holds the same notes as one of the lettered files (checked
            # above), and that file goes to the trash below — so writing over it loses nothing.
            os.replace(keep[0], target)
            ren[keep[1]] = plain
            for f, pid, _ in rest:
                going.append(f)
                drop.add(pid)
            out.append(f"{name}: {keep[1]} is now {plain}"
                       + (f"; {', '.join(x[1] for x in rest)} deleted" if rest else ""))
        # ---------------------------------------------------------------- step 2: duplicates
        gone_now = set(going)
        by_notes: dict = {}
        for f in sorted(glob.glob(os.path.join(folder, "*" + EXT))):
            if f in gone_now:
                continue
            h = _content_of(f)
            if h:
                by_notes.setdefault(h, []).append(f)
        for h, files in sorted(by_notes.items()):
            if len(files) < 2:
                continue
            def rank(f):
                pid = os.path.splitext(os.path.basename(f))[0]
                bits = pid.split()
                plain_section = len(bits) == 3 and bits[2] in m.SECTIONS
                return (0 if plain_section else 1, pid)
            files.sort(key=rank)
            keeper = os.path.splitext(os.path.basename(files[0]))[0]
            bits = keeper.split()
            if len(bits) == 3 and bits[2] in m.SECTIONS:
                try:
                    _rewrite_ids(files[0], keeper, bits[2])
                except (OSError, ValueError):
                    pass
            for f in files[1:]:
                pid = os.path.splitext(os.path.basename(f))[0]
                going.append(f)
                ren[pid] = keeper
                for k, v in list(ren.items()):           # a letter that became this one follows it
                    if v == pid:
                        ren[k] = keeper
            out.append(f"{name}: {', '.join(os.path.splitext(os.path.basename(f))[0] for f in files[1:])} "
                       f"{'is a copy' if len(files) == 2 else 'are copies'} of {keeper}, deleted")
        if not ren and not drop:
            continue
        sid = name.split()[0].upper()
        renamed.setdefault(sid, {}).update(ren)
        dropped.setdefault(sid, set()).update(drop)
        # the song's feedback.json follows the IDs, so a verdict he gave stays with the pattern
        fb = os.path.join(folder, FEEDBACK)
        d = read_song_feedback(fb)
        pats = d.get("patterns") or {}
        moved = False
        for old, now in ren.items():
            if old in pats and old != now:
                e = pats.pop(old)
                pats.setdefault(now, e)
                moved = True
        if moved:
            tmp = fb + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(d, fh, indent=1)
            os.replace(tmp, fb)
    if going:
        plan = D.plan_files(studio_root, "Patterns", going, what="Patterns")
        plan.title = "duplicate and lettered song patterns (1.61 keeps one per section)"
        rec = D.run(plan)
        out += [f"couldn't delete {x}" for x in rec.problems]
    if renamed or dropped:
        out += _unletter_cards(studio_root, renamed, dropped)
    return out


def _unletter_cards(studio_root: str, renamed: dict, dropped: dict) -> list[str]:
    """The card half of `unletter_sections`: a line for the kept pattern follows it to its plain ID (a
    clip's "closest to" as well), and a line for a deleted one comes off. A card that cannot be read is left
    alone and said so, never half-written."""
    from sm import song as S
    songs = os.path.join(studio_root, "Songs")
    out: list[str] = []
    if not os.path.isdir(songs):
        return out
    for name in sorted(os.listdir(songs)):
        folder = os.path.join(songs, name)
        if not os.path.isdir(folder) or name.lower() in marker.SKIP:
            continue
        for f in sorted(os.listdir(folder)):
            if not f.lower().endswith(".song"):
                continue
            try:
                card = S.load(os.path.join(folder, f))
            except S.SongError as e:
                out.append(f"{f} left alone ({e})")
                continue
            ren, drop = renamed.get(card.sid.upper(), {}), dropped.get(card.sid.upper(), set())
            if not ren and not drop:
                continue
            lines, changed = [], False
            for x in card.patterns():
                pid = x.get("id", "")
                if pid in drop:
                    changed = True
                    continue
                if pid in ren:
                    x["id"], changed = ren[pid], True
                near = x.get("near")
                if isinstance(near, dict) and near.get("id") in ren:
                    near["id"], changed = ren[near["id"]], True
                elif isinstance(near, dict) and near.get("id") in drop:
                    x.pop("near", None)
                    changed = True
                lines.append(x)
            if changed:
                card.d["patterns"] = lines
                card.save()
                out.append(f"{card.label}: pattern lines follow the plain section IDs")
    return out


def make_song_copy(root: str, p, song_id: str, song_label: str = "", origin: str = "") -> str:
    """Duplicate a pattern as a song's own copy (spec 11.5). -> the new file's path."""
    code = m.PARTS.get(p.part) or {"kit": "DR", "drum": "PR"}.get(p.kind, "LD")
    folder = song_folder(root, song_id, song_label)
    os.makedirs(folder, exist_ok=True)
    pid = copy_id(folder, song_id, code)
    d = m.pattern_to_dict(p)
    d.update({"id": pid, "name": m.PART_TITLES.get(m.PART_OF_CODE.get(code, ""), code), "revision": 1,
              "song": song_id, "from": origin or p.pid, "made": time.strftime("%Y-%m-%d")})
    if not d.get("part"):
        d["part"] = m.PART_OF_CODE.get(code, "lead")
    path = os.path.join(folder, pid + EXT)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, path)
    return path


def retire_copy(p) -> str:
    """Move a song copy into its song folder's Archive. -> where it went."""
    dest = os.path.join(os.path.dirname(p.path), "Archive")
    os.makedirs(dest, exist_ok=True)
    dst = os.path.join(dest, os.path.basename(p.path))
    k = 2
    while os.path.exists(dst):
        dst = os.path.join(dest, f"{os.path.splitext(os.path.basename(p.path))[0]} ({k}){EXT}")
        k += 1
    shutil.move(p.path, dst)
    return dst


def copy_song_copies(root: str, old_id: str, new_id: str, new_label: str) -> list[str]:
    """Make a song copy of a song (spec 15.2): every song copy of the old song copied for the new one, 'from' the
    old copy. -> the new IDs."""
    old = song_folder(root, old_id)
    if not os.path.isdir(old):
        return []
    out = []
    for f in sorted(glob.glob(os.path.join(old, "*" + EXT))):
        try:
            p = m.load_pattern(f, "song")
        except m.SetError:
            continue
        path = make_song_copy(root, p, new_id, new_label, origin=p.pid)
        out.append((os.path.splitext(os.path.basename(path))[0], p.pid))
    return out


# ------------------------------------------------------------------ TRIG out of the library (1.50)
TRIG_ROW_NAME = "trig"


def drop_trig_rows(root: str) -> list[str]:
    """Take the TRIG notes out of every pattern file in the library. -> what changed (relative paths).

    1.50, Nigel 12 Dec 2026: *remove the TRIG row, I'm never going to use it*. DRUMS-2 went from sixteen rows
    to fifteen, so a note on row 15 now addresses a row the standard has not got. His library held 219 such
    notes across seventeen patterns.

    **It matches on the row NAME, not on an index.** A `.pmpat` stores each note's row by name (`"trig"`), and
    `pattern_to_dict` hands a loaded file's own dict straight back, so the strip is done on the raw JSON: that
    way every other field, and every field this app has never heard of, survives untouched. Matching on the
    name also means one rule covers DRUMS-2 (TRIG was row 15) and DRUMS-1 (row 8) without knowing either
    number — and a file whose layout is missing or retired is handled by the same line.

    **Archive folders are left alone.** They are older revisions, kept so `deluge.match()` can still name a
    file on the card as a revision of a pattern; rewriting them would change the hashes that recognise them.
    `model.trigger_rows` reads `standards.WAS_TRIGGER_ROW`, so those revisions still match a clip.

    Idempotent: a file with no TRIG note is not opened for writing, so running this again does nothing.
    """
    from sm import trash
    done = []
    for d in SOURCES:
        base = os.path.join(root, d)
        for dirpath, dirs, files in os.walk(base):
            rel = os.path.relpath(dirpath, root)
            dirs[:] = [x for x in dirs if x not in marker.SKIP and x not in trash.ALL
                       and x.lower() != "archive"]
            if _archived(rel):
                continue
            for f in files:
                if not f.lower().endswith(EXT):
                    continue
                p = os.path.join(dirpath, f)
                try:
                    with open(p, encoding="utf-8") as fh:
                        dd = json.load(fh)
                except (OSError, ValueError) as e:
                    log.warning("Couldn't read %s for the TRIG strip: %s", p, e)
                    continue
                notes = dd.get("notes")
                if not isinstance(notes, list):
                    continue
                kept = [n for n in notes
                        if not (isinstance(n, (list, tuple)) and len(n) > 2
                                and str(n[2]).lower() == TRIG_ROW_NAME)]
                claim = dd.get("standards")
                live = [s for s in claim if not S.retired(str(s))] if isinstance(claim, list) else None
                if len(kept) == len(notes) and (live is None or live == claim):
                    continue
                dd["notes"] = kept
                if live is not None:
                    dd["standards"] = live
                try:
                    with open(p, "w", encoding="utf-8") as fh:
                        json.dump(dd, fh, indent=1)
                except OSError as e:
                    log.warning("Couldn't rewrite %s: %s", p, e)
                    continue
                gone = len(notes) - len(kept)
                done.append(os.path.relpath(p, root) + (f" ({gone} TRIG notes)" if gone else " (standards)"))
                log.info("Took %d TRIG note(s) out of %s", gone, p)
    return done


# ------------------------------------------------------------------ the library into DRUMS-3 (1.58)
DRUMS2_RECORD = "drums2-hashes.json"


def _drums2_record(root: str) -> dict:
    """{hash in DRUMS-2's rows: pattern ID}, as `to_drums3` wrote it down before converting each file."""
    try:
        with open(os.path.join(root, OWN, DRUMS2_RECORD), encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {h: pid for h, pid in (d.get("hashes") or {}).items() if isinstance(pid, str)} \
        if isinstance(d, dict) else {}


def _d2_hash(dd: dict) -> str:
    """The content hash a kit .pmpat had in DRUMS-2's rows, from the raw file, Vocal included."""
    names = S.D2_ROWS
    out = []
    for n in dd.get("notes") or []:
        if not (isinstance(n, (list, tuple)) and len(n) >= 7) or str(n[2]).lower() not in names:
            return ""
        try:
            out.append((int(n[0]), int(n[1]), names.index(str(n[2]).lower()), int(n[3]), int(n[4]),
                        m.iter_code(n[5]), m.FILL_WORDS.get(n[6], 0)))
        except (ValueError, TypeError):
            return ""
    bars = int(dd.get("bars") or 0)
    return m.content_hash("kit", bars * m.BAR, out, 0) if out else ""


def to_drums3(root: str) -> list[str]:
    """Rewrite every kit pattern in the library from DRUMS-2 to DRUMS-3. -> what changed (relative paths).

    1.58, Nigel 12 Dec 2026: *Review Studio Manager for all references to DRUMS-2 and make sure that they are
    now DRUMS-3*, and then the full switch - the library is written in DRUMS-3, not just sent in it.

    **A .pmpat names its rows**, and DRUMS-2's row names are the vocabulary's own voices, so the change to a
    file is small: `layout` becomes "DRUMS-3", the Vocal notes go (Nigel: *drop them*), and a `standards`
    claim loses DRUMS-2 and DRUMS-3. `model.bring_forward` does exactly this on the way in, so this is the
    same edit written back - one rule, two places it is applied, and they cannot disagree. Like the TRIG
    strip it edits the raw JSON, so every field this app has never heard of survives.

    **The hash moves, because the row INDEX moves** (the kick stays row 0; the snare goes from 2 to 1), so
    before a file is rewritten its DRUMS-2 hash is written down in `_Studio Manager/drums2-hashes.json`.
    `scan` reads it back into `old_hashes`, so a card file sent before 1.58 is named as an older copy of its
    pattern rather than read as one of Nigel's own - the 1.33.4 trap. It is the only record of a pattern
    whose Vocal notes went, because nothing can recompute that hash afterwards.

    **Archive folders are left alone**, as the TRIG strip left them: they are read through `bring_forward`
    anyway, and rewriting them would change the revisions `deluge.match()` names old card files by.
    Idempotent: a file already in DRUMS-3 is not opened for writing.
    """
    from sm import trash
    done = []
    rec_path = os.path.join(root, OWN, DRUMS2_RECORD)
    record = _drums2_record(root)
    for d in SOURCES:
        base = os.path.join(root, d)
        for dirpath, dirs, files in os.walk(base):
            rel = os.path.relpath(dirpath, root)
            dirs[:] = [x for x in dirs if x not in marker.SKIP and x not in trash.ALL
                       and x.lower() != "archive"]
            if _archived(rel):
                continue
            for f in sorted(files):
                if not f.lower().endswith(EXT):
                    continue
                p = os.path.join(dirpath, f)
                try:
                    with open(p, encoding="utf-8") as fh:
                        dd = json.load(fh)
                except (OSError, ValueError) as e:
                    log.warning("Couldn't read %s for DRUMS-3: %s", p, e)
                    continue
                if not isinstance(dd, dict) or dd.get("format") != m.PATTERN_FORMAT:
                    continue
                new = m.bring_forward(dd)
                if new is dd:
                    continue
                was = (dd.get("layout") or S.UNSAID) if m._is_kit(dd) else ""
                h = _d2_hash(dd) if was == "DRUMS-2" else ""
                if h and dd.get("id"):
                    record[h] = str(dd["id"])
                    os.makedirs(os.path.dirname(rec_path), exist_ok=True)
                    tmp = rec_path + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as fh:    # written BEFORE the file it describes
                        json.dump({"format": "studio-manager-drums2-hashes", "hashes": record}, fh, indent=1)
                    os.replace(tmp, rec_path)
                tmp = p + ".tmp"
                try:
                    with open(tmp, "w", encoding="utf-8") as fh:
                        json.dump(new, fh, indent=1)
                    os.replace(tmp, p)
                except OSError as e:
                    log.warning("Couldn't rewrite %s: %s", p, e)
                    continue
                gone = len(dd.get("notes") or []) - len(new.get("notes") or [])
                what = f"{was} -> DRUMS-3" if was else "standards"
                done.append(os.path.relpath(p, root) + f" ({what}" + (f", {gone} notes dropped)" if gone else ")"))
                log.info("Brought %s into DRUMS-3 (%d note(s) dropped)", p, gone)
    return done
