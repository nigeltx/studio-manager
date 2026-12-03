"""One line per patch with its ID, for the Songs section.

`build(db)` is read straight out of the database by Studio.read_libraries and the song cards. 1.0 stopped
writing it to disk — the sections share one app now, so a file to pass it between them earns nothing — and
1.19.1 removed the write() that no longer had a caller, along with the app version it stamped into the file.
`path()` stays only so a test can go on proving no index file is written.

Each line: id, name, synth, type, hash, factory, file (in Patches, if one was written), slots (where the sound
was last seen on the synth: bank, slot, place, name).
"""
from __future__ import annotations

import json
import logging
import os
import time

log = logging.getLogger("sm.patches.index")
FILE = "index.json"


def path(root) -> str:
    from .layout import app_dir
    return app_dir(root, FILE)


def build(db) -> list[dict]:
    from . import ids, ptypes
    from .db import FACTORY_SQL
    rows = db.q(f"SELECT p.hash, p.synth, p.name, {FACTORY_SQL} AS factory, pid.code, pid.num, "
                "COALESCE(tu.types, tg.types) AS types FROM patch p JOIN pid ON pid.hash=p.hash "
                "LEFT JOIN type_guess tg ON tg.hash=p.hash LEFT JOIN type_user tu ON tu.hash=p.hash "
                "WHERE p.kind='sound' ORDER BY pid.code, pid.num")
    files = {}
    for r in db.q("SELECT hash, path FROM patch_file ORDER BY path"):
        files.setdefault(r["hash"], r["path"])
    slots: dict = {}
    for r in db.q("SELECT synth, bank, slot, hash, place, name FROM slot_state WHERE hash IS NOT NULL "
                  "ORDER BY synth, bank, slot"):
        slots.setdefault(r["hash"], []).append({"bank": r["bank"], "slot": r["slot"], "place": r["place"] or "",
                                                "name": r["name"] or ""})
    copies = {r["hash"] for r in db.q(                # Studio Manager 1.1: song copies (spec 15.3)
        "SELECT DISTINCT p.hash FROM patch p JOIN live_origin po ON po.patch_id=p.id JOIN source_file sf "
        "ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id WHERE s.type='songs'")}
    out = []
    for r in rows:
        t = ptypes.unpack(r["types"])
        out.append({"id": ids.fmt(r["code"], r["num"]), "name": r["name"], "synth": r["synth"],
                    "type": t[0] if t else ptypes.UNKNOWN, "hash": r["hash"], "factory": bool(r["factory"]),
                    "file": files.get(r["hash"], ""), "slots": slots.get(r["hash"], []),
                    "song_copy": r["hash"] in copies})
    return out
