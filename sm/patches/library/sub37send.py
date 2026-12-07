"""Writing a preset to the Moog Sub 37 (1.10), with the same care as every other write in the app.

Until 1.10 this app only ever read the Sub 37. Two things changed on 1 December 2026: Nigel lifted the rule, now
that every preset is backed up, and the bench test worked out the preset format byte for byte, so the app can
build a preset rather than only hand one back (sub37.py, and the findings in the Music Studio project at
claude/sub37-bench-test/findings-2026-12-01.md).

The shape of a write is Moog's, not ours, and it is why the steps below look as they do:

  * A stored-preset message goes into whichever preset is SELECTED on the synth. Nothing the Sub 37 sends says
    which one that is, so the slot is the one thing only the person at the synth can tell us. The app asks, and
    shows the name of the sound it read out of the slot so a wrong answer is obvious before anything is written.
  * The edit buffer CAN be asked for, which Moog's manual does not mention. That is what makes a backup and a
    read-back possible without anyone pressing SEND.
  * Storing does not load the preset into the edit buffer, so an immediate read-back proves what arrived over
    the wire but not what was stored. The app sends the sound to the edit buffer as well — so the synth is
    playing what it just stored — and `check_stored` is there for proving the store itself, after you change
    preset on the synth and come back.
"""
from __future__ import annotations

import time

from .formats import S37_BUFFER, S37_ID, S37_LEN, S37_PRESET
from . import sub37 as S

# Not in Moog's manual; confirmed on firmware 1.2.0, 1 December 2026 (bench test 16).
REQ_BUFFER = bytes([0xF0, 0x04, 0x0C, 0x06] + [0] * 12 + [0xF7])

SLOTS = 256


def req_preset(slot: int) -> bytes:
    """Ask for one STORED preset by number (7 December 2026; Moog documents none of this).

    The payload is the shape of a reply header — <type> <ver> <slot hi> <slot lo> — with 01 where the reply
    puts its type, so 00 asks for the edit buffer and 01 asks for a slot. Proven on slots 0, 1, 5, 127 and
    200, each reply reporting the slot it was given and matching the ALL PRESETS backup byte for byte.

    The range check is this function's job, not the synth's: slot 896 came back as the preset in the LAST
    slot rather than an error, so out of range clamps silently and a typo would read the wrong preset."""
    n = int(slot)
    if not 0 <= n < SLOTS:
        raise ValueError(f"preset {slot} is outside 0-{SLOTS - 1} (the synth would clamp it, not refuse it)")
    return bytes([0xF0, 0x04, 0x0C, 0x06, 0x01, n >> 7, n & 0x7F] + [0] * 9 + [0xF7])


class Sub37Error(RuntimeError):
    pass


def _is_one(m) -> bool:
    return len(m) == S37_LEN and bytes(m[:3]) == S37_ID and m[3] in (S37_BUFFER, S37_PRESET)


def ask_buffer(dev, timeout: float = 3.0):
    """What the synth is playing now. -> the 756-byte message, or None if it didn't answer."""
    r = dev.request(REQ_BUFFER, lambda m: _is_one(m) and m[3] == S37_BUFFER, timeout)
    return bytes(r) if r else None


def ask_preset(dev, slot: int, timeout: float = 3.0):
    """One STORED preset by number, with nobody at the synth. -> the 756-byte message, or None.

    The reply's own header says which slot it is, and this refuses one that disagrees rather than handing
    back a preset from somewhere else. That check is what catches a clamped out-of-range request, and it is
    cheap: the synth puts the number there itself."""
    want = req_preset(slot)
    r = dev.request(want, lambda m: _is_one(m) and m[3] == S37_PRESET, timeout)
    if not r:
        return None
    got = (r[5] << 7) | r[6]
    if got != int(slot):
        raise Sub37Error(f"asked the Sub 37 for preset {slot_label(slot)} and it answered with "
                         f"{slot_label(got)} — reading the bank has been stopped rather than filing a preset "
                         "under the wrong slot.")
    return bytes(r)


def read_bank(dev, progress=None, cancelled=None, timeout: float = 3.0, slots: int = SLOTS) -> dict:
    """Every preset, by number, without anyone touching the synth (7 December 2026).

    This is what the ALL PRESETS wait used to be for, and it is better in every way: no SEND press, no
    three-minute dump that fails whole if it is interrupted, and each preset arrives already knowing its own
    slot. A read that stops part way still returns what it got.

    -> {"msgs": {slot: message}, "missed": [slot, …], "stopped": bool}"""
    msgs, missed = {}, []
    for n in range(int(slots)):
        if cancelled is not None and cancelled():
            return {"msgs": msgs, "missed": missed, "stopped": True}
        if progress is not None:
            progress(n, slots, f"Reading preset {slot_label(n)}")
        m = ask_preset(dev, n, timeout)
        if m is None:
            missed.append(n)
        else:
            msgs[n] = m
    if progress is not None:
        progress(slots, slots, "Read the whole bank")
    return {"msgs": msgs, "missed": missed, "stopped": False}


