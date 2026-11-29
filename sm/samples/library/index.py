"""The library index for Studio Manager (1.1): _Sample Manager\\index.json, one line per listed sample with its ID.

Studio Manager's Songs section (spec 0.1, section 2.5) reads this file to put sample IDs on a song card: the samples a
Deluge song uses are matched by the ID at the start of the card file's name (the card is sorted into ID names), or by
their library path. Written at the end of every scan. It is only a copy: nothing in this app reads it.

Each line: id ("HO0046"), label ("HO0046 Fun Hat"), name, type (the type list it is in), audio (identity hash),
file (the library copy that counts, relative to the library root).
"""
from __future__ import annotations

import json
import logging
import os
import time

log = logging.getLogger("sm.samples.index")
FILE = "index.json"


def path(root: str) -> str:
    from sm.samples.library import layout
    return os.path.join(layout.app_dir(root), FILE)


def build(db) -> list[dict]:
    from sm.samples.library import ids
    out = []
    for r in db.q("SELECT i.code, i.num, i.name, l.rel, l.folder, l.audio FROM sid i JOIN listed l ON l.audio = i.audio "
                  "ORDER BY i.code, i.num"):
        out.append({"id": ids.short(r["code"], r["num"]), "label": ids.label(r["code"], r["num"], r["name"]),
                    "name": r["name"], "type": r["folder"], "audio": r["audio"], "file": r["rel"]})
    return out


def write(db, root: str) -> bool:
    """Never raises: the index is a convenience for Studio Manager."""
    try:
        if not root or not os.path.isdir(root):
            return False
        from sm.samples import __version__
        data = {"format": "sample-manager-index", "schema": 1, "app": __version__,
                "written": time.strftime("%Y-%m-%dT%H:%M:%S"), "samples": build(db)}
        p = path(root)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=0, ensure_ascii=False)
        os.replace(tmp, p)
        return True
    except Exception:  # noqa: BLE001
        log.exception("Could not write the library index")
        return False
