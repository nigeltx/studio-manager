"""Settings and the app's own data folder: %LOCALAPPDATA%\\StudioManager (settings.json, logs)."""
from __future__ import annotations

import json
import os
import sys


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


class Settings(dict):
    path = None

    @classmethod
    def load(cls) -> "Settings":
        s = cls(DEFAULTS)
        s.path = os.path.join(app_dir(), "settings.json")
        try:
            with open(s.path, encoding="utf-8") as f:
                s.update(json.load(f))
        except (OSError, ValueError):
            pass
        if not s.get("studio_root"):
            s["studio_root"] = default_studio_root()
        return s

    def save(self) -> None:
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, indent=2)
        except OSError:
            pass
