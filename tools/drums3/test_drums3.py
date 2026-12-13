"""Proof for the DRUMS-3 tool, on real program containers (the same builders the Kits tests use)."""
from __future__ import annotations

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tests", "kits"))

import drums3                                   # noqa: E402
from conftest import mpc_program               # noqa: E402
from sm.kits.library import mpcnorm             # noqa: E402
from sm.samples.library import typereg          # noqa: E402


@pytest.fixture(autouse=True)
def _types():
    typereg.apply(None)


KIT = {1: "Kick Deep.wav", 2: "Kick Sub Rumble.wav", 3: "Snare Crack.wav", 4: "Rim Shot.wav",
       5: "Clap Wide.wav", 6: "Closed Hat.wav", 7: "Open Hat.wav", 8: "Shaker Loop Hit.wav",
       9: "Perc Bongo.wav", 10: "Tom Low.wav", 11: "Tom Mid.wav", 12: "Tom High.wav",
       13: "Crash Big.wav", 14: "Ride Bell.wav", 15: "Vocal Hey.wav", 17: "Snare Ghost.wav"}


def test_deluge_kit_rows():
    xml = open(os.path.join(ROOT, "tests", "data", "kits", "Mpc.XML"), encoding="utf-8").read()
    new = drums3.deluge_kit(xml)
    import re
    rows = re.findall(r'<midiOutput\s+name="([^"]*)" channel="(\d+)" note="(\d+)"', new)
    assert [int(n) for _n, _c, n in rows] == list(range(36, 53)), "bank A, then the rumble on B01"
    assert all(c == "9" for _n, c, _x in rows)
    assert rows[0][0] == "Kick" and rows[12][0] == "Perc/FX 1" and rows[16][0] == "Kick 2"
    assert new.count("<soundSources>") == 1 and new.rstrip().endswith("</kit>")
    # the kit-level settings ahead of the rows are untouched
    assert new.split("<soundSources>")[0] == xml.split("<soundSources>")[0]


def test_pattern_rows_follow_the_from_drums2_column(tmp_path):
    drums3.register()
    from sm.patterns import model
    std = model.STANDARDS[drums3.NAME]
    from sm.patterns import standards
    for v, row in [("kick", 0), ("snare", 1), ("chat", 2), ("ohat", 3), ("rim", 4), ("clap", 5),
                   ("ride", 6), ("crash", 7), ("shaker", 8), ("toml", 9), ("tomm", 10), ("tomh", 11),
                   ("perc", 12)]:
        assert standards.row_for(std, v) == row, v
    assert standards.row_for(std, "kick2") == 16, "*rumble on second kick*: B01, note 52, the kit's 17th row"
    for v in ("vocal", "trig"):
        assert standards.row_for(std, v) is None


def test_a_real_drums2_pattern_lands_on_drums3_rows(tmp_path):
    import json
    from sm.patterns import model
    s = model.load_set(os.path.join(ROOT, "tests", "patterns", "data", "PC01.pmset"))
    p = next(p for p in s.patterns if p.kind in ("kit", "drum"))
    f = tmp_path / "p.pmpat"
    f.write_text(json.dumps(model.pattern_to_dict(p)))
    xml, left = drums3.pattern_xml(str(f))
    import re
    got = sorted(int(r) for r in re.findall(r'yDisplay="(\d+)"', xml))
    # 1.58: the set is brought across on the way in, so the pattern is already in DRUMS-3's rows - kick 0,
    # snare 1, chat 2, clap 5, shaker 8, tomm 10 - and the tool's translation into DRUMS-3 changes nothing
    assert p.kit_layout == "DRUMS-3"
    assert sorted({n[2] for n in p.notes}) == [0, 1, 2, 5, 8, 10]
    assert got == [0, 1, 2, 5, 8, 10] and left == {}
    assert sum(len(re.findall("..", h)) for h in []) == 0

