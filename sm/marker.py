"""The library's own folder, in every library, under one name (1.19).

Each library kept its own files in a folder named after the app that used to own it — Patterns\\_Pattern
Manager, Patches\\_Patch Manager, Samples\\_Sample Manager, Kits\\_Kit Manager — while Songs already used
_Studio Manager. The old apps were retired at 1.0, so those names are just history on Nigel's Drive
(2 Dec 2026: "Weed out all references to Pattern Manager and replace with Studio Manager", and he asked for
all four folders renamed).

So there is one name now, NAME, and `adopt()` moves an old folder to it once, at start-up, before anything
reads the library. OLD is kept for two reasons: `adopt` needs to know what to look for, and every scanner
must go on ignoring those names. A leftover old folder — a second PC that has not updated yet, a half-done
move, a copy Drive has not finished syncing — must never be read as a source. In Patches especially, reading
it would pull index.json and ids.json in as though they were patches.

adopt() never overwrites and never deletes. If both folders exist it moves across only the files the new one
does not already have, leaves the rest where they are, and says so; the app is then correct either way, and
nothing of Nigel's is lost to a rename.
"""
from __future__ import annotations

import logging
import os
import shutil

log = logging.getLogger("sm.marker")

NAME = "_Studio Manager"

# What the folder used to be called, per library. Still skipped by every scanner, for ever.
OLD = ("_Pattern Manager", "_Patch Manager", "_Sample Manager", "_Kit Manager")

# Every name a library's own folder has ever had, lower-cased, for skip lists.
SKIP = {NAME.lower(), *(o.lower() for o in OLD)}


def _real(root: str, name: str) -> str | None:
    """The folder as it is actually spelled on disk, since Windows ignores case but os.rename does not."""
    try:
        for e in os.scandir(root):
            if e.is_dir() and e.name.lower() == name.lower():
                return e.path
    except OSError:
        return None
    return None


def adopt(root: str) -> list[str]:
    """Give one library's own folder the single name. Returns what happened, for the log."""
    if not root or not os.path.isdir(root):
        return []
    done: list[str] = []
    new = _real(root, NAME)
    for old_name in OLD:
        old = _real(root, old_name)
        if old is None or (new and os.path.samefile(old, new)):
            continue
        if new is None:
            try:
                os.rename(old, os.path.join(root, NAME))
            except OSError as e:
                log.warning("Couldn't rename %s: %s", old, e)
                done.append(f"{old_name} could not be renamed ({e})")
                continue
            new = _real(root, NAME)
            done.append(f"{old_name} is now {NAME}")
            continue
        # Both are there: move across only what the new folder hasn't got, and keep the rest.
        moved, kept = 0, 0
        for e in sorted(os.scandir(old), key=lambda x: x.name):
            target = os.path.join(new, e.name)
            if os.path.exists(target):
                kept += 1
                continue
            try:
                shutil.move(e.path, target)
                moved += 1
            except OSError as ex:
                log.warning("Couldn't move %s: %s", e.path, ex)
                kept += 1
        done.append(f"{moved} file(s) moved out of {old_name} into {NAME}"
                    + (f"; {kept} left there because {NAME} already had them" if kept else ""))
        if not kept:
            try:
                os.rmdir(old)          # only ever when it is empty
            except OSError:
                pass
    for line in done:
        log.info("%s: %s", root, line)
    return done
