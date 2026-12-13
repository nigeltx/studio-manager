"""DRUMS-3 batch job, run OUTSIDE the app (Nigel's choice, 12 Dec 2026).

The kit conversion itself lives in the app since 1.57 - `sm.kits.library.mpcmove` - so the batch job and the
Kits window move pads with the same code. This module adds the two things the app does not do in bulk:

  * `deluge_kit` - the Deluge's MPC kit rebuilt as sixteen DRUMS-3 MIDI rows, notes 36-51, channel 10
  * `pattern_xml` - a library pattern exported as the Deluge pattern file in DRUMS-3 rows

Approved by ear on 12 Dec 2026: the four D3 test kits, Mpc D3 on the Deluge and IM02/IB01/WE01 DR D3.
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from sm.kits.library import mpcmove                 # noqa: E402
from sm.kits.library.mpcmove import (               # noqa: E402,F401  the names the batch and its tests use
    NAME, BASE, FIRST_EXTRA, LAYOUT, VOICES, NOTES, LABELS, DROPPED, PERC_FX, MovePlan, akai_type_word,
    bank_b, chromatic, classify3, is_drums3_layout, pad_name)
from sm.patterns import model, standards            # noqa: E402


def register() -> None:
    """DRUMS-3 is built in since 1.57; this only makes sure the pattern model has rebuilt its tables."""
    model.STANDARDS.setdefault(NAME, standards.BUILT_IN[NAME])
    model.rebuild_from_standards()


# ------------------------------------------------------------------ the Deluge's MPC kit
_MIDI_ROW = re.compile(r"\t\t<midiOutput\b.*?</midiOutput>\n", re.S)
_SOURCES = re.compile(r"(<soundSources>\n)(.*?)(\t</soundSources>)", re.S)


def deluge_kit(xml: str, channel: int = 9) -> str:
    """The Deluge kit with its rows replaced by the DRUMS-3 MIDI rows: kick 36 at the bottom up to Perc/FX 4 on 51,
    then Kick 2 on 52 - the rumble, played on the second kick on pad B01 (1.57.1).

    Built from a MIDI row the kit already has, so every setting the firmware wrote is kept; only the row's
    name, channel and note change. `channel` counts from 0 (9 is MIDI channel 10, the MPC).
    """
    rows = _MIDI_ROW.findall(xml)
    if not rows:
        raise ValueError("the kit has no MIDI row to copy")
    proto = rows[0]
    out = []
    names = {**LABELS, mpcmove.RUMBLE: "Kick 2"}
    for v, note in sorted(mpcmove.SEND_NOTES.items(), key=lambda kv: kv[1]):
        row = re.sub(r'name="[^"]*"', f'name="{names[v]}"', proto, count=1)
        row = re.sub(r'channel="\d+"', f'channel="{channel}"', row, count=1)
        row = re.sub(r'note="\d+"', f'note="{note}"', row, count=1)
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

