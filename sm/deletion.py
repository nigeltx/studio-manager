"""Delete what you made, from any section (1.30).

Nigel, 7 Dec 2026: *I need the ability to delete artifacts that i create, such as patches and songs, from the
library.* Until now every section's rules said the opposite — "the library is never written except new reads",
"never delete a card file" — because the libraries live on Drive and are the only copy of his work. So this is
the one place that may remove something from a library, and it does it the way the card already works: by moving.

**Nothing is deleted.** A deleted file is moved into its own library's own folder, `_Studio Manager\\Trash\\<date
time>\\<path>`, which is inside the folder every scanner and `sm/freshness.py` already skips (`marker.SKIP`, and
the `_` prefix), so a deleted thing does not come back as a source and does not even count as the library having
changed. The move is a rename within one library root, so it is instant whatever the file's size — a song folder
with a gigabyte of recordings in it costs nothing.

Three rules decide what may go, from the three answers Nigel gave on 7 Dec 2026:

- **Only what you made.** `MINE` lists the areas of each library that are his own work — a synth's
  Sources\\User and Sources\\AI, Patterns' Imported and User, every library's Songs copies. Factory, Paid and
  Free stay locked, as they have always been, and so do Backups (the safety net), the app's own folders, and the
  trash itself. A locked path is not silently dropped: it comes back on the plan with its reason, so the
  confirmation can show why.
- **It goes to the trash, and Undo puts it back.** Every run writes one record to
  `Studio\\_Studio Manager\\deletes.json`, newest first, and `undo()` reverses it. Undo never writes over
  something that is there again — a file Nigel has since re-read or re-saved wins, and the record says so.
- **An ID is never freed.** Nothing here touches ids.json or the `*_last` tables. A deleted song's number stays
  used, exactly as `sm/regenre.py` keeps the old number used after a genre change, so a number can never come to
  mean two different songs. Patch, pattern, sample and kit IDs are keyed by content hash, so undoing a delete —
  or re-reading the same sound later — brings its own ID back.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import time
from dataclasses import dataclass, field

from sm import marker, songcopies

log = logging.getLogger("sm.deletion")

TRASH = "Trash"                       # <library>\_Studio Manager\Trash\<date time>\<path>
HISTORY = "deletes.json"              # Studio\_Studio Manager\deletes.json
KEEP_RECORDS = 400                    # the history is a list, not an archive

# The libraries, each a folder of the Studio folder. The name is what a record stores, so the trash can still be
# found when the Studio folder itself has moved.
LIBRARIES = ("Songs", "Patterns", "Patches", "Samples", "Kits", "Effects")   # 1.62: Effects

# What counts as "what you made", per library: the start of a path inside that library. "*" is any one folder — a
# synth, an AI, a pack, a song. A path must be strictly BELOW one of these, so the area folders themselves
# (Sources\User, Songs) can never be deleted, only what is in them.
MINE = {
    # A song's folder sits straight under Studio\Songs, so anything below the root may go — except what NEVER
    # and the ID check rule out. "Never rename or move anything in Studio\Songs that the app didn't make" is kept
    # by the caller, which builds the plan from the Studio's own song list rather than from a path.
    "Songs":    ((),),
    "Patterns": (("AI", "*"), ("Imported",), ("User",), ("Songs",)),
    "Patches":  (("*", "Sources", "AI", "*"), ("*", "Sources", "User"), ("*", "Songs")),
    "Samples":  (("AI", "*"), ("User",), ("Songs",)),
    "Kits":     (("*", "Sources", "AI", "*"), ("*", "Sources", "User"), ("*", "Songs")),
    # 1.62: your own settings and a song's copies. A device's Default is never deleted, only changed.
    "Effects":  (("*", "User"), ("*", "Songs")),
}

# Folders that are off limits wherever they appear in a path, at any depth.
#   the app's own folders   its index, IDs, tags, the trash itself
#   Backups                 dated dumps of a synth or a device: the thing you put it back from
#   Read                    the raw XML a kit came off the card as, kept as the proof of what was read
NEVER = {TRASH.lower(), "backups", "read", *marker.SKIP}

# Source types the app has never written and still will not. Named so the reason can say which one.
LOCKED = ("Factory", "Paid", "Free")


# --------------------------------------------------------------------------------- the plan
@dataclass
class Item:
    """One file or folder a delete would move."""
    library: str                      # "Songs", "Patterns", …
    rel: str                          # its path inside that library
    label: str = ""                   # what to show
    what: str = ""                    # the group it belongs to on the confirmation ("Patterns", "Patches (Take 5)")
    kind: str = "file"                # "file" or "dir"
    optional: bool = False            # a song's copies: tickable, off nothing
    chosen: bool = True               # whether it is ticked
    problem: str = ""                 # set when it may not go, and why
    size: int = 0

    @property
    def ok(self) -> bool:
        return not self.problem

    def path(self, studio_root: str) -> str:
        return os.path.join(root_of(studio_root, self.library), self.rel)


@dataclass
class Plan:
    studio_root: str
    title: str = ""                              # "PG04 Ember Gate", "3 patches"
    items: list = field(default_factory=list)

    @property
    def going(self) -> list:
        return [i for i in self.items if i.ok and i.chosen]

    @property
    def blocked(self) -> list:
        return [i for i in self.items if not i.ok]

    @property
    def ok(self) -> bool:
        return bool(self.going)

    @property
    def bytes(self) -> int:
        return sum(i.size for i in self.going)


@dataclass
class Record:
    """What one delete did, as kept in the history and read back by Undo."""
    at: float = 0.0
    stamp: str = ""
    title: str = ""
    moves: list = field(default_factory=list)    # {library, rel, trash, kind}
    undone_at: float = 0.0
    problems: list = field(default_factory=list)

    def d(self) -> dict:
        return {"at": self.at, "stamp": self.stamp, "title": self.title, "moves": self.moves,
                "undone_at": self.undone_at, "problems": self.problems}

    @staticmethod
    def of(d: dict) -> "Record":
        return Record(at=float(d.get("at") or 0), stamp=d.get("stamp") or "", title=d.get("title") or "",
                      moves=list(d.get("moves") or []), undone_at=float(d.get("undone_at") or 0),
                      problems=list(d.get("problems") or []))

    @property
    def undone(self) -> bool:
        return bool(self.undone_at)


# --------------------------------------------------------------------------------- places
def root_of(studio_root: str, library: str) -> str:
    return os.path.join(studio_root, library)


def trash_dir(studio_root: str, library: str, stamp: str = "") -> str:
    p = os.path.join(root_of(studio_root, library), marker.NAME, TRASH)
    return os.path.join(p, stamp) if stamp else p


def stamp_now(when=None) -> str:
    return time.strftime("%Y-%m-%d %H%M%S", time.localtime(when or time.time()))


def _parts(rel: str) -> list[str]:
    return [p for p in (rel or "").replace("\\", "/").split("/") if p and p != "."]


# --------------------------------------------------------------------------------- the locks
def _matches(parts: list[str], shape: tuple) -> bool:
    """True when `parts` is strictly below `shape`, where '*' is any one folder."""
    if len(parts) <= len(shape):
        return False
    return all(s == "*" or p.lower() == s.lower() for p, s in zip(parts, shape))


def why_not(library: str, rel: str) -> str:
    """Why this path may not be deleted, or "" when it may be."""
    parts = _parts(rel)
    if not parts:
        return "That is the library itself."
    if ".." in parts:
        return "That is outside the library."
    if "::" in rel:                                  # a zip is read in place, so a member is not a file
        return "That is inside a zip — only the whole zip can be deleted."
    for p in parts:
        if p.lower() in NEVER:
            if p.lower() in marker.SKIP:
                return "That is the app's own folder."
            return f"{p} is never changed by the app."
    shapes = MINE.get(library)
    if shapes is None:
        return f"{library} isn't a library this can delete from."
    for p in parts:
        for locked in LOCKED:
            if p.lower() == locked.lower():
                return f"{locked} is locked — only what you made can be deleted."
    if not any(_matches(parts, s) for s in shapes):
        return "Only what you made can be deleted — your own User and AI folders, and a song's own copies."
    return ""


def _size(path: str) -> int:
    if os.path.isfile(path):
        try:
            return os.path.getsize(path)
        except OSError:
            return 0
    total = 0
    for here, _d, files in os.walk(path):
        for n in files:
            try:
                total += os.path.getsize(os.path.join(here, n))
            except OSError:
                pass
    return total


# --------------------------------------------------------------------------------- making a plan
def item_for(studio_root: str, library: str, path: str, label: str = "", what: str = "",
             optional: bool = False) -> Item:
    """One Item for a path on disk, with its reason filled in when it may not go."""
    root = root_of(studio_root, library)
    try:
        rel = os.path.relpath(path, root)
    except ValueError:                                   # another drive altogether
        rel = path
    it = Item(library=library, rel=rel, label=label or os.path.basename(path.rstrip("\\/")),
              what=what or library, optional=optional, chosen=True)
    if rel.startswith(".."):
        it.problem = "That is outside the library."
        return it
    it.problem = why_not(library, rel)
    if not os.path.exists(path):
        it.problem = it.problem or "It isn't there any more."
        return it
    it.kind = "dir" if os.path.isdir(path) else "file"
    if it.ok:
        it.size = _size(path)
    return it


def plan_files(studio_root: str, library: str, paths, what: str = "", labels: dict | None = None) -> Plan:
    """A plan for files or folders picked in one section's list."""
    p = Plan(studio_root=studio_root)
    for path in paths:
        p.items.append(item_for(studio_root, library, path, (labels or {}).get(path, ""), what))
    n = len(p.going)
    p.title = p.items[0].label if len(p.items) == 1 else f"{n:,} item{'' if n == 1 else 's'}"
    return p


