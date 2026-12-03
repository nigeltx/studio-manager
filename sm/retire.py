"""Version 1.0 (spec 13.1, 13.4): the three old apps retired, and the index files they wrote for Studio Manager.

- installed(): the old apps still installed on this PC (Inno Setup per-user installs in %LOCALAPPDATA%\\Programs).
- uninstall(): run each one's own uninstaller, quietly. Their data in %LOCALAPPDATA% is left alone.
- archive_index_files(): Patches\\_Patch Manager\\index.json and Samples\\_Sample Manager\\index.json moved into their
  folder's Archive — nothing reads them any more.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time

from sm import marker

OLD_APPS = (("Patch Manager", "PatchManager.exe"), ("Pattern Manager", "PatternManager.exe"),
            ("Sample Manager", "SampleManager.exe"))


def _programs():
    return os.path.join(os.environ.get("LOCALAPPDATA") or "", "Programs")


def installed() -> list[tuple[str, str]]:
    """[(name, its uninstaller)] for each old app still installed."""
    out = []
    for name, exe in OLD_APPS:
        folder = os.path.join(_programs(), name)
        unins = os.path.join(folder, "unins000.exe")
        if os.path.isfile(os.path.join(folder, exe)) and os.path.isfile(unins):
            out.append((name, unins))
    return out


def uninstall(apps, run=subprocess.run) -> list[tuple[str, str]]:
    """Run each uninstaller and wait. -> [(name, '' or what went wrong)]."""
    done = []
    for name, unins in apps:
        try:
            r = run([unins, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], timeout=300)
            done.append((name, "" if getattr(r, "returncode", 0) == 0 else f"its uninstaller returned {r.returncode}"))
        except Exception as e:  # noqa: BLE001
            done.append((name, str(e)))
    return done


# Which libraries wrote an index.json. 1.19: the folder it sits in may be called _Studio Manager now or
# still have its old name, depending on whether marker.adopt() has run on this PC yet, so both are tried.
INDEX_LIBS = ("Patches", "Samples")


def archive_index_files(studio_root: str) -> list[str]:
    """Move the old index files into Archive beside them. -> the files moved."""
    moved = []
    for lib in INDEX_LIBS:
        for app in (marker.NAME, *marker.OLD):
            p = os.path.join(studio_root, lib, app, "index.json")
            if not os.path.isfile(p):
                continue
            arch = os.path.join(studio_root, lib, app, "Archive")
            os.makedirs(arch, exist_ok=True)
            dest = os.path.join(arch, f"index {time.strftime('%Y-%m-%d')}.json")
            shutil.move(p, dest)
            moved.append(p)
    return moved


def run_once(settings, ask, journal) -> list[str]:
    """The one-time 1.0 tidy. ask(names, n) -> True to uninstall; journal(what, sid, detail) records it.
    -> what couldn't be uninstalled. Marks settings["one_oh_done"] so it never runs again."""
    if settings.get("one_oh_done"):
        return []
    bad = []
    left = installed()
    if left and ask(", ".join(n for n, _ in left), len(left)):
        for name, why in uninstall(left):
            if why:
                bad.append(f"{name}: {why}")
            else:
                journal("old app uninstalled", "", name)
    root = settings.get("studio_root")
    if root and os.path.isdir(root):
        try:
            for p in archive_index_files(root):
                journal("index file archived", "", p)
        except OSError:
            pass
    settings["one_oh_done"] = True
    settings.save()
    return bad
