"""IDs kept on Drive (spec 1.0, 13.2): a small ids.json beside each library, so every PC gives a sound or pattern the
same ID. The same idea as the Patch Manager's _Patch Manager\\ids.json, for the Samples (HO0046) and the Patterns
section's patterns (IM0001, US0001; from Studio Manager 1.1 every pattern, PCBS014).

    {"ids": {"<key>": "HO0046", …}, "last": {"HO": 46, …}}

The key is the thing's identity: a sample's audio hash, a pattern's content hash. The file is merged, never
overwritten: save() keeps what other PCs wrote about things this PC doesn't have, and the highest number per code
ever handed out on any PC, so a number is never given twice.
"""
from __future__ import annotations

import json
import os
import re

ID_RX = re.compile(r"^([A-Z]{2,4})(\d{3,})$")      # HO0046, IM0001; 1.1 patterns PCBS014


def read(path) -> tuple[dict[str, str], dict[str, int]]:
    """({key: ID}, {code: last}) from the file, or empty when there is none or it can't be read."""
    if not path or not os.path.isfile(path):
        return {}, {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}, {}
    ids = {k: v for k, v in (data.get("ids") or {}).items() if isinstance(v, str) and ID_RX.match(v)}
    last = {c: n for c, n in (data.get("last") or {}).items() if isinstance(n, int)}
    return ids, last


def save(path, mine: dict[str, str], mine_last: dict[str, int]) -> bool:
    """Merge this PC's IDs into the file. -> False when the folder isn't there (nothing written)."""
    if not path or not os.path.isdir(os.path.dirname(path)):
        return False
    old, old_last = read(path)
    every = {k: v for k, v in old.items() if k not in mine} | mine
    last = dict(old_last)
    for c, n in mine_last.items():
        last[c] = max(last.get(c, 0), n)
    for v in every.values():                       # never below a number that is in use
        m = ID_RX.match(v)
        last[m.group(1)] = max(last.get(m.group(1), 0), int(m.group(2)))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"ids": dict(sorted(every.items())), "last": dict(sorted(last.items()))}, f, indent=0)
    os.replace(tmp, path)
    return True


def split(i: str) -> tuple[str, int]:
    m = ID_RX.match(i)
    return m.group(1), int(m.group(2))
