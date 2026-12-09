"""What was normalized on the MPC, and whether it is still normalized (1.33).

Akai's own content gets updated. MPC 3 rewrites a program when you save it, an expansion can be reinstalled,
and a firmware update can replace factory kits outright — and every one of those puts Akai's pad-to-note map
back, silently, in a file that looks untouched from the outside. A normalized kit that has been overwritten
does not fail: it plays, and plays the wrong instrument on every row. That is the failure this module exists
to notice.

So each normalization is recorded with **two** fingerprints, and they answer different questions:

    written_sha1   the file exactly as this app left it. Differs -> something wrote to the file.
    map            voice -> pad, and the standard's note for each. Differs -> the normalization is gone.

Both are needed because they come apart. Bench check 38 — whether the MPC rewrites a card file when it loads
one — is still open, so a file may well change without the map changing, and reporting that as "your
normalization is gone" would train Nigel to ignore the warning. The states below keep them apart:

    ok          the file is byte for byte as the app wrote it
    rewritten   the file changed, but every recorded voice still answers its note. Nothing to do
    lost        the file changed and the map no longer matches. Normalize it again
    missing     the file is not there any more
    unknown     the file is there and was never normalized by this app

`lost` is the only state that calls for action, and `Revert` is its opposite number: it puts back the original
this app kept, for a kit Nigel would rather have as Akai shipped it.

**The originals live in the library, not on the card** (Nigel's choice, 8 December 2026). A backup kept on the
card it protects dies with the card, and Drive backs the library up. They go under the Kits library's own
folder — `Kits\\_Studio Manager\\MPC originals\\<pack>\\` — which every scanner and `sm/freshness.py` already
skip, so a kept original can never come back as a source.
"""
from __future__ import annotations

import json
import os
import shutil
import time

from sm import marker
from sm.kits.library import mpcnorm

FILE = "mpc-normalized.json"
ORIGINALS = "MPC originals"

OK, REWRITTEN, LOST, MISSING, UNKNOWN = "ok", "rewritten", "lost", "missing", "unknown"

STATE_LABEL = {
    OK: "Normalized",
    REWRITTEN: "Normalized (file changed)",
    LOST: "Overwritten — normalize again",
    MISSING: "Not on the device",
    UNKNOWN: "Not normalized",
}

# Said plainly, because this line is what Nigel reads in the list and acts on.
STATE_WHY = {
    OK: "exactly as the app left it",
    REWRITTEN: "something rewrote the file, but every voice still answers its note",
    LOST: "the pad-to-note map is no longer the app's — an update or a save on the MPC put Akai's back",
    MISSING: "the program is not on the device any more",
    UNKNOWN: "this program has never been normalized",
}


def record_dir(kits_root: str) -> str:
    return os.path.join(kits_root, marker.NAME)


def record_path(kits_root: str) -> str:
    return os.path.join(record_dir(kits_root), FILE)


def originals_dir(kits_root: str, pack: str = "") -> str:
    out = os.path.join(record_dir(kits_root), ORIGINALS)
    return os.path.join(out, pack) if pack else out


def key_of(pack: str, name: str) -> str:
    """The identity of a program in the record: its pack folder and its file name.

    Deliberately not the full path. The same card is D: one day and E: the next, and the same pack sits on the
    card and on the internal drive — so a path would make one program look like two, and a drive letter would
    make every entry go stale when Windows felt like it.
    """
    return f"{pack}/{name}" if pack else name


