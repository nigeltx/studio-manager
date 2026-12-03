"""Settings and the section's own data folder: %LOCALAPPDATA%\\StudioManager\\Patterns (settings.json, library.db, logs,
cache). Studio Manager 0.5: copied once from %LOCALAPPDATA%\\PatternManager (sm/patternlinks.py); the library folder and
the Deluge setting are set from Studio Manager's own Settings each time the section opens."""
from __future__ import annotations

import json
import os
import sys

from sm.jsonsettings import JsonSettings


def app_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, "StudioManager", "Patterns")
    os.makedirs(d, exist_ok=True)
    return d


def default_library_root() -> str:
    if sys.platform == "win32":
        return r"G:\My Drive\Studio\Patterns"
    return os.path.join(os.path.expanduser("~"), "Patterns")


DEFAULTS = {
    "library_root": None,       # filled with default_library_root() on first load
    "deluge": "usb",            # "usb", or the card's drive / folder (e.g. "E:\\")
    "first_run_done": False,
}


class Settings(JsonSettings):
    """settings.json for this part of the app; everything but these four lines is shared
    (sm/jsonsettings.py, 1.19.1)."""

    DEFAULTS = DEFAULTS
    ROOT_KEY = "library_root"
    folder = staticmethod(app_dir)
    default_root = staticmethod(default_library_root)
