"""Building a Moog Sub 37 preset from a recipe (1.10), and reading one back.

The format was worked out by the Sub 37 bench test on 1 December 2026; the findings are in the Music Studio
project at claude/sub37-bench-test/findings-2026-12-01.md and the parameter map is in sub37_params.py.

A preset is one 756-byte message:

    F0 04 0C <type> <ver> <slot hi> <slot lo> | 745 data bytes | checksum (3) | F7

Inside the data, byte 0 is spare and from byte 1 there are 248 groups of three, each holding a 14-bit value six
bits at a time, so every byte stays inside MIDI's seven. A full-range parameter is one of those groups. A switch or short list is bits, six to a byte, and the stream carries on in the byte
BELOW when one fills up (sub37_params has the map).

The checksum is the last piece, and it is what lets the app send a preset it has CHANGED rather than only one it
has read: it covers the groups alone, so the type byte can be changed without touching it (which is how audition
turns a stored preset into a buffer one).
"""
from __future__ import annotations

import json
import os

from .formats import (S37_BUFFER, S37_DATA_FROM, S37_ID, S37_LEN, S37_NAME_AT, S37_NAME_GROUPS, S37_PRESET,
                      FormatError)
from .sub37_params import CHOICES, NRPN, PARAMS

DATA_LEN = 745
GROUP_FROM, GROUP_COUNT = 1, 248       # 1 + 248*3 = 745
NAME_AT = S37_NAME_AT - S37_DATA_FROM  # the name in DATA offsets: message byte 23 is data byte 16
NAME_CHARS = S37_NAME_GROUPS * 2

_INIT: bytes | None = None


# ---------------------------------------------------------------- the three-byte groups

def group_get(data, at: int) -> int:
    return ((data[at] & 0x0F) << 12) | ((data[at + 1] & 0x3F) << 6) | (data[at + 2] & 0x3F)


def word_set(data: bytearray, at: int, w: int) -> None:
    """Write the whole 16 bits a group can hold, and nothing else. The bits above are left exactly as they were:
    the Sub 37 sends 0x40 in the first byte of a group from its edit buffer but 0x00 in most stored records, and
    both decode to the same number, so a preset edited in place stays byte-for-byte what it was apart from the
    value. A parameter never goes past 16383, but a pair of name characters uses all sixteen bits."""
    w = max(0, min(65535, int(w)))
    data[at] = (data[at] & 0xF0) | ((w >> 12) & 0x0F)
    data[at + 1] = (data[at + 1] & 0xC0) | ((w >> 6) & 0x3F)
    data[at + 2] = (data[at + 2] & 0xC0) | (w & 0x3F)


def group_set(data: bytearray, at: int, v: int) -> None:
    """A parameter: 0 to 16383, an NRPN's own range."""
    word_set(data, at, max(0, min(16383, int(v))))


def checksum(data) -> bytes:
    """(1 − the sum of all 248 group values) mod 65536, packed like a group.

    Unlike a parameter the checksum uses all four bits of its top nibble, because it runs to 65535. Proved
    against all 256 presets of a real ALL PRESETS backup (bench test 18)."""
    total = sum(group_get(data, g) for g in range(GROUP_FROM, DATA_LEN, 3))
    v = (1 - total) % 65536
    return bytes([0x40 | ((v >> 12) & 0x0F), (v >> 6) & 0x3F, v & 0x3F])


# ---------------------------------------------------------------- one parameter

def get(data, name: str) -> int:
    kind, where, _top = PARAMS[name]
    if kind == "group":
        return group_get(data, where)
    v = 0
    for i, (byte, mask) in enumerate(where):
        if data[byte] & mask:
            v |= 1 << i
    return v


def put(data: bytearray, name: str, value: int) -> None:
    kind, where, top = PARAMS[name]
    v = max(0, min(top, int(value)))
    if kind == "group":
        group_set(data, where, v)
        return
    for i, (byte, mask) in enumerate(where):
        if v >> i & 1:
            data[byte] |= mask
        else:
            data[byte] &= ~mask & 0xFF


def value_of(name: str, given) -> int:
    """A recipe may give a stepped parameter by name — "Note Priority": "LAST" — or by number."""
    if isinstance(given, str):
        choices = CHOICES.get(name)
        if not choices:
            raise FormatError(f"{name} takes a number, not {given!r}")
        want = given.strip().lower()
        for i, c in enumerate(choices):
            if c.strip().lower() == want:
                return i
        raise FormatError(f"{name} has no setting called {given!r} (it has {', '.join(choices)})")
    return int(given)


# ---------------------------------------------------------------- the name

def name_get(data) -> str:
    out = bytearray()
    for i in range(NAME_AT, NAME_AT + 3 * S37_NAME_GROUPS, 3):
        w = group_get(data, i)
        out += bytes([w >> 8, w & 0xFF])
    text = out.split(b"\x00")[0].decode("latin-1", "replace")
    return "".join(c for c in text if c.isprintable()).strip()


def name_set(data: bytearray, name: str) -> None:
    raw = "".join(c if 32 <= ord(c) < 127 else " " for c in name)[:NAME_CHARS].ljust(NAME_CHARS, "\x00")
    b = raw.encode("latin-1", "replace")
    for k in range(S37_NAME_GROUPS):
        word_set(data, NAME_AT + 3 * k, (b[2 * k] << 8) | b[2 * k + 1])


# ---------------------------------------------------------------- messages