def read_slot(dev, timeout: float = 3.0) -> dict:
    """Read the selected preset, so the caller can show its name before writing over it.

    What comes back is the edit buffer, which is the stored preset unless knobs have been turned since it was
    selected. `stale` says so when a backup is on hand to compare with."""
    msg = ask_buffer(dev, timeout)
    if msg is None:
        raise Sub37Error("the Sub 37 didn't answer — is it connected over USB, with MIDI › 2.1 IN PORTS and "
                         "2.2 OUT PORTS set to USB?")
    return {"msg": msg, "name": S.name_get(S.data_of(msg))}


def unsaved_edits(buffer_msg: bytes, stored_msg: bytes | None) -> bool:
    """True when what the synth is playing is not what its slot holds — knobs turned and not saved."""
    if stored_msg is None:
        return False
    return S.data_of(buffer_msg) != S.data_of(stored_msg)


def send_preset(dev, slot: int, msg: bytes, settle: float = 0.6, timeout: float = 3.0) -> dict:
    """The one way a preset is written. Read first, send, read back, say what landed.

    -> {"backup", "sent", "read", "ok", "differ", "note"}. The backup is always there, because nothing is sent
    until the slot has been read."""
    before = ask_buffer(dev, timeout)
    if before is None:
        raise Sub37Error("the Sub 37 didn't answer the buffer request, so nothing was sent — it is not safe to "
                         "write to a slot we cannot read first.")
    stored = S.as_stored(msg, slot)
    dev.send(stored)
    time.sleep(settle)
    dev.send(S.as_buffer(msg))            # so the synth is playing what it just stored, and the read-back means something
    time.sleep(settle)
    after = ask_buffer(dev, timeout)
    if after is None:
        return {"backup": before, "sent": stored, "read": None, "ok": False, "differ": None,
                "note": "the Sub 37 stopped answering after the send. What was in the slot is kept, and Put it "
                        "back will restore it."}
    want, got = S.data_of(msg), S.data_of(after)
    differ = sum(1 for a, b in zip(want, got) if a != b)
    if differ == 0:
        note = f"stored in preset {slot_label(slot)}, and read back byte for byte."
    elif got == S.data_of(before):
        note = ("the Sub 37 ignored it and nothing changed — check MIDI › 3.3 SYSEX and that the synth is not "
                "in a menu.")
    else:
        note = f"the sound changed but is not what was sent ({differ} of {len(want)} bytes differ)."
    return {"backup": before, "sent": stored, "read": after, "ok": differ == 0, "differ": differ, "note": note}


def check_stored(dev, msg: bytes, timeout: float = 3.0) -> dict:
    """After you change preset on the synth and come back, this proves the store itself rather than the wire."""
    now = ask_buffer(dev, timeout)
    if now is None:
        raise Sub37Error("the Sub 37 didn't answer.")
    same = S.data_of(now) == S.data_of(msg)
    return {"read": now, "ok": same, "name": S.name_get(S.data_of(now)),
            "note": "the preset holds what was written." if same else
                    "the preset does not hold what was written — did the right slot stay selected?"}


def put_back(dev, slot: int, backup: bytes, settle: float = 0.6, timeout: float = 3.0) -> dict:
    """Undo: the preset that was in the slot goes back into it, the same way it came out."""
    return send_preset(dev, slot, S.as_buffer(backup), settle, timeout)


def audition(dev, msg: bytes) -> None:
    """Play it without storing anything: the edit buffer takes a sound and keeps nothing."""
    dev.send(S.as_buffer(msg))


def slot_label(slot: int) -> str:
    """The Sub 37 numbers its 256 presets 1-01 to 16-16."""
    n = max(0, min(255, int(slot)))
    return f"{n // 16 + 1}-{n % 16 + 1:02d}"


def slot_number(label: str) -> int:
    """"16-16" -> 255. Raises ValueError on anything else."""
    bank, _, s = str(label).strip().partition("-")
    b, n = int(bank), int(s)
    if not (1 <= b <= 16 and 1 <= n <= 16):
        raise ValueError(f"{label!r} is not a Sub 37 preset (1-01 to 16-16)")
    return (b - 1) * 16 + (n - 1)


__all__ = ["REQ_BUFFER", "SLOTS", "Sub37Error", "ask_buffer", "ask_preset", "audition", "check_stored",
           "put_back", "read_bank", "read_slot", "req_preset", "send_preset", "slot_label", "slot_number",
           "unsaved_edits"]
