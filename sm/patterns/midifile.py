"""Read a Standard MIDI file into one pattern (spec 6.5): notes and velocity only. Channel 10 notes that a General
MIDI drum map knows become a kit pattern in DRUMS-3 rows (the library's own, 1.58); anything else is melodic."""
from __future__ import annotations

import os

from sm.patterns import model as m
from sm.patterns import standards

# 1.50: General MIDI left the registry (Nigel: *get rid of gm, i'm never going to use it*), so the note map
# lives in `standards.GM_ACCEPTS`. It is still needed here whatever the registry holds: GM note numbers are
# what the drum notes in any MIDI file MEAN, not a device that was chosen. Reading it off the registry with a
# `.get("GM1", {})` default is what would have made retiring GM1 empty this table in silence.
GM_ROWS: dict = dict(standards.GM_ACCEPTS)   # 1.50: frozen in standards.py, not read off a registry entry
MAX_BARS = 8


def read_midi(path: str) -> m.Pattern:
    import mido
    mf = mido.MidiFile(path)
    tpb = mf.ticks_per_beat or 96
    on: dict = {}
    notes = []
    drums = True
    for track in mf.tracks:
        t = 0
        for msg in track:
            t += msg.time
            if msg.type == "note_on" and msg.velocity > 0:
                on[(msg.channel, msg.note)] = (t, msg.velocity)
            elif msg.type in ("note_off", "note_on"):
                start = on.pop((msg.channel, msg.note), None)
                if start is None:
                    continue
                t0, vel = start
                if msg.channel != 9 or msg.note not in GM_ROWS:
                    drums = False
                notes.append((msg.channel, msg.note, t0, t, vel))
    if not notes:
        raise ValueError("no notes in this MIDI file")
    scale = m.STEP * 4 / tpb                  # to 96 ticks per beat
    end = max(n[3] for n in notes) * scale
    bars = max(1, min(MAX_BARS, -(-int(end) // m.BAR)))
    width = bars * m.BAR
    out = []
    for ch, note, t0, t1, vel in notes:
        a = int(round(t0 * scale))
        if a >= width:
            continue
        b = min(width, max(a + 1, int(round(t1 * scale))))
        if drums:
            # the GM note's voice, then where that voice sits in the standard the library is written in
            voice = GM_ROWS[note]
            # `row_for`, not `place`: DRUMS-3 places a voice on a NOTE (36 up), and the pattern wants the row
            at = m.standards.row_for(m.STANDARDS[m.DEFAULT_LAYOUT], voice)
            key = at if at is not None else m.rows(m.DEFAULT_LAYOUT).index("perc")
        else:
            key = note
        out.append((a, b - a, key, max(1, min(127, vel)), 100, 0, 0))
    root = 0 if drums else min(n[2] for n in out)
    name = os.path.splitext(os.path.basename(path))[0]
    return m.Pattern(pid="", name=name, kind="kit" if drums else "melodic", bars=bars, notes=sorted(out), root=root,
                     source="imported", layout=m.DEFAULT_LAYOUT if drums else "")
