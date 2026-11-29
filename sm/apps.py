"""The other three apps, until each folds into Studio Manager (spec 2.2, Table 2.2): the section rail's PATTERNS,
PATCHES and SAMPLES buttons start the installed app."""
from __future__ import annotations

import os
import subprocess
import sys

APPS = {"patterns": ("Pattern Manager", "PatternManager.exe", "0.3"),
        "patches": ("Patch Manager", "PatchManager.exe", "0.2"),
        "samples": ("Sample Manager", "SampleManager.exe", "0.4")}


def exe(key: str) -> str:
    name, exe_name, _v = APPS[key]
    base = os.environ.get("LOCALAPPDATA") or ""
    return os.path.join(base, "Programs", name, exe_name)


def start(key: str) -> tuple[bool, str]:
    name, _exe, version = APPS[key]
    path = exe(key)
    if not os.path.isfile(path):
        return False, f"{name} isn't installed on this PC (looked for {path})."
    try:
        if sys.platform == "win32":
            subprocess.Popen([path], close_fds=True, creationflags=0x00000008)   # DETACHED_PROCESS
        else:
            subprocess.Popen([path])
    except OSError as e:
        return False, f"Couldn't start {name}: {e}"
    return True, f"{name} opened. It becomes the {key.title()} section of Studio Manager in {version}."