def init_data() -> bytearray:
    """The Sub 37's own Init Preset, as the base a recipe is built on. Taken from a real ALL PRESETS backup,
    where all 104 unused slots held byte-for-byte the same sound."""
    global _INIT
    if _INIT is None:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                            "data", "sub37_init.bin")
        with open(path, "rb") as fh:
            _INIT = fh.read()
        if len(_INIT) != DATA_LEN:
            raise FormatError(f"sub37_init.bin is {len(_INIT):,} bytes, not {DATA_LEN}")
    return bytearray(_INIT)


def message(data, kind: int = S37_BUFFER, slot: int | None = None, ver: int = 7) -> bytes:
    """745 data bytes → a whole 756-byte message, with its checksum worked out from the data."""
    if len(data) != DATA_LEN:
        raise FormatError(f"a Sub 37 preset is {DATA_LEN} data bytes, not {len(data):,}")
    n = 0 if slot is None else max(0, min(255, int(slot)))
    head = bytes([0xF0, 0x04, 0x0C, kind, ver, n >> 7, n & 0x7F])
    return head + bytes(data) + checksum(data) + b"\xF7"


def data_of(msg: bytes) -> bytes:
    if not msg.startswith(S37_ID) or len(msg) != S37_LEN:
        raise FormatError("not a 756-byte Sub 37 preset message")
    return msg[S37_DATA_FROM:S37_DATA_FROM + DATA_LEN]


def checksum_ok(msg: bytes) -> bool:
    return checksum(data_of(msg)) == msg[S37_DATA_FROM + DATA_LEN:S37_DATA_FROM + DATA_LEN + 3]


def as_buffer(msg: bytes) -> bytes:
    """A stored preset turned into an edit-buffer one, so it can be heard without storing anything.
    The checksum covers the data only, so the type byte changes on its own."""
    return msg[:3] + bytes([S37_BUFFER]) + msg[4:]


def as_stored(msg: bytes, slot: int | None = None) -> bytes:
    n = msg[5:7] if slot is None else bytes([(int(slot) >> 7) & 0x7F, int(slot) & 0x7F])
    return msg[:3] + bytes([S37_PRESET]) + msg[4:5] + n + msg[7:]


# ---------------------------------------------------------------- the recipe

class Recipe:
    """A patch.json Claude wrote: a name, a type, and the parameters it sets, by Moog's own names."""

    def __init__(self, d: dict, path: str = ""):
        self.path = path
        self.raw = d
        self.id = str(d.get("id") or "").strip()
        self.name = str(d.get("name") or "").strip()
        self.synth = str(d.get("synth") or "sub37").strip()
        self.type = str(d.get("type") or "").strip()
        self.revision = int(d.get("revision") or 1)
        self.for_ = str(d.get("for") or "").strip()
        self.values = dict(d.get("values") or {})
        self.made = str(d.get("made") or "")
        self.from_ = d.get("from")

    @property
    def label(self) -> str:
        return f"{self.id} {self.name}".strip()

    def unknown(self) -> list[str]:
        """Names the recipe sets that the parameter map doesn't have. Named, never guessed at."""
        return [k for k in self.values if k not in PARAMS]

    def check(self) -> list[str]:
        """Everything wrong with the recipe, in words. Empty means it will build."""
        out = []
        if self.synth != "sub37":
            out.append(f"this builder is for the Sub 37, and the recipe says {self.synth!r}")
        if not self.name:
            out.append("the recipe has no name")
        for k in self.unknown():
            out.append(f"{k} is not one of the Sub 37's saved parameters")
        for k, v in self.values.items():
            if k not in PARAMS:
                continue
            try:
                n = value_of(k, v)
            except FormatError as e:
                out.append(str(e))
                continue
            top = PARAMS[k][2]
            if not 0 <= n <= top:
                out.append(f"{k} is {n}, and it goes from 0 to {top}")
        return out

    def build(self, base=None) -> tuple[bytearray, list[str]]:
        """-> the 745 data bytes, and the parameters it could not place (named, not guessed at)."""
        bad = self.check()
        if bad:
            raise FormatError("; ".join(bad))
        data = bytearray(base) if base is not None else init_data()
        if len(data) != DATA_LEN:
            raise FormatError(f"the base is {len(data):,} bytes, not {DATA_LEN}")
        left = []
        for k, v in self.values.items():
            if k in PARAMS:
                put(data, k, value_of(k, v))
            else:
                left.append(k)
        name_set(data, self.name or self.id)
        return data, left

    def preset(self, slot: int | None = None, base=None) -> tuple[bytes, list[str]]:
        data, left = self.build(base)
        return message(data, S37_PRESET if slot is not None else S37_BUFFER, slot), left


def read_recipe(path: str) -> Recipe:
    with open(path, encoding="utf-8") as fh:
        return Recipe(json.load(fh), path)


def recipe_from(msg: bytes, rid: str = "", name: str = "", ptype: str = "") -> dict:
    """The other way round: a preset read off the synth written out as a recipe, so a sound you made by hand
    can be edited as text and built again."""
    data = data_of(msg)
    values = {}
    for k in PARAMS:
        v = get(data, k)
        choices = CHOICES.get(k)
        values[k] = choices[v] if choices and v < len(choices) else v
    return {"format": "studio-manager-patch", "schema": 1, "id": rid, "name": name or name_get(data),
            "synth": "sub37", "type": ptype, "revision": 1, "for": "", "values": values,
            "left": [], "made": "", "from": None}


__all__ = ["CHOICES", "DATA_LEN", "NRPN", "PARAMS", "Recipe", "as_buffer", "as_stored", "checksum",
           "checksum_ok", "data_of", "get", "group_get", "group_set", "init_data", "message", "name_get",
           "name_set", "put", "read_recipe", "recipe_from", "value_of", "word_set"]
