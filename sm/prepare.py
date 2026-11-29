"""Prepare song (spec 5.3): put the song's copies on the Take 5 and Sub 37, named PG04 / PG04A …, in their song slots.

Plan first (nothing written), then you say Write. For each copy sound on the card:
- its library patch file comes from the Patch Manager's index (Patches\\<Synth>\\Patches\\…);
- the copy is that file with the song's name in it, made for its slot (sm/synths.py);
- a slot is only written when it holds a blank sound (Basic Program / Init Preset) or an older copy for this same
  song. The Take 5 slot is read live first; the Sub 37 can't be read, so the Patch Manager's last read is trusted.
- Take 5: the old program is kept in the song's Backups folder, the copy is written and read back; if what comes
  back differs, the old program is written back and the line fails.
- Sub 37: the slot is selected (CC 32 + program change), the copy sent; it can't be read back — the synth's screen
  shows the name.
The card records each copy's hash, so the next Prepare knows what is already there.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from sm import genres
from sm import song as S
from sm import synths as Y


class PrepareError(RuntimeError):
    pass


@dataclass
class Line:
    synth: str
    sound: dict                      # the card's sound line (updated in place after a write)
    name: str                        # PT01A
    slot: list
    origin: str                      # BL024
    origin_name: str = ""
    data: bytes = b""                # the copy to write
    now: str = ""                    # what the slot holds now, by name
    action: str = "write"            # write | ok | blocked
    reason: str = ""
    result: str = ""

    @property
    def place(self) -> str:
        return S.slot_text(self.synth, self.slot)

    @property
    def label(self) -> str:
        who = f"{genres.synth_label(self.synth)} {self.place}"
        if self.action == "write":
            return f"{who}: {self.now or 'unknown'} → {self.name}  ({self.origin} {self.origin_name})"
        if self.action == "ok":
            return f"{who}: {self.name} is already there"
        return f"{who}: not written — {self.reason}"


@dataclass
class Plan:
    song: object
    lines: list = field(default_factory=list)
    devices: dict = field(default_factory=dict)     # synth → Device

    @property
    def todo(self):
        return [ln for ln in self.lines if ln.action == "write"]

    def close(self):
        for d in self.devices.values():
            try:
                d.close()
            except Exception:  # noqa: BLE001
                pass
        self.devices = {}


def _free_name(name: str, sid: str) -> bool:
    n = (name or "").strip()
    return not n or n.lower() in S.BLANK_NAMES or S.id_in(n) == sid


def make_plan(card, studio, open_device=None) -> Plan:
    """open_device(synth) → a Device or None; the default opens the synth's USB MIDI port (sm/midi/hub.py)."""
    if open_device is None:
        from sm.midi.hub import Hub
        hub = Hub()
        open_device = hub.open
    plan = Plan(card)
    for synth in ("sub37", "take5"):
        for line in card.copy_sounds(synth):
            name = card.copy_name(line)
            p = studio.patch(line.get("origin", "")) or {}
            ln = Line(synth, line, name, line.get("slot"), line.get("origin", ""), p.get("name", ""))
            plan.lines.append(ln)
            if not ln.slot:
                ln.action, ln.reason = "blocked", "no song slot yet (press Plan slots)"
                continue
            path = p.get("file", "")
            if not p:
                ln.action, ln.reason = "blocked", f"{ln.origin} isn't in the Patch Manager's list"
                continue
            if not path or not os.path.isfile(path):
                ln.action, ln.reason = "blocked", f"{ln.origin}'s patch file isn't in Studio › Patches ({path or 'none'})"
                continue
            try:
                with open(path, "rb") as f:
                    raw = f.read()
                b, n = ln.slot
                ln.data = Y.t5_program(raw, name, b, n) if synth == "take5" else Y.s37_preset(raw, name, b, n)
            except (OSError, Y.SynthError) as e:
                ln.action, ln.reason = "blocked", f"{os.path.basename(path)}: {e}"
                continue
    # what the slots hold now
    for synth in ("sub37", "take5"):
        lines = [ln for ln in plan.lines if ln.synth == synth and ln.action == "write"]
        if not lines:
            continue
        dev = open_device(synth)
        if dev is None:
            for ln in lines:
                ln.action, ln.reason = "blocked", f"the {genres.synth_label(synth)} isn't connected to this PC by USB"
            continue
        plan.devices[synth] = dev
        occ = studio.occupied(synth) if synth == "sub37" else {}
        for ln in lines:
            b, n = ln.slot
            if synth == "take5":
                cur = Y.t5_read(dev, b, n)
                if cur is None:
                    ln.action, ln.reason = "blocked", "the Take 5 didn't answer (check GLOBAL 21 MIDI SysEx is On)"
                    continue
                ln.now = Y.t5_name(cur)
                if Y.t5_payload(cur) == Y.t5_payload(ln.data):
                    ln.action = "ok"
                    continue
            else:
                ln.now = occ.get((b, n), "")
                if not ln.now:
                    ln.action, ln.reason = "blocked", ("the Patch Manager hasn't read this Sub 37 slot — read the Sub 37 "
                                                       "there first (ALL PRESETS)")
                    continue
                if ln.sound.get("hash") == Y.sha(ln.data) and S.id_in(ln.now) == card.sid:
                    ln.action = "ok"
                    continue
            if not _free_name(ln.now, card.sid):
                ln.action, ln.reason = "blocked", f"{ln.place} holds {ln.now}, a sound of yours"
    return plan


def apply(plan: Plan, card, progress=None) -> Plan:
    """Write every 'write' line. A Take 5 line that doesn't read back the same puts the old program back."""
    stamp = time.strftime("%Y-%m-%d %H%M")
    todo = plan.todo
    for i, ln in enumerate(todo):
        if progress:
            progress(i, len(todo), ln.label)
        dev = plan.devices.get(ln.synth)
        b, n = ln.slot
        try:
            if ln.synth == "take5":
                old = Y.t5_read(dev, b, n)
                if old is None:
                    raise PrepareError("the Take 5 stopped answering")
                if not _free_name(Y.t5_name(old), card.sid):
                    raise PrepareError(f"{ln.place} now holds {Y.t5_name(old)}; left alone")
                _backup(card, stamp, f"Take 5 {ln.place} {Y.t5_name(old) or 'blank'}.syx", old)
                ok, _back = Y.t5_write(dev, ln.data, b, n)
                if not ok:
                    dev.send(old)
                    raise PrepareError("the copy read back from the Take 5 didn't match; the old program was put back")
                ln.result = "written and checked"
            else:
                Y.s37_write(dev, ln.data, b, n)
                ln.result = "sent — the Sub 37's screen should show " + ln.name
            ln.sound["hash"] = Y.sha(ln.data)
            ln.sound["written"] = time.strftime("%Y-%m-%dT%H:%M")
            ln.sound["name"] = ln.name
        except Exception as e:  # noqa: BLE001
            ln.result = f"failed: {e}"
    card.save()
    return plan


def _backup(card, stamp: str, name: str, data: bytes):
    d = os.path.join(card.folder, "Backups", stamp)
    os.makedirs(d, exist_ok=True)
    safe = "".join(c for c in name if c not in '<>:"/\\|?*')
    with open(os.path.join(d, safe), "wb") as f:
        f.write(data)
