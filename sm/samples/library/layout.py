"""The library's folders (spec v2.2 section 2).

    Studio\\Samples                      the library root (Settings)
        AI\\Claude                        1.10: what an AI made, one folder per AI — a source like the rest (spec 19)
        Factory\\Deluge, MPC             each device's factory samples — complete (2.1)
        Paid, Free, User                 packs as they came, folders or zips; never changed by the app
        Backups\\Deluge                   dated dumps of a device — never read as samples
        _Sample Manager                  the app's own files: mapping, factory record, fingerprints, choices

The sorting by type is a view in the app (db.py), not a folder. Version 0.9.0 had Sources\\… and a Samples folder
of copies, and 0.8 had _DSM; reorganize.py moves either layout to this one.
"""
from __future__ import annotations
from sm import marker

import os

from sm.samples.library import types as stypes

APP_FOLDER = marker.NAME                # 1.19: was "_Sample Manager"; see sm/marker.py
OLD_APP_FOLDER = "_DSM"
OLD_SOURCES, OLD_SAMPLES = "Sources", "Samples"     # 0.9.0's folders, taken away by Reorganize
BACKUPS = "Backups"
AI = "AI"                             # 1.10: Samples\\AI\\<AI>\\… (spec 19.1)
SOURCE_TYPES = ["AI", "Factory", "Paid", "Free", "User"]
# 1.46: DEVICES = ["Deluge", "Syntakt"] was here and had no reader anywhere in the app. What a device
# folder under Factory is called comes from the import that writes it (Factory\\Deluge, Factory\\MPC), and
# whether it is scanned comes from SOURCE_TYPES, so there was no list to keep.
LOOPS = "Loops"
ARCHIVE = "Archive"                   # Clean up Studio.cmd moves things here; never read
SKIP_DIRS = {OLD_APP_FOLDER.lower(), ARCHIVE.lower(), BACKUPS.lower(), *marker.SKIP}

# The type lists in the left pane, in order. "Hat" holds hats whose name and length don't say open or closed,
# and "Cymbal" and "Tom" do the same for their families.
#
# 1.27.1: these were written out by hand and were not updated when 1.27 added Rumble, Rim, Shaker, Crash and
# Ride, so the five new types had no list in the left pane and Sort the card by type could not place them —
# the types existed and the samples had nowhere to go. They are derived from the type registry now, in the
# order it gives, so the two cannot drift apart again (tests/samples/test_types.py checks it). 1.28: the list
# is Nigel's to edit, so they are filled in again whenever it changes — in place, because other modules hold
# a reference to these very lists.
DRUM_FOLDERS: list[str] = []
TYPE_FOLDERS: list[str] = []


def _refresh_folders():
    DRUM_FOLDERS[:] = stypes.DRUMS
    TYPE_FOLDERS[:] = stypes.ALL_TYPES + [stypes.UNKNOWN]


from sm.samples.library import typereg as _typereg      # noqa: E402  (after stypes, which registers first)

_typereg.LISTENERS.append(_refresh_folders)
_refresh_folders()


def type_folder(types: list[str]) -> str:
    """The Samples folder for a sample with these types (the first one counts)."""
    for t in types or []:
        if t in TYPE_FOLDERS:
            return t
    return stypes.UNKNOWN


def app_dir(root: str) -> str:
    return os.path.join(root, APP_FOLDER)


def source_dirs(root: str) -> list[tuple[str, str]]:
    """[(type, real path)] for AI, Factory, Paid, Free and User as they are on disk (case ignored)."""
    out = []
    for t in SOURCE_TYPES:
        n = find_child(root, t)
        if n:
            out.append((t, os.path.join(root, n)))
    return out


def backups_dir(root: str, device: str) -> str:
    return os.path.join(root, BACKUPS, device)


def factory_dir(root: str, device: str) -> str:
    return os.path.join(root, "Factory", device)


def make_library(root: str) -> list[str]:
    """Make the folders of a new, empty library (first-run guide, 1.0). Folders already there are left as they are;
    nothing is ever moved or deleted. Returns the folders made."""
    made = []
    # 1.46: Factory\\Syntakt and Backups\\Syntakt were made here. They are not made for a new library any
    # more — an empty folder is a promise — but one that already holds samples is untouched and still
    # scanned, because Factory is a source type and the walk does not go by a list of device names.
    for rel in (os.path.join("Factory", "Deluge"), "Paid", "Free", "User",
                os.path.join(BACKUPS, "Deluge"), APP_FOLDER):
        top = rel.split(os.sep)[0]
        real = find_child(root, top) if os.path.isdir(root) else None
        path = os.path.join(root, real or top, *rel.split(os.sep)[1:])
        if not os.path.isdir(path):
            os.makedirs(path, exist_ok=True)
            made.append(path)
    return made


def find_child(parent: str, name: str) -> str | None:
    """The real name of a child folder, matched without regard to case, or None."""
    try:
        for e in os.scandir(parent):
            if e.name.lower() == name.lower():
                return e.name
    except OSError:
        pass
    return None


def cleanup_list_path(root: str) -> str:
    """Studio\\Software\\Studio Cleanup\\Cleanup list.txt (root is Studio\\Samples)."""
    studio = os.path.dirname(os.path.normpath(root))
    return os.path.join(studio, "Software", "Studio Cleanup", "Cleanup list.txt")


def add_to_cleanup(root: str, paths: list[str]) -> bool:
    """Add folders to the Studio Cleanup list (paths relative to Studio), the same way the Patch Manager does.
    False if the cleanup tool is not there."""
    p = cleanup_list_path(root)
    if not os.path.isfile(p):
        return False
    studio = os.path.dirname(os.path.normpath(root))
    with open(p, "r", encoding="utf-8-sig") as f:
        have = {line.strip().lower() for line in f}
    rels = [os.path.relpath(x, studio).replace("/", "\\") for x in paths]
    new = [r for r in rels if r.lower() not in have]
    if new:
        with open(p, "rb") as f:
            raw = f.read()
        with open(p, "ab") as f:
            if raw and not raw.endswith(b"\n"):
                f.write(b"\r\n")
            for r in new:
                f.write(r.encode("utf-8") + b"\r\n")
    return True


def ai_dir(root: str, which: str = "Claude") -> str:
    """1.10: where an AI's own samples live — Samples\\AI\\Claude. A source like any other: added to, never
    edited in place, and listed by type with everything else (spec 19.1)."""
    return os.path.join(root, find_child(root, AI) or AI, which)
