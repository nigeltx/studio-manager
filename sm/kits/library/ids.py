"""Kit IDs (1.14, Nigel 1 Dec 2026: "Sub-genre code then Synth, such as PCSY001").

    PC    SY    001
    │     │     └── the number, counting up, never given out twice
    │     └──────── the instrument it plays on: SY Syntakt, DL Deluge
    └────────────── the sub-genre's code, the same two letters songs and patterns use (Psy › Chill = PC)

A kit with no genre yet uses UN, like an unknown patch type: UNSY001. Numbers count up per code (PCSY, IASY,
UNDL …) and are never reused, even when a kit is gone, so an ID always means the one kit.

Unlike a patch, a kit is a folder you can rename and a thing you keep editing on the synth, so its ID can't be
worked out from its contents — it is written into its own kit.json the first time the kit is seen, and stays
with it from then on. A copy of every ID is kept in Kits\\_Kit Manager\\ids.json, merged rather than overwritten,
so another PC reading the same Drive folder shows the same IDs (sm/idfile.py).
"""
from __future__ import annotations

import logging
import os
import re

from sm import genres as _genres
from sm import idfile

log = logging.getLogger("sm.kits")

# 1.26: SY is no longer handed out, but it stays in the table so an existing PCSY001 in ids.json still
# reads as a kit ID and its number is never given to anything else. MP joined in 1.36 for the MPC's own
# drum programs, which are Akai's files rather than kit folders - see `mpcids.py`.
from sm import instruments as _instruments     # noqa: E402 - 1.69: every code ever given, retired ones too
SYNTH_CODE = _instruments.kit_codes()
GIVEN_OUT = tuple(i.key for i in _instruments.with_role("kits") if i.kit_code)
UNKNOWN = "UN"                                  # no genre yet
ID_RX = re.compile(r"^([A-Z]{2})([A-Z]{2})(\d{3,})$")
FILE = "ids.json"


def code_for(genre_code: str, synth: str) -> str:
    """('PC', 'syntakt') -> 'PCSY'. A genre the list doesn't know, or none, gives UN."""
    g = (genre_code or "").strip().upper()
    if len(g) != 2 or g not in _genres.GENRES:
        g = UNKNOWN
    return g + SYNTH_CODE.get(synth, UNKNOWN)


def fmt(code: str, num: int) -> str:
    """('PCSY', 1) -> 'PCSY001' (four digits once a code passes 999)."""
    return f"{code}{num:03d}"


def split(kid: str) -> tuple[str, str, int]:
    """'PCSY001' -> ('PC', 'SY', 1). Raises ValueError when it isn't a kit ID."""
    m = ID_RX.match(kid or "")
    if not m:
        raise ValueError(f"'{kid}' isn't a kit ID")
    return m.group(1), m.group(2), int(m.group(3))


def is_id(kid: str) -> bool:
    return bool(ID_RX.match(kid or ""))


def synth_of(kid: str) -> str:
    """The synth a kit ID plays on, or ''."""
    try:
        _, s, _ = split(kid)
    except ValueError:
        return ""
    return next((k for k, v in SYNTH_CODE.items() if v == s), "")


def path(root: str) -> str:
    from . import layout as L
    return os.path.join(L.mine_dir(root), FILE)


class Registry:
    """Every kit ID this library has given out, read from and written back to ids.json on Drive."""

    def __init__(self, root: str = ""):
        self.root = root or ""
        self.ids, self.last = idfile.read(path(self.root)) if self.root else ({}, {})

    def take(self, genre_code: str, synth: str, key: str = "") -> str:
        """The next free ID for this genre and synth, marked as used. `key` is only for the record on Drive —
        what the ID was given to — so another PC can see it; the ID itself lives in the kit's kit.json."""
        code = code_for(genre_code, synth)
        num = self.last.get(code, 0) + 1
        kid = fmt(code, num)
        self.last[code] = num
        self.ids[key or kid] = kid
        return kid

    def remember(self, kid: str, key: str = ""):
        """A kit that already carries an ID: keep the number from ever being handed out again."""
        try:
            g, s, n = split(kid)
        except ValueError:
            return
        code = g + s
        self.last[code] = max(self.last.get(code, 0), n)
        self.ids[key or kid] = kid

    def save(self) -> bool:
        """Write ids.json, making _Kit Manager if it isn't there yet. Without this the file is quietly not
        written on a library that has never been laid out, and every kit is handed number 001 again."""
        if not self.root:
            return False
        p = path(self.root)
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
        except OSError as e:
            log.warning("Couldn't make the folder for the kit IDs: %s", e)
            return False
        return idfile.save(p, self.ids, self.last)
