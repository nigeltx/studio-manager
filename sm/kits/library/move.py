"""The one-time move into the Kits library (1.14).

Before 1.14 the Syntakt kits lived inside the patch library, at Studio\\Patches\\Syntakt\\Kits\\<slot> <name>.
Kits are their own section now, so each kit folder moves to

    Studio\\Kits\\Syntakt\\Sources\\AI\\Claude\\<slot> <name>

which is where Claude's kits belong (Nigel, 1 Dec 2026). The folder moves whole — kit.json, the guide PDF and
everything read from the Syntakt in Read\\ — so nothing is rebuilt and nothing is lost.

It runs once, at start-up, before anything scans: `done(studio_root)` is true as soon as the old folder is gone.
A kit whose name already exists in the new place is left where it is rather than overwritten, and said so in
the log — the app never writes over a kit it didn't put there.
"""
from __future__ import annotations

import logging
import os
import shutil

from . import layout as L

log = logging.getLogger("sm.kits")

OLD = os.path.join("Patches", "Syntakt", "Kits")


def old_dir(studio_root: str) -> str:
    return os.path.join(studio_root, OLD) if studio_root else ""


def needed(studio_root: str) -> bool:
    old = old_dir(studio_root)
    return bool(old) and os.path.isdir(old) and any(
        os.path.isfile(os.path.join(old, n, "kit.json")) for n in _names(old))


def _names(old: str) -> list:
    try:
        return sorted(os.listdir(old))
    except OSError:
        return []


def run(studio_root: str) -> list:
    """Move every kit folder across. -> the names moved. Safe to call when there is nothing to do."""
    old = old_dir(studio_root)
    if not needed(studio_root):
        return []
    root = L.kits_root(studio_root)
    dest_base = L.ai_dir(root, "syntakt")
    os.makedirs(dest_base, exist_ok=True)
    moved = []
    for n in _names(old):
        here = os.path.join(old, n)
        if not os.path.isfile(os.path.join(here, "kit.json")):
            continue
        dest = os.path.join(dest_base, n)
        if os.path.exists(dest):
            log.warning("Kit %s is already in the Kits library — the old copy stays in %s", n, old)
            continue
        try:
            shutil.move(here, dest)
            moved.append(n)
        except OSError as e:
            log.warning("Couldn't move the kit %s: %s", n, e)
    if moved:
        log.info("Moved %d kit folder(s) into the Kits library", len(moved))
    _tidy(old)
    return moved


def _tidy(old: str):
    """Take the old Kits folder away once nothing is left in it. Anything still there is left alone."""
    try:
        if os.path.isdir(old) and not os.listdir(old):
            os.rmdir(old)
    except OSError:
        pass
