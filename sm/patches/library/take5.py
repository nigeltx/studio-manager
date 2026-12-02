"""The Sequential Take 5's program format, and building one from a recipe (1.18).

The app has written Take 5 user slots since the Patch Manager, but only ever a program it had read from
somewhere. Building one needed a map of the 4,096 bytes, and the Take 5 bench test produced it on 1 Dec 2026
(take5_params.py, and the findings in the Music Studio project at
claude/take5-bench-test/findings-2026-12-01.md).

Three things about the format are worth having in one place, because each cost something to learn:

  * A program is 4,096 bytes with its 20-character name at offset 195 - confirmed from Sequential's own editor
    files before the synth was touched: its Basic Program is exactly that, and so are all 384 programs in its
    two factory banks.
  * The packing fills the last group out to seven. Sequential's MIDI Implementation gives 4,693 bytes for an
    edit buffer and 4,695 for a program and calls the mismatch an inconsistency; it is not one. 4,096 bytes pack
    to 586 x 8 = 4,688, and 4,688 + F0 01 35 03 .. F7 = 4,693, while the stored form's extra bank and program
    bytes make 4,695. Both land exactly.
  * The program is laid out in Osc1/Osc2 PAIRS rather than parameter order, and the two halves of a 14-bit value
    are not adjacent: Osc1FreqFine is bytes 2 and 4, Osc2FreqFine bytes 3 and 5. Which way round was settled
    against the 384 factory programs - that order gives exactly 0-1400 in all 384, the reverse fits 10.

Unlike the Sub 37 there is no checksum, and a stored-program message carries its own bank and program, so the
app writes where it was told rather than wherever the synth happens to be sitting.
"""
from __future__ import annotations

import json
import os

from .formats import (FormatError, T5_EDIT, T5_ID, T5_NAME_AT, T5_NAME_LEN, T5_PROGRAM, pack_ms, t5_payload,
                      unpack_ms)
from .take5_params import EXCLUDED, PARAMS, clamp

DATA_LEN = 4096
PACKED_LEN = 4688
BANKS, PER_BANK = 16, 16          # user banks U1-U16, sixteen programs each

_INIT: bytes | None = None


# ---------------------------------------------------------------- the bytes
def data_of(msg: bytes) -> bytes:
    """The 4,096 unpacked bytes of a program or edit-buffer message."""
    un = unpack_ms(t5_payload(msg))
    if len(un) < DATA_LEN:
        raise FormatError(f"that Take 5 message unpacks to {len(un):,} bytes, not {DATA_LEN:,}")
    return un[:DATA_LEN]


def message(data, kind: int = T5_EDIT, bank: int | None = None, slot: int | None = None) -> bytes:
    """4,096 bytes -> a Take 5 message. A program needs its bank and slot, counted from 1."""
    if len(data) != DATA_LEN:
        raise FormatError(f"a Take 5 program is {DATA_LEN:,} bytes, not {len(data):,}")
    body = pack_ms(bytes(data), pad=True)
    if kind == T5_PROGRAM:
        if bank is None or slot is None:
            raise FormatError("a stored program needs a bank and a slot")
        head = T5_ID + bytes([T5_PROGRAM, int(bank) - 1, int(slot) - 1])
    else:
        head = T5_ID + bytes([T5_EDIT])
    return head + body + b"\xF7"


def as_edit(msg: bytes) -> bytes:
    """The same sound as an edit buffer: played, not stored."""
    return message(data_of(msg), T5_EDIT)


def as_program(msg: bytes, bank: int, slot: int) -> bytes:
    """The same sound addressed to a user slot."""
    return message(data_of(msg), T5_PROGRAM, bank, slot)


# ---------------------------------------------------------------- one parameter
def get(data, name: str) -> int:
    """What a parameter is set to, as the synth shows it."""
    k = PARAMS.get(name)
    if k is None:
        raise FormatError(f"{name} is not one of the Take 5's mapped parameters")
    kind, where, _, _ = k
    if kind == "byte":
        return data[where]
    if kind == "pair":
        lo, hi = where
        return data[lo] | data[hi] << 8
    byte, mask = where
    return 1 if data[byte] & mask else 0


def put(data: bytearray, name: str, value: int) -> None:
    """Set a parameter, held inside what the synth actually stores for it."""
    k = PARAMS.get(name)
    if k is None:
        raise FormatError(f"{name} is not one of the Take 5's mapped parameters")
    kind, where, _, _ = k
    v = clamp(name, value)
    if kind == "byte":
        data[where] = v & 0xFF
    elif kind == "pair":
        lo, hi = where
        data[lo], data[hi] = v & 0xFF, (v >> 8) & 0xFF
    else:
        byte, mask = where
        data[byte] = (data[byte] | mask) if v else (data[byte] & ~mask & 0xFF)


def value_of(name: str, given) -> int:
    """A recipe's value as a number. A switch may be written true/false or on/off."""
    if isinstance(given, bool):
        return 1 if given else 0
    if isinstance(given, str):
        t = given.strip().lower()
        if t in ("on", "yes", "true"):
            return 1
        if t in ("off", "no", "false"):
            return 0
        try:
            return int(round(float(t)))
        except ValueError:
            raise FormatError(f"{name} is {given!r}, which is not a number") from None
    if isinstance(given, (int, float)):
        return int(round(given))
    raise FormatError(f"{name} is {given!r}, which is not a number")