class Record:
    """`Kits\\_Studio Manager\\mpc-normalized.json`, read and written whole.

    Small by nature — one short entry per drum program, a few hundred at most — so there is no database and
    no partial write. It is merged on save the way `sm/idfile.py` merges IDs, so a second PC that normalized a
    different pack does not lose it.
    """

    def __init__(self, kits_root: str = ""):
        self.root = kits_root
        self.entries: dict[str, dict] = {}
        if kits_root:
            self.load()

    # ---------------------------------------------------------------- file
    def load(self) -> "Record":
        path = record_path(self.root)
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            self.entries = {}
            return self
        if isinstance(data, dict):
            self.entries = {k: v for k, v in (data.get("programs") or {}).items() if isinstance(v, dict)}
        return self

    def save(self) -> str:
        """Merge with what is on disk and write. Returns the path."""
        on_disk = Record().__class__.__new__(Record)
        on_disk.root, on_disk.entries = self.root, {}
        on_disk.load()
        merged = dict(on_disk.entries)
        merged.update(self.entries)
        self.entries = merged
        os.makedirs(record_dir(self.root), exist_ok=True)
        path = record_path(self.root)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"format": "studio-manager-mpc-normalized", "programs": merged}, fh,
                      indent=1, sort_keys=True)
        os.replace(tmp, path)
        return path

    # ---------------------------------------------------------------- entries
    def get(self, pack: str, name: str) -> dict | None:
        return self.entries.get(key_of(pack, name))

    def put(self, plan: "mpcnorm.Plan", path: str, where: str = "", by: str = "app",
            original: str = "") -> dict:
        """Record one finished normalization. `path` is the file as the app has just left it."""
        entry = {
            "pack": plan.pack,
            "name": plan.name,
            "where": where,
            "normalized": time.strftime("%Y-%m-%d %H:%M"),
            "by": by,
            "standard": mpcnorm.STANDARD,
            "written_sha1": mpcnorm.sha1(path),
            "map": plan.map_of(),
            "silent": list(plan.missing),
            "original": original,
        }
        self.entries[key_of(plan.pack, plan.name)] = entry
        return entry

    def forget(self, pack: str, name: str) -> None:
        self.entries.pop(key_of(pack, name), None)

    # ---------------------------------------------------------------- the check
    def state_of(self, path: str, pack: str = "", name: str = "") -> tuple[str, str]:
        """(state, a sentence saying why) for one program on a device."""
        pack = pack or os.path.basename(os.path.dirname(path))
        name = name or os.path.basename(path)
        entry = self.get(pack, name)
        if not os.path.exists(path):
            return (MISSING, STATE_WHY[MISSING]) if entry else (MISSING, "not on the device")
        if not entry:
            return UNKNOWN, STATE_WHY[UNKNOWN]
        if entry.get("written_sha1") and mpcnorm.sha1(path) == entry["written_sha1"]:
            return OK, STATE_WHY[OK]
        # The file changed. Which kind of change is it?
        try:
            notes = mpcnorm.current_notes(path)
        except (mpcnorm.Unreadable, OSError) as e:
            return LOST, f"the file changed and will not read as a program ({e})"
        want = mpcnorm.notes_of_standard()
        off = [v for v, pad in (entry.get("map") or {}).items()
               if v in want and (not 1 <= int(pad) <= 128 or notes[int(pad) - 1] != want[v])]
        if off:
            # How many moved matters more than which four happen to come first in the alphabet, so lead with
            # the count: one voice off is a kit somebody edited, ten is an update that replaced the file.
            some = ", ".join(sorted(off)[:3])
            more = f" and {len(off) - 3} more" if len(off) > 3 else ""
            return LOST, f"{STATE_WHY[LOST]} ({len(off)} voices moved: {some}{more})"
        return REWRITTEN, STATE_WHY[REWRITTEN]

    def check(self, paths) -> list[tuple]:
        """[(path, state, why)] for a list of programs, in the order given."""
        return [(p, *self.state_of(p)) for p in paths]

    # ---------------------------------------------------------------- keeping and putting back
    def keep_original(self, path: str, pack: str) -> str:
        """Copy a program into the library's kept originals, before it is first normalized.

        Never overwrites: the first copy is the one Akai shipped, and a second normalization of an already
        normalized file must not be allowed to replace it with the app's own output.
        """
        dest_dir = originals_dir(self.root, pack)
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, os.path.basename(path))
        if not os.path.exists(dest):
            shutil.copy2(path, dest)
        return dest

    def original_for(self, pack: str, name: str) -> str:
        """The kept original's path, or "" when there isn't one."""
        entry = self.get(pack, name) or {}
        kept = entry.get("original") or os.path.join(originals_dir(self.root, pack), name)
        return kept if os.path.exists(kept) else ""

    def revert(self, path: str, pack: str = "", name: str = "") -> str:
        """Put Akai's original back over `path` and drop the entry. Returns the path written.

        Raises FileNotFoundError when no original was kept, rather than leaving a half-reverted kit: there is
        nothing this app could reconstruct, because the original map is not derivable from the normalized one.
        """
        pack = pack or os.path.basename(os.path.dirname(path))
        name = name or os.path.basename(path)
        kept = self.original_for(pack, name)
        if not kept:
            raise FileNotFoundError(f"no kept original for {key_of(pack, name)}")
        shutil.copy2(kept, path)
        self.forget(pack, name)
        return path


def adopt(root: str, originals_root: str, found: dict[str, str], where: str = "") -> tuple[int, int]:
    """Take normalizations done before this feature existed into the record (the 1.33 migration).

    `originals_root` is the folder tonight's by-hand run kept its originals in, `found` maps a program's key
    to its path on the device. Each entry is written with `by: "hand"` and the file's current hash, so the
    drift check starts working from now rather than reporting every one of them as never normalized.

    It does not re-normalize anything. The by-hand run used an earlier classifier that placed fewer voices,
    so the maps it wrote are poorer than this version's — but they are not wrong, and silently rewriting 441
    files that Nigel has already heard working is not this function's business. The window marks them
    `by: hand` so Normalize again can offer it where he wants it.
    """
    rec = Record(root)
    taken = skipped = 0
    for key, path in sorted(found.items()):
        if key in rec.entries:                              # idempotent: adopting twice changes nothing
            skipped += 1
            continue
        pack, _, name = key.rpartition("/")
        kept = os.path.join(originals_root, pack, name)
        if not os.path.exists(kept) or not os.path.exists(path):
            skipped += 1
            continue
        # Read the map out of the file, never re-plan it: this version's classifier places more voices than
        # the by-hand run did, so a re-plan would record voices the file never had on their notes and every
        # adopted kit would read as `lost` the moment it was checked.
        try:
            by_voice, silent = mpcnorm.map_from_file(path)
        except (mpcnorm.Unreadable, OSError):
            skipped += 1
            continue
        rec.entries[key] = {
            "pack": pack, "name": name, "where": where,
            "normalized": time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(path))),
            "by": "hand", "standard": mpcnorm.STANDARD,
            "written_sha1": mpcnorm.sha1(path),
            "map": by_voice,
            "silent": silent,
            "original": rec.keep_original(kept, pack),
        }
        taken += 1
    if taken:
        rec.save()
    return taken, skipped