def plan_song(studio_root: str, sid: str, label: str, folder: str) -> Plan:
    """A plan for a whole song: its own folder, then its copies in each library — each of those optional, so the
    confirmation can keep a pattern or a kit that is worth reusing."""
    p = Plan(studio_root=studio_root, title=label or sid)
    p.items.append(item_for(studio_root, "Songs", folder, os.path.basename(folder.rstrip("\\/")), "Songs"))
    for what, d in songcopies.copy_dirs(studio_root, sid):
        library = what.split(" (")[0]
        p.items.append(item_for(studio_root, library, d, os.path.basename(d), what, optional=True))
    return p


# --------------------------------------------------------------------------------- doing it
def _free_name(path: str) -> str:
    """`path`, or the next name beside it that is not taken. Nothing in the trash is ever written over."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    for n in range(2, 1000):
        cand = f"{stem} ({n}){ext}"
        if not os.path.exists(cand):
            return cand
    return f"{stem} ({int(time.time())}){ext}"


def run(plan: Plan, stamp: str = "") -> Record:
    """Move everything the plan is going to move into the trash, and write the record. Never deletes; a move that
    fails is reported and the rest still go, so the record always says exactly what happened."""
    stamp = stamp or stamp_now()
    rec = Record(at=time.time(), stamp=stamp, title=plan.title)
    for it in plan.going:
        src = it.path(plan.studio_root)
        dest = _free_name(os.path.join(trash_dir(plan.studio_root, it.library, stamp), it.rel))
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.move(src, dest)                       # a rename inside one library root: instant, any size
        except OSError as e:
            log.warning("Couldn't move %s: %s", src, e)
            rec.problems.append(f"{it.label}: {e}")
            continue
        rec.moves.append({"library": it.library, "rel": it.rel, "kind": it.kind,
                          "trash": os.path.relpath(dest, root_of(plan.studio_root, it.library))})
        log.info("%s: %s -> %s", it.library, it.rel, rec.moves[-1]["trash"])
    if rec.moves:
        remember(plan.studio_root, rec)
    return rec


def undo(studio_root: str, rec: Record) -> list[str]:
    """Put a delete back. -> what could not be put back, and why. A file that is there again is left alone: it is
    newer than the one in the trash, so it wins."""
    problems = []
    for mv in list(rec.moves):
        root = root_of(studio_root, mv["library"])
        src, dest = os.path.join(root, mv["trash"]), os.path.join(root, mv["rel"])
        if not os.path.exists(src):
            problems.append(f"{mv['rel']}: it isn't in the trash any more.")
            continue
        if os.path.exists(dest):
            problems.append(f"{mv['rel']}: there is something there again, so it was left in the trash.")
            continue
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.move(src, dest)
        except OSError as e:
            problems.append(f"{mv['rel']}: {e}")
            continue
        log.info("%s: %s put back", mv["library"], mv["rel"])
    rec.undone_at = time.time()
    rec.problems = problems
    _save(studio_root, [rec if r.at == rec.at else r for r in history(studio_root)])
    return problems


# --------------------------------------------------------------------------------- the history
def history_path(studio_root: str) -> str:
    return os.path.join(studio_root, marker.NAME, HISTORY)


def history(studio_root: str) -> list[Record]:
    """Every delete, newest first."""
    try:
        with open(history_path(studio_root), encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return []
    recs = [Record.of(d) for d in (raw.get("deletes") if isinstance(raw, dict) else raw) or []]
    return sorted(recs, key=lambda r: r.at, reverse=True)


def _save(studio_root: str, recs: list[Record]):
    path = history_path(studio_root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    recs = sorted(recs, key=lambda r: r.at, reverse=True)[:KEEP_RECORDS]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"deletes": [r.d() for r in recs]}, f, indent=1)
    os.replace(tmp, path)


def remember(studio_root: str, rec: Record):
    _save(studio_root, [rec] + history(studio_root))


# --------------------------------------------------------------------------------- emptying it
def in_trash(studio_root: str) -> list[tuple[str, int, float]]:
    """(folder, bytes, when) for every dated folder in every library's trash, newest first."""
    out = []
    for lib in LIBRARIES:
        base = trash_dir(studio_root, lib)
        if not os.path.isdir(base):
            continue
        for n in sorted(os.listdir(base)):
            d = os.path.join(base, n)
            if os.path.isdir(d):
                try:
                    when = os.path.getmtime(d)
                except OSError:
                    when = 0.0
                out.append((d, _size(d), when))
    return sorted(out, key=lambda t: t[2], reverse=True)


def empty(studio_root: str, before: float | None = None) -> tuple[int, int]:
    """Really delete the trash — the one place in the app that does, and only when asked. `before`: leave anything
    newer than this. -> (folders removed, bytes freed)."""
    gone = freed = 0
    for d, size, when in in_trash(studio_root):
        if before is not None and when >= before:
            continue
        try:
            shutil.rmtree(d)
        except OSError as e:
            log.warning("Couldn't empty %s: %s", d, e)
            continue
        gone, freed = gone + 1, freed + size
        log.info("emptied %s (%s bytes)", d, size)
    # Emptying takes Undo with it, so the records go too — all of them, or just the ones emptied.
    kept = [] if before is None else [r for r in history(studio_root) if r.at >= before]
    _save(studio_root, kept)
    return gone, freed
