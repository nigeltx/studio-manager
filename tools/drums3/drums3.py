"""DRUMS-3: the standard, and the three conversions the test stage needs.

Decided with Nigel on 12 Dec 2026 (claude.ai Music Studio project, claude/drums-3-migration-brief.md).
DRUMS-3 puts every voice on bank A: row = pad = note - 35, so the kick is pad A01 / note 36 and the
sixteenth voice is pad A16 / note 51. Extras a kit carries go on 52, 53, ... in the kit's own pad order.

This is the batch job that runs OUTSIDE the app. It reuses the app's own reading, classifying and surgical
writing (`sm.kits.library.mpcnorm`), so a DRUMS-3 kit gets exactly the checks a normalized kit gets: the
map must read back as planned, must be a bijection over 0-127, and nothing outside the map may change.

Nothing here writes over an existing file. Every writer takes a destination.
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from sm.kits.library import mpcnorm            # noqa: E402
from sm.patterns import model, standards       # noqa: E402

NAME = "DRUMS-3"
BASE = 36                       # note of pad A01 and of Deluge kit row 0 (the bottom row)
FIRST_EXTRA = 52                # pad B01's note on a chromatic map

# (voice, label, the DRUMS-2 voice it comes from). Order IS the layout: index i is pad A(i+1), note 36+i.
LAYOUT = [
    ("kick", "Kick", "kick"),
    ("snare", "Snare", "snare"),
    ("chat", "Closed hat", "chat"),
    ("ohat", "Open hat", "ohat"),
    ("rim", "Rim", "rim"),
    ("clap", "Clap", "clap"),
    ("ride", "Ride", "ride"),
    ("crash", "Crash", "crash"),
    ("shaker", "Shaker", "shaker"),
    ("toml", "Tom 1 (low)", "toml"),
    ("tomm", "Tom 2 (mid)", "tomm"),
    ("tomh", "Tom 3 (high)", "tomh"),
    ("perc", "Perc/FX 1", "perc"),
    ("perc2", "Perc/FX 2", ""),
    ("perc3", "Perc/FX 3", ""),
    ("perc4", "Perc/FX 4", ""),
]
VOICES = [v for v, _l, _f in LAYOUT]
NOTES = {v: BASE + i for i, v in enumerate(VOICES)}
LABELS = {v: label for v, label, _f in LAYOUT}
DROPPED = {"kick2": "Kick 2 / rumble is not in DRUMS-3",
           "vocal": "Vocal is not in DRUMS-3",
           "click": "DRUMS-3 has no kick click",
           "trig": "TRIG left with the Syntakt"}

STANDARD = {
    "kind": "notes", "device": "Akai MPC bank A, kit converted to DRUMS-3", "positions": 128,
    "base": BASE, "written_in": False,
    "about": "Sixteen voices on pads A01-A16 (notes 36-51, chromatic from C1); a kit's extras from 52.",
    "places": dict(NOTES),
    "cant": dict(DROPPED),
}


def register() -> None:
    """Put DRUMS-3 into the app's registry for this process only (nothing is saved)."""
    if "perc4" not in standards.VOICE_LABELS:
        standards.VOICES.append(("perc4", "Perc / FX 4"))
        standards.VOICE_LABELS["perc4"] = "Perc / FX 4"
        standards.VOICE_ORDER.append("perc4")
    standards.BUILT_IN[NAME] = STANDARD
    model.STANDARDS[NAME] = STANDARD
    model.rebuild_from_standards()


