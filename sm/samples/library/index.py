"""One line per listed sample with its ID, for the Songs section. 1.0 stopped writing it to disk and
1.19.1 removed the write() that had no caller left; build(db) is what the app uses.

Was: the library index for Studio Manager (1.1).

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