def name_get(data) -> str:
    raw = bytes(data[T5_NAME_AT:T5_NAME_AT + T5_NAME_LEN])
    return raw.split(b"\x00")[0].decode("latin-1", "replace").strip()


def name_set(data: bytearray, name: str) -> None:
    raw = str(name).encode("latin-1", "replace")[:T5_NAME_LEN]
    data[T5_NAME_AT:T5_NAME_AT + T5_NAME_LEN] = raw + b" " * (T5_NAME_LEN - len(raw))


def init_data() -> bytearray:
    """The Take 5's own Basic Program, as the base a recipe is built on - the editor's own copy of it, so a
    recipe only has to name what it changes."""
    global _INIT
    if _INIT is None:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                            "data", "take5_init.bin")
        with open(path, "rb") as fh:
            _INIT = fh.read()
        if len(_INIT) != DATA_LEN:
            raise FormatError(f"take5_init.bin is {len(_INIT):,} bytes, not {DATA_LEN:,}")
    return bytearray(_INIT)


# ---------------------------------------------------------------- slots
def slot_label(bank: int, slot: int) -> str:
    return f"U{int(bank)}-{int(slot):02d}"


def slot_number(label: str) -> tuple[int, int]:
    """"U16-15" -> (16, 15). Raises ValueError on anything else."""
    t = str(label).strip().upper().lstrip("U")
    bank, _, s = t.partition("-")
    b, n = int(bank), int(s)
    if not (1 <= b <= BANKS and 1 <= n <= PER_BANK):
        raise ValueError(f"{label!r} is not a Take 5 user slot (U1-01 to U16-16)")
    return b, n


def program_number(bank: int, slot: int) -> tuple[int, int]:
    """What a Deluge clip sends to select that slot: (sub-bank, program), proven 27 Nov 2026."""
    return int(bank) - 1, int(slot) - 1


# ---------------------------------------------------------------- a recipe
class Recipe:
    """A patch.json Claude wrote: a name, a type, and the parameters it sets, by Sequential's own names."""

    def __init__(self, d: dict, path: str = ""):
        self.path = path
        self.raw = d
        self.id = str(d.get("id") or "").strip()
        self.name = str(d.get("name") or "").strip()
        self.synth = str(d.get("synth") or "take5").strip()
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
        """Names the recipe sets that are not mapped at all."""
        return [k for k in self.values if k not in PARAMS and k not in EXCLUDED]

    def excluded(self) -> list[str]:
        """Names the recipe sets that the bench test could not establish. Never written, always named."""
        return [k for k in self.values if k in EXCLUDED]

    def check(self) -> list[str]:
        """Everything wrong with the recipe, in words. Empty means it will build."""
        out = []
        if self.synth != "take5":
            out.append(f"this builder is for the Take 5, and the recipe says {self.synth!r}")
        if not self.name:
            out.append("the recipe has no name")
        for k in self.unknown():
            out.append(f"{k} is not one of the Take 5's parameters")
        for k, v in self.values.items():
            if k not in PARAMS:
                continue
            try:
                n = value_of(k, v)
            except FormatError as e:
                out.append(str(e))
                continue
            _, _, lo, hi = PARAMS[k]
            if not lo <= n <= hi:
                out.append(f"{k} is {n}, and the Take 5 stores {lo} to {hi}")
        return out

    def build(self, base=None) -> tuple[bytearray, list[str]]:
        """-> the 4,096 bytes, and the parameters it could not place (named, not guessed at)."""
        bad = self.check()
        if bad:
            raise FormatError("; ".join(bad))
        data = bytearray(base) if base is not None else init_data()
        if len(data) != DATA_LEN:
            raise FormatError(f"the base is {len(data):,} bytes, not {DATA_LEN:,}")
        left = []
        for k, v in self.values.items():
            if k in PARAMS:
                put(data, k, value_of(k, v))
            else:
                left.append(k)
        name_set(data, self.name or self.id)
        return data, left

    def program(self, bank: int | None = None, slot: int | None = None, base=None) -> tuple[bytes, list[str]]:
        data, left = self.build(base)
        if bank is None or slot is None:
            return message(data, T5_EDIT), left
        return message(data, T5_PROGRAM, bank, slot), left


def read_recipe(path: str) -> Recipe:
    with open(path, encoding="utf-8") as fh:
        return Recipe(json.load(fh), path)


def recipe_from(msg: bytes, rid: str = "", name: str = "", ptype: str = "") -> dict:
    """The other way round: a program read off the synth written out as a recipe, so a sound you made by hand
    can be edited as text and built again."""
    data = data_of(msg)
    values = {k: get(data, k) for k in PARAMS}
    return {"format": "studio-manager-patch", "schema": 1, "id": rid, "name": name or name_get(data),
            "synth": "take5", "type": ptype, "revision": 1, "for": "", "values": values, "left": [],
            "made": "", "from": None}


__all__ = ["BANKS", "DATA_LEN", "PACKED_LEN", "PER_BANK", "Recipe", "as_edit", "as_program", "data_of", "get",
           "init_data", "message", "name_get", "name_set", "program_number", "put", "read_recipe",
           "recipe_from", "slot_label", "slot_number", "value_of"]
