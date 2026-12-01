"""Is a section's library still what it was when that section last read it? (1.13.1, Nigel 1 Dec 2026:
"The areas also need to do a data refresh because changes from one are not being seen in the other".)

Each section — Patches, Patterns, Samples — keeps its own database of a folder under the Studio folder. A
section only reads its folder when you press Rescan, so anything written while you were somewhere else was
invisible until you did. Two things write behind a section's back:

1. Studio Manager itself. A song copy made in Songs writes into all three libraries; Get from synth in Patches
   writes a patch. Those are marked dirty the moment they happen (`mark`), so the section rescans the next time
   you open it, with nothing to work out.
2. Anything outside the app — Google Drive syncing the folder from the other PC, or you dropping a pack in by
   hand. Nothing can tell us about those, so we look: `signature()` counts the files under the folder and takes
   their newest date and total size. That is cheap (a stat per file, no reading), it runs on a background
   thread, and the section is rescanned only when the answer differs from the last look.

The signature deliberately skips Backups, Archive and the _Xxx Manager folders: a section never reads those, so
a change there is not a reason to make it read everything again.
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger("sm.freshness")

SKIP = {"backups", "archive", "pm_trash", "dsm_trash", "read"}     # folders no section scans
SKIP_PREFIX = ("_", ".", "~")                                       # _Patch Manager, _Sample Manager, …


def signature(root: str) -> tuple:
    """(files, bytes, newest) for everything under root a section would read. Empty when root isn't there.

    Cheap on purpose: no file is opened, only its directory entry is read."""
    if not root or not os.path.isdir(root):
        return (0, 0, 0)
    files = total = newest = 0
    stack = [root]
    while stack:
        here = stack.pop()
        try:
            entries = list(os.scandir(here))
        except OSError:                       # a folder that went away, or one we may not read
            continue
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):
                    name = e.name.lower()
                    if name in SKIP or name.startswith(SKIP_PREFIX):
                        continue
                    stack.append(e.path)
                    continue
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            files += 1
            total += st.st_size
            newest = max(newest, int(st.st_mtime))
    return (files, total, newest)


class Watch:
    """What one section's folder looked like when that section last read it.

    `mark()` says "something we did changed this folder". `settle(sig)` records what a finished scan read.
    `stale(sig)` answers whether the section should read again — True once marked, or when the folder no longer
    matches. A watch that has never settled says False: the section reads its folder when it first opens, so
    asking it to read again straight away would only be a second scan of the same thing."""

    def __init__(self, root: str = ""):
        self.root = root or ""
        self.last: tuple | None = None
        self.dirty = False

    def mark(self, why: str = ""):
        self.dirty = True
        if why:
            log.info("%s marked for a reread: %s", self.root or "(no folder)", why)

    def settle(self, sig: tuple | None = None):
        self.last = signature(self.root) if sig is None else sig
        self.dirty = False

    def stale(self, sig: tuple | None = None) -> bool:
        if self.dirty:
            return True
        if self.last is None:
            return False
        return (signature(self.root) if sig is None else sig) != self.last