# ------------------------------------------------------------------ MPC kits
def plan_notes(by_voice: dict[str, int], pads: dict[int, str]) -> tuple[list[int], list[str], list[int]]:
    """(128 new notes indexed by pad-1, voices parked silent, extra pads in the order they were numbered).

    1. each DRUMS-3 voice the kit has: its pad answers 36 + its position
    2. every other pad that holds a sample (a rumble, a vocal, a second snare...): 52, 53, ... in pad order
    3. a voice the kit has not got: its note parked on the highest empty pad, so its row is silent
    4. everything left: the unused numbers, in order, so the map stays a bijection
    """
    want: dict[int, int] = {}
    for voice, pad in by_voice.items():
        if voice in NOTES:
            want[pad] = NOTES[voice]
    extras = [p for p in sorted(pads) if pads[p] and p not in want]
    room = list(range(FIRST_EXTRA, 128)) + list(range(BASE - 1, -1, -1))   # above 51 first, then below 36
    if len(extras) > len(room):
        raise ValueError("more extra pads than free notes")
    for pad, note in zip(extras, room):
        want[pad] = note
    missing = [v for v in VOICES if v not in by_voice]
    empty = [p for p in range(128, 0, -1) if p not in pads and p not in want]
    if len(empty) < len(missing):
        raise ValueError("not enough empty pads to park the missing voices")
    for voice, pad in zip(missing, empty):
        want[pad] = NOTES[voice]
    spare = sorted(set(range(128)) - set(want.values()))
    out = [want[p] if p in want else spare.pop(0) for p in range(1, 129)]
    if sorted(out) != list(range(128)):
        raise ValueError("the new note map is not a bijection over 0-127")
    return out, missing, extras


class KitPlan(mpcnorm.Plan):
    """mpcnorm.Plan with the DRUMS-3 map. `write` (and all its checks) is inherited unchanged."""

    def __init__(self, path: str, pack: str = "", pack_id: str = "", genre: str = ""):
        self.extras: list[int] = []
        super().__init__(path, pack, pack_id, genre)
        if self.problem or not self.pads:
            return
        try:
            self.notes, self.missing, self.extras = plan_notes(self.by_voice, self.pads)
        except ValueError as e:
            self.problem = str(e)
            self.notes = []

    def report(self) -> list[str]:
        """One line per pad worth reading: where each voice and extra now answers."""
        if self.problem:
            return [f"  REFUSED: {self.problem}"]
        lines = []
        for v in VOICES:
            pad = self.by_voice.get(v)
            if pad:
                lines.append(f"  {NOTES[v]:3d}  {LABELS[v]:<13} pad {pad_name(pad)}  {self.pads.get(pad, '')}")
            else:
                lines.append(f"  {NOTES[v]:3d}  {LABELS[v]:<13} (silent - kit has none)")
        for pad in self.extras:
            lines.append(f"  {self.notes[pad - 1]:3d}  extra         pad {pad_name(pad)}  {self.pads[pad]}")
        return lines


def pad_name(pad: int) -> str:
    """1 -> A01, 17 -> B01."""
    return "ABCDEFGH"[(pad - 1) // 16] + f"{(pad - 1) % 16 + 1:02d}"


# ------------------------------------------------------------------ the Deluge's MPC kit
_MIDI_ROW = re.compile(r"\t\t<midiOutput\b.*?</midiOutput>\n", re.S)
_SOURCES = re.compile(r"(<soundSources>\n)(.*?)(\t</soundSources>)", re.S)


def deluge_kit(xml: str, channel: int = 9) -> str:
    """The Deluge kit with its rows replaced by the sixteen DRUMS-3 MIDI rows, bottom row = kick = 36.

    Built from a MIDI row the kit already has, so every setting the firmware wrote is kept; only the row's
    name, channel and note change. `channel` counts from 0 (9 is MIDI channel 10, the MPC).
    """
    rows = _MIDI_ROW.findall(xml)
    if not rows:
        raise ValueError("the kit has no MIDI row to copy")
    proto = rows[0]
    out = []
    for v in VOICES:
        row = re.sub(r'name="[^"]*"', f'name="{LABELS[v]}"', proto, count=1)
        row = re.sub(r'channel="\d+"', f'channel="{channel}"', row, count=1)
        row = re.sub(r'note="\d+"', f'note="{NOTES[v]}"', row, count=1)
        out.append(row)
    m = _SOURCES.search(xml)
    if not m:
        raise ValueError("no <soundSources>")
    new = xml[:m.start(2)] + "".join(out) + xml[m.end(2):]
    new = re.sub(r"<selectedDrumIndex>\d+</selectedDrumIndex>", "<selectedDrumIndex>0</selectedDrumIndex>", new)
    return new


# ------------------------------------------------------------------ patterns
def pattern_xml(path: str) -> tuple[str, dict]:
    """(the Deluge pattern file for a .pmpat in DRUMS-3, {voice: why it was dropped})."""
    register()
    p = model.load_pattern(path)
    rows, left = model.translated_rows(p, NAME)
    return model.deluge_xml(p, NAME), left
