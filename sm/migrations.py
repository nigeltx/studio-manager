"""Every one-time move, in one place, run once (1.19.1).

Each release that changed a folder on Drive left behind a move to bring an older Studio up to date, and each
was wired in wherever it happened to be convenient. By 1.19 there were five, and every launch walked Drive
five times over to find there was nothing to do. Worse, three of them lived in the Patterns window's own
start-up, so on a PC that already had a Studio they did not run until the Patterns section was opened for the
first time — while Songs reads Patterns\\AI\\Claude the moment it starts.

So: all of them here, in the order they must happen, run from MainWindow.rescan before anything reads a
library, and skipped entirely once `settings["migrations_done"]` says this Studio is up to date.

Each step is still idempotent on its own, which is what makes the whole thing safe: if the level is ever lost
or a Studio is opened on an older app and then on this one, running them again does nothing. A step that
fails does NOT mark the work done, so it is tried again next time rather than quietly skipped for ever — a
Drive that was offline or syncing must not cost Nigel a migration.

Not here: samples `reorganize`, which asks before it moves anything and so belongs to the Samples section;
and `make_folders`, which makes a missing library and is not a one-time move at all.
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger("sm.migrations")

KEY = "migrations_done"


def _marker(root: str) -> list[str]:
    from sm import marker
    out = []
    for lib in ("Patterns", "Patches", "Samples", "Kits", "Songs"):
        out += [f"{lib}: {line}" for line in marker.adopt(os.path.join(root, lib))]
    return out


def _kits(root: str) -> list[str]:
    """1.14 moved the Syntakt kits out of the patch library and into Studio\\Kits. 1.26 removed the Syntakt
    side altogether, so moving any left behind would put back exactly what was taken out. The step stays in
    the list and does nothing, because dropping it would renumber the migrations that follow it."""
    return []


def _patterns_to_ai(root: str) -> list[str]:
    from sm.patterns import library as L
    return list(L.move_to_ai(os.path.join(root, "Patterns")) or [])


def _patterns_genres(root: str) -> list[str]:
    from sm.patterns import library as L
    return list(L.split_genre_folders(os.path.join(root, "Patterns")) or [])


def _patterns_sets(root: str) -> list[str]:
    from sm.patterns import library as L
    return list(L.retire_sets(os.path.join(root, "Patterns")) or [])




def _mpc_packs(root: str) -> list[str]:
    """1.43: a pack's kept MPC originals follow its placement, and the record follows them.

    `mpcsources.DEFAULTS` was rewritten from Akai's own published lists of what ships with an MPC, which
    moved fourteen of Nigel's twenty-one packs to `factory` - six that he had placed `free`, F9 Apollo that he
    had placed `paid`, and seven he had never been asked about. So seven folders under
    `Kits\\MPC\\Sources` are in the wrong tier, and this puts them right.

    **The move and the record have to travel together, or Revert dies.** Each entry's `original` is the path
    of Akai's untouched file, stored relative to the Kits root since 1.38, and `original_for`'s only fallback
    builds a path from the kit's CURRENT name while the kept original still carries Akai's - which misses for
    every one of the 453 renamed kits. So a moved folder with a stale record is 236 kits whose original cannot
    be found, which is the whole of Revert for them. That is why this is a migration and not a batch job: one
    pass, on one machine, in an order that cannot leave the two disagreeing for long.

    **It is driven by the record, not by what is on disk.** Where each pack's originals sit NOW comes from the
    stored paths themselves rather than from a guess at the old tier, so a pack someone has already moved by
    hand is simply seen where it is.

    **And it heals an interrupted run.** A whole-folder rename then a save is two steps, so a crash between
    them leaves files moved and paths stale. Every run therefore repoints any entry whose original is missing
    from where the record says and present where the table says - which is also what makes it idempotent, so
    re-running it on a Studio that is already right does nothing at all.
    """
    from sm.kits.library import mpcrecord, mpcsources
    kits = os.path.join(root, "Kits")
    if not os.path.isdir(kits):
        return []
    rec = mpcrecord.Record(kits)
    if not rec.entries:
        return []
    table = mpcsources.read(kits)

    titles = {}                                       # identifier -> title, for the originals folder's name
    for ent in rec.entries.values():
        pid = ent.get("pack_id") or ""
        if pid and ent.get("pack"):
            titles.setdefault(pid, ent["pack"])

    groups = {}                                       # the folder each pack's originals sit in now
    for key, ent in rec.entries.items():
        stored = (ent.get("original") or "").replace("\\", "/")
        if stored:
            groups.setdefault(stored.rpartition("/")[0], []).append(key)

    out = []
    for old_rel, keys in sorted(groups.items()):
        pid = rec.entries[keys[0]].get("pack_id") or ""
        want_dir = mpcsources.originals_dir(kits, pid, titles.get(pid, ""), table, titles)
        if not want_dir:
            continue                                  # not placed: `keep_original`'s own fallback still stands
        want_rel = mpcsources.rel_to_root(kits, want_dir).replace("\\", "/")
        if want_rel.lower() == old_rel.lower():
            continue
        old_dir = mpcsources.abs_from_root(kits, old_rel.replace("/", os.sep))
        try:
            if os.path.isdir(old_dir) and not os.path.exists(want_dir):
                os.makedirs(os.path.dirname(want_dir), exist_ok=True)
                os.replace(old_dir, want_dir)         # one rename: nothing is left half-moved and no leftovers
            else:
                os.makedirs(want_dir, exist_ok=True)  # a part-done run, or someone moved some of them by hand
                for key in keys:
                    name = os.path.basename((rec.entries[key].get("original") or "").replace("\\", "/"))
                    src = os.path.join(old_dir, name)
                    dst = os.path.join(want_dir, name)
                    if name and os.path.isfile(src) and not os.path.exists(dst):
                        os.replace(src, dst)
                if os.path.isdir(old_dir) and not os.listdir(old_dir):
                    os.rmdir(old_dir)                 # the folder this step just emptied, never a kept file
        except OSError as err:
            out.append(f"Kits: MPC originals {old_rel} -> {want_rel} failed ({err})")
            continue

        fixed = 0
        for key in keys:
            ent = rec.entries[key]
            name = os.path.basename((ent.get("original") or "").replace("\\", "/"))
            if name and os.path.isfile(os.path.join(want_dir, name)):
                ent["original"] = mpcsources.rel_to_root(kits, os.path.join(want_dir, name))
                fixed += 1
        if fixed:
            rec.save()                                # per pack, so at most one pack is ever out of step
            was, now = old_rel.split("/"), want_rel.split("/")
            out.append(f"Kits: {titles.get(pid) or pid} originals {was[2] if len(was) > 2 else old_rel} -> "
                       f"{now[2] if len(now) > 2 else want_rel} ({fixed} kits)")
    return out

# (what it is called in the log, the function). Order matters: the marker folders are renamed first, because
# everything after it writes into one, and the kits move must happen before any kit is read.
STEPS = (
    ("the library folders' one name", _marker),
    ("the kits into the Kits library", _kits),
    ("the Claude folder into AI", _patterns_to_ai),
    ("the genre folders into genre and sub-genre", _patterns_genres),
    ("the pattern sets retired", _patterns_sets),
    ("the MPC originals into the right tier", _mpc_packs),
)

LEVEL = len(STEPS)


def done(settings) -> bool:
    try:
        return int(settings.get(KEY) or 0) >= LEVEL
    except (TypeError, ValueError):
        return False


def run(settings, root: str) -> list[str]:
    """Bring one Studio up to date. -> what changed, for the log. Silent and free once there is nothing to do."""
    if not root or not os.path.isdir(root) or done(settings):
        return []
    said: list[str] = []
    ok = True
    for what, fn in STEPS:
        try:
            for line in fn(root) or []:
                said.append(f"{what}: {line}")
        except OSError as e:
            ok = False
            log.warning("Couldn't finish %s: %s", what, e)
    if ok:
        settings[KEY] = LEVEL          # only when every step got through; otherwise try again next time
    for line in said:
        log.info("%s", line)
    return said
