"""Shared builders for the Kits tests.

A real program file, not a stub. `mpcrename.plan` reads the name INSIDE each program (1.42), so a test
that writes `b"program"` and calls it a kit tests nothing but the error path — the same trap as 1.34.2's
`seps_for`, where every test handed the code its answer and the one real run failed. These write the
three containers Nigel actually has.
"""
from __future__ import annotations

import gzip
import json
import os

import pytest

from sm.samples.library import typereg

XTD_HEAD = "ACVS\n0.1.0.992\nSerialisableTrackData\njson\nWindows\n"
XPM_HEAD = "ACVS\n3.10.1.12\nSerialisableProgramData\njson\nLinux\n"


@pytest.fixture(autouse=True)
def _builtin_sample_types():
    """The built-in sample types, so a kits test never depends on Nigel's own edited list — nor on whichever
    other test file happened to run first. `mpcnorm.classify` reads this registry, and it is module-level
    mutable state."""
    typereg.apply(None)


def pads(**voices) -> dict:
    """Pad number -> sample name, from voice=pad pairs: `pads(kick=1, snare=2)`."""
    return {pad: f"{voice} one.wav" for voice, pad in voices.items()}


def mpc_program(path: str, inside: str, on_pads: dict | None = None, chromatic: bool = True) -> str:
    """A drum program at `path`, carrying `inside` as its own name. The container follows the extension:
    gzipped `SerialisableTrackData` for `.xtd` (two names, the track's and the program's, as all of Akai's
    have), gzipped `SerialisableProgramData` for a `.xpm` the MPC saved, plain XML for an older `.xpm`.
    """
    on_pads = on_pads or pads(kick=1, snare=2, chat=3, clap=5)
    notes = {f"value{i}": (i + 36) % 128 if chromatic else 0 for i in range(128)}
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xtd":
        prog = {"version": 2, "name": inside, "type": 0,
                "drum": {"instruments": [{"layersv": [{"sampleName": on_pads.get(i + 1, "")}]}
                                         for i in range(128)]},
                "padNoteMap": {"noteForPad": notes},
                "level": 0.49900054931640625}
        body = {"data": {"version": 1, "name": inside, "samples": [], "program": prog,
                         # Akai names the track's arrangement clip after the kit as well. It is a THIRD
                         # `"name"` holding the same string and it must NOT be renamed — 1.42.0 renamed it
                         # and the write was refused on 118-plus of Nigel's kits.
                         "arrangementClipMap": [{"key": 0, "value": {"name": inside, "launch": 0,
                                                                     "loop": True, "colour": 0}}]}}
        with gzip.GzipFile(path, "wb", mtime=0) as fh:
            fh.write((XTD_HEAD + json.dumps(body)).encode())
        return path
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<MPCVObject><Program>'
                 f"<ProgramName>{inside}</ProgramName>"
                 "<PadNoteMap>" + "".join(
                     f'<PadNote number="{i+1}"><Note>{(i+36) % 128}</Note></PadNote>' for i in range(128))
                 + "</PadNoteMap><Instruments>" + "".join(
                     f'<Instrument number="{i+1}"><SampleName>{on_pads.get(i+1, "")}</SampleName>'
                     f"</Instrument>" for i in range(128))
                 + "</Instruments></Program></MPCVObject>")
    return path
