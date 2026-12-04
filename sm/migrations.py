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


# (what it is called in the log, the function). Order matters: the marker folders are renamed first, because
# everything after it writes into one, and the kits move must happen before any kit is read.
STEPS = (
    ("the library folders' one name", _marker),
    ("the kits into the Kits library", _kits),
    ("the Claude folder into AI", _patterns_to_ai),
    ("the genre folders into genre and sub-genre", _patterns_genres),
    ("the pattern sets retired", _patterns_sets),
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
