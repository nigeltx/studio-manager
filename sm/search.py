"""Search and smart lists for songs (spec Table 6.2): free text plus filters, e.g. `genre:psygoa uses:BS014`."""
from __future__ import annotations

import json
import os
import re

from sm import genres

BUILT_IN = {"Needs Prepare": "needsprepare", "Set changed": "setchanged", "Program check": "programcheck",
            "Shelved": "status:shelved"}
HELP = ("Text matches ID, name, notes and tags. Filters: genre:psygoa  status:playable  uses:BS014  synth:take5  "
        "key:F#  bpm:140-148  rating:>=4  needsprepare  setchanged  programcheck")


def parse(q: str) -> tuple[list[str], dict]:
    words, filt = [], {}
    for tok in (q or "").split():
        if ":" in tok:
            k, v = tok.split(":", 1)
            filt[k.lower()] = v
        elif tok.lower() in ("needsprepare", "setchanged", "programcheck", "originchanged"):
            filt[tok.lower()] = True
        else:
            words.append(tok.lower())
    return words, filt


def matches(song, q: str, studio=None) -> bool:
    words, f = parse(q)
    text = " ".join([song.sid, song.name, song.d.get("notes", ""), " ".join(song.d.get("tags") or []),
                     (song.d.get("mix") or {}).get("notes", "")]).lower()
    if any(w not in text for w in words):
        return False
    if "genre" in f and f["genre"].lower() not in (song.genre or "").lower():
        return False
    if "status" in f and f["status"].lower().replace("_", "-") not in song.status:
        return False
    if "uses" in f and f["uses"].upper() not in {u.upper() for u in song.uses()}:
        return False
    if "synth" in f:
        want = f["synth"].lower().replace(" ", "")
        if not any(want in (s.get("synth") or "") for s in song.sounds()):
            return False
    if "key" in f:
        root = ((song.d.get("key") or {}).get("root") or "").upper()
        if root != f["key"].upper():
            return False
    if "bpm" in f:
        m = re.match(r"^(\d+)(?:-(\d+))?$", f["bpm"])
        bpm = song.d.get("bpm")
        if not m or bpm is None:
            return False
        lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
        if not lo <= float(bpm) <= hi:
            return False
    if "rating" in f:
        m = re.match(r"^(>=|<=|>|<|=)?(\d)$", f["rating"])
        r = int(song.d.get("rating") or 0)
        if not m:
            return False
        op, n = m.group(1) or "=", int(m.group(2))
        if not {">=": r >= n, "<=": r <= n, ">": r > n, "<": r < n, "=": r == n}[op]:
            return False
    if f.get("needsprepare"):
        if not any(genres.SYNTHS.get(s.get("synth"), {}).get("copies") and not s.get("hash") for s in song.sounds()):
            return False
    if f.get("setchanged"):
        cur = (song.d.get("set") or {})
        p = studio.sets.get(cur.get("id")) if studio and cur else None
        if not p or p.revision <= int(cur.get("revision") or 0):
            return False
    if f.get("programcheck"):
        from sm.deluge import program_checks
        if not program_checks(song):
            return False
    if f.get("originchanged"):
        return False                     # from 0.2, when copies are written
    return True


def lists_path(studio) -> str:
    return os.path.join(studio.own_dir, "smart-lists.json")


def load_lists(studio) -> dict:
    try:
        with open(lists_path(studio), encoding="utf-8") as f:
            d = json.load(f)
        return {k: v for k, v in d.items() if isinstance(v, str)}
    except (OSError, ValueError):
        return {}


def save_lists(studio, lists: dict):
    os.makedirs(studio.own_dir, exist_ok=True)
    with open(lists_path(studio), "w", encoding="utf-8") as f:
        json.dump(lists, f, indent=1)
