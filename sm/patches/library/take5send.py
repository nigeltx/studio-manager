"""Writing a program to the Sequential Take 5 (1.18), with the same care as every other write in the app.

The app has written Take 5 user slots since the Patch Manager, so this module adds nothing to the act of
writing. What it adds is the shape the Sub 37 got in 1.10: read the slot first so there is always a backup,
send, read the slot back, and say what landed rather than what was sent.

The Take 5 is the easier of the two synths to write safely, for one reason: a Program Data Dump carries its own
bank and program, so the app writes where it was told. The Sub 37 stores into whichever preset is SELECTED on
the synth, and nothing it sends says which that is, so sub37send has to ask the person and show the name of what
it read (sub37send.read_slot). Here the read-back is addressed by number, so there is no doubt which slot came
back.

Nothing in here touches the factory banks: a Take 5 user slot is U1-01 to U16-16, and slot_number refuses
anything else. U16-16 holds Basic Program and `free_slot` never offers it.
"""
from __future__ import annotations

import time

from ..drivers.take5 import program_to
from . import take5 as T
from .formats import FormatError

# Where song sounds go, by the habit in the spec: library sounds fill from U1-01 up, song sounds come down from
# U16-15, and U16-16 is left holding the init program.
INIT_SLOT = (16, 16)
SONG_FROM = (16, 15)


class Take5Error(RuntimeError):
    pass


def read_slot(drv, bank: int, slot: int, timeout: float = 2.0) -> dict:
    """What is in a user slot now. -> {"msg", "name", "data"}; raises if the synth doesn't answer."""
    T.slot_number(T.slot_label(bank, slot))        # refuses a slot that isn't a user slot
    msg = drv.read_program(bank, slot, timeout)
    if msg is None:
        raise Take5Error(f"the Take 5 didn't answer for {T.slot_label(bank, slot)} — is it connected over USB, "
                         "with GLOBAL 20 MIDI Sysex On?")
    data = T.data_of(msg)
    return {"msg": bytes(msg), "name": T.name_get(data), "data": data}


def send_program(drv, bank: int, slot: int, msg: bytes, settle: float = 0.5, timeout: float = 2.0) -> dict:
    """The one way a program is written. Read first, send, read back by number, say what landed.

    -> {"backup", "sent", "read", "ok", "differ", "note"}. The backup is always there, because nothing is sent
    until the slot has been read."""
    if (int(bank), int(slot)) == INIT_SLOT:
        raise Take5Error(f"{T.slot_label(*INIT_SLOT)} holds Basic Program, which the app does not write over.")
    before = read_slot(drv, bank, slot, timeout)   # raises rather than writing to a slot we cannot read first
    stored = program_to(bytes(msg), int(bank), int(slot))
    drv.send(stored) if hasattr(drv, "send") else drv.dev.send(stored)
    time.sleep(settle)
    after = drv.read_program(bank, slot, timeout)
    if after is None:
        return {"backup": before["msg"], "sent": stored, "read": None, "ok": False, "differ": None,
                "note": f"the Take 5 stopped answering after the send. What was in {T.slot_label(bank, slot)} is "
                        "kept, and Put it back will restore it."}
    want, got = T.data_of(msg), T.data_of(after)
    differ = sum(1 for a, b in zip(want, got) if a != b)
    if differ == 0:
        note = f"stored in {T.slot_label(bank, slot)}, and read back byte for byte."
    elif got == before["data"]:
        note = ("the Take 5 ignored it and nothing changed — check GLOBAL 20 MIDI Sysex is On and that the synth "
                "is not in a menu.")
    else:
        note = f"the program changed but is not what was sent ({differ} of {len(want):,} bytes differ)."
    return {"backup": before["msg"], "sent": stored, "read": bytes(after), "ok": differ == 0, "differ": differ,
            "note": note}


def put_back(drv, bank: int, slot: int, backup: bytes, settle: float = 0.5, timeout: float = 2.0) -> dict:
    """Undo: the program that was in the slot goes back into it, the same way it came out."""
    return send_program(drv, bank, slot, backup, settle, timeout)


def audition(drv, msg: bytes) -> None:
    """Play it without storing anything: the edit buffer takes a program and keeps nothing."""
    edit = T.as_edit(bytes(msg))
    drv.send(edit) if hasattr(drv, "send") else drv.dev.send(edit)


def check_stored(drv, bank: int, slot: int, msg: bytes, timeout: float = 2.0) -> dict:
    """Proves the store itself rather than the wire: read the slot again, by number, and compare."""
    now = drv.read_program(bank, slot, timeout)
    if now is None:
        raise Take5Error("the Take 5 didn't answer.")
    data = T.data_of(now)
    same = data == T.data_of(msg)
    return {"read": bytes(now), "ok": same, "name": T.name_get(data),
            "note": f"{T.slot_label(bank, slot)} holds what was written." if same else
                    f"{T.slot_label(bank, slot)} does not hold what was written."}


def free_slot(taken, start=SONG_FROM) -> tuple[int, int] | None:
    """The first free user slot at or below `start`, going down. `taken` is any container of (bank, slot).

    Going down from U16-15 is the spec's habit for song sounds, and it keeps them clear of the library sounds
    that Fill user slots packs upward from U1-01. U16-16 is never offered."""
    have = {(int(b), int(s)) for b, s in taken}
    b, s = int(start[0]), int(start[1])
    n = (b - 1) * T.PER_BANK + (s - 1)
    for k in range(n, -1, -1):
        cand = (k // T.PER_BANK + 1, k % T.PER_BANK + 1)
        if cand != INIT_SLOT and cand not in have:
            return cand
    return None


def build_and_send(drv, recipe, bank: int, slot: int, base=None, settle: float = 0.5,
                   timeout: float = 2.0) -> dict:
    """Build from the recipe, then write it. -> the send result, with "left" and "excluded" named."""
    try:
        msg, left = recipe.program(bank, slot, base)
    except FormatError as e:
        raise Take5Error(str(e)) from None
    out = send_program(drv, bank, slot, msg, settle, timeout)
    out["left"] = left
    out["excluded"] = recipe.excluded()
    if out["excluded"]:
        out["note"] += (" Not written, because the bench test could not establish their bytes: "
                        + ", ".join(out["excluded"]) + ".")
    return out


__all__ = ["INIT_SLOT", "SONG_FROM", "Take5Error", "audition", "build_and_send", "check_stored", "free_slot",
           "put_back", "read_slot", "send_program"]
