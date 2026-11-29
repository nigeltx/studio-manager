"""The Patches section's ties to Studio Manager (spec 0.4, section 10).

- first_start(): copy the Patch Manager's database into Studio Manager on the first start (spec 10.2).
- SongLinks: what the Patches window asks about songs — which songs use a patch, the Songs smart lists, opening a
  card (spec 10.4).
"""
from __future__ import annotations

import os
import re
import sqlite3

from sm.patches.library import db as pdb

SONG_SOUND = re.compile(r"^[A-Z]{2}\d{2}[A-Z]?$", re.I)     # PT01, PT01A: a sound saved under a song's ID


def old_db_path() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "PatchManager", "library.db")


def patch_manager_running() -> bool:
    try:
        import psutil
    except ImportError:
        return False
    for p in psutil.process_iter(["name"]):
        if (p.info.get("name") or "").lower() == "patchmanager.exe":
            return True
    return False


def needs_copy(new=None, old=None) -> bool:
    new, old = new or pdb.default_path(), old or old_db_path()
    return not os.path.exists(new) and os.path.exists(old)


def copy_db(new=None, old=None) -> int:
    """Copy the Patch Manager's database (SQLite's own backup, so a half-written file can't be copied).
    The Patch Manager's copy is left as it is. -> the number of patches in the copy."""
    new, old = new or pdb.default_path(), old or old_db_path()
    tmp = new + ".copying"
    if os.path.exists(tmp):
        os.remove(tmp)
    src = sqlite3.connect(f"file:{old}?mode=ro", uri=True)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
        n = dst.execute("SELECT COUNT(*) FROM patch").fetchone()[0]
    finally:
        dst.close(); src.close()
    os.replace(tmp, new)
    return n


class SongLinks:
    """Answers the Patches window's questions about songs, from the Songs section's cards."""

    def __init__(self, studio_fn, open_song=None):
        self.studio_fn = studio_fn            # -> the current Studio (rescans replace it)
        self.open_song_fn = open_song

    def _songs(self):
        st = self.studio_fn()
        return st.songs if st else []

    def using(self, pid: str, h: str = "") -> list:
        """[(song ID, 'PT01 Obsidian Current')] for the songs whose cards use the patch (by ID or sound hash)."""
        out = []
        for s in self._songs():
            if any((pid and x.get("origin") == pid) or (h and x.get("hash") == h) for x in s.sounds()):
                out.append((s.sid, s.label))
        return out

    def used(self) -> tuple[set, set]:
        ids, hashes = set(), set()
        for s in self._songs():
            for x in s.sounds():
                if x.get("origin"):
                    ids.add(x["origin"])
                if x.get("hash"):
                    hashes.add(x["hash"])
        return ids, hashes

    def filter(self, key: str, rows):
        """The Songs smart lists: 'sounds' (named with a song ID), 'in' (a card uses it), 'none' (no card does)."""
        if key == "sounds":
            return [r for r in rows if SONG_SOUND.match((r["name"] or "").strip())]
        ids, hashes = self.used()

        def inside(r):
            return (r["pid"] and r["pid"] in ids) or r["hash"] in hashes
        if key == "in":
            return [r for r in rows if inside(r)]
        if key == "none":
            return [r for r in rows if r["kind"] == "sound" and not inside(r)]
        return rows

    def open_song(self, sid: str):
        if self.open_song_fn:
            self.open_song_fn(sid)
