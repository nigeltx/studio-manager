"""Settings and the app's own data folder: %LOCALAPPDATA%\\StudioManager (settings.json, logs)."""
from __future__ import annotations

import json
import os
import sys

from sm.jsonsettings import JsonSettings


def app_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = os.path.join(base, "StudioManager")
    os.makedirs(d, exist_ok=True)
    return d


def default_studio_root() -> str:
    if sys.platform == "win32":
        return r"G:\My Drive\Studio"
    return os.path.join(os.path.expanduser("~"), "Studio")


DEFAULTS = {
    "studio_root": None,        # the Studio folder on Google Drive; Songs, Patterns, Patches and Samples are under it
    "deluge": "usb",            # "usb", or the card's drive / folder (e.g. "E:\\")
    "first_run_done": False,
    "read_synths_on_connect": False,   # 0.4 (spec 10.3): the Patches section's quiet read when a synth connects
}


class Settings(JsonSettings):
    """settings.json for this part of the app; everything but these four lines is shared
    (sm/jsonsettings.py, 1.19.1)."""

    DEFAULTS = DEFAULTS
    ROOT_KEY = "studio_root"
    folder = staticmethod(app_dir)
    default_root = staticmethod(default_studio_root)
