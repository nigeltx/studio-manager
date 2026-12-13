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


@pytest.mark.parametrize("ext", [".xtd", ".xpm"])
def test_every_voice_on_bank_a_and_extras_from_52(tmp_path, ext):
    path = mpc_program(str(tmp_path / f"Kit{ext}"), "Kit", KIT)
    plan = drums3.KitPlan(path)
    assert plan.ok, plan.problem
    note = lambda pad: plan.notes[pad - 1]
    assert note(1) == 36                      # kick
    assert note(3) == 37                      # snare
    assert note(6) == 38 and note(7) == 39    # hats
    assert note(4) == 40 and note(5) == 41    # rim, clap
    assert note(14) == 42 and note(13) == 43  # ride, crash
    assert note(8) == 44                      # shaker
    assert (note(10), note(11), note(12)) == (45, 46, 47)   # toms low, mid, high
    assert note(9) == 48                      # perc -> Perc/FX 1
    # rumble (pad 2), vocal (pad 15) and the ghost snare (pad 17) are extras, in pad order
    assert (note(2), note(15), note(17)) == (52, 53, 54)
    # Perc/FX 2-4 have no sound: parked on empty pads, so their rows are silent
    assert set(plan.missing) == {"perc2", "perc3", "perc4"}
    for v in plan.missing:
        assert plan.pads.get(plan.notes.index(drums3.NOTES[v]) + 1, "") == ""
    assert sorted(plan.notes) == list(range(128))


@pytest.mark.parametrize("ext", [".xtd", ".xpm"])
def test_write_changes_only_the_map(tmp_path, ext):
    src = mpc_program(str(tmp_path / f"Kit{ext}"), "Kit", KIT)
    before = open(src, "rb").read()
    plan = drums3.KitPlan(src)
    out = plan.write(str(tmp_path / "out" / f"Kit{ext}"))
    assert open(src, "rb").read() == before            # the source is untouched
    assert mpcnorm.current_notes(out) == plan.notes
    assert mpcnorm.pads_of(out) == mpcnorm.pads_of(src)


def test_a_kit_with_no_kick_is_refused(tmp_path):
    path = mpc_program(str(tmp_path / "K.xtd"), "K", {1: "Snare A.wav", 2: "Closed Hat.wav"})
    plan = drums3.KitPlan(path)
    assert not plan.ok and "kick" in plan.problem


def test_deluge_kit_rows():
    xml = open(os.path.join(ROOT, "tests", "data", "kits", "Mpc.XML"), encoding="utf-8").read()
    new = drums3.deluge_kit(xml)
    import re
    rows = re.findall(r'<midiOutput\s+name="([^"]*)" channel="(\d+)" note="(\d+)"', new)
    assert [int(n) for _n, _c, n in rows] == list(range(36, 52))
    assert all(c == "9" for _n, c, _x in rows)
    assert rows[0][0] == "Kick" and rows[12][0] == "Perc/FX 1"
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
    for v in ("kick2", "vocal", "trig"):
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
    # DRUMS-2 rows kick 0, snare 2, clap 4, chat 5, shaker 7, tomm 10 -> DRUMS-3 rows 0, 1, 5, 2, 8, 10
    assert sorted({n[2] for n in p.notes}) == [0, 2, 4, 5, 7, 10]
    assert got == [0, 1, 2, 5, 8, 10] and left == {}
    assert sum(len(re.findall("..", h)) for h in []) == 0
