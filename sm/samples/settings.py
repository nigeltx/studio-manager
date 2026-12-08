"""Settings and app-data folders. Everything lives under %LOCALAPPDATA%\\SampleManager.

Before 0.9 the app was called Deluge Sample Manager and kept its data in %LOCALAPPDATA%\\DelugeSampleManager;
the first start moves that folder across (move_old_app_dir)."""
from __future__ import annotations

import json
import os
import sys

from sm.jsonsettings import JsonSettings


def app_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, "StudioManager", "Samples")     # Studio Manager 0.6: copied once from SampleManager
    if not os.path.isdir(d):
        move_old_app_dir(base, d)
    os.makedirs(d, exist_ok=True)
    return d


def move_old_app_dir(base: str, new: str) -> bool:
    """Move %LOCALAPPDATA%\\DelugeSampleManager to the new name, once. Returns True if it moved."""
    old = os.path.join(base, "DelugeSampleManager")
    if not os.path.isdir(old) or os.path.exists(new):
        return False
    try:
        os.rename(old, new)
        return True
    except OSError:
        return False


def default_library_root() -> str:
    if sys.platform == "win32":
        return r"G:\My Drive\Studio\Samples"
    return os.path.join(os.path.expanduser("~"), "Samples")


DEFAULTS = {
    "library_root": None,       # filled with default_library_root() on first load
    "last_card": "",
    "mpc_card": "",             # 1.31: the MPC's SD card, remembered once it has been set up
    "audition_level": 80,
    "autoplay": True,
}


class Settings(JsonSettings):
    """settings.json for this part of the app; everything but these four lines is shared
    (sm/jsonsettings.py, 1.19.1)."""

    DEFAULTS = DEFAULTS
    ROOT_KEY = "library_root"
    folder = staticmethod(app_dir)
    default_root = staticmethod(default_library_root)
