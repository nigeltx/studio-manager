"""Randomize (1.11): a Sub 37 patch made on the spot, into the edit buffer and nowhere else.

The point of these is the two things a randomizer has to get right. It must never make a patch that cannot be
built, and it must never make silence — most of a subtractive synth's parameter space is the filter shut or the
oscillators at zero, so uniform dice would give a dud most times.
"""
from __future__ import annotations

import json
import os

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from sm.patches.library import sub37 as S
from sm.patches.library import sub37random as R
from sm.patches.library import sub37send as W
from sm.patches.library.formats import S37_BUFFER, S37_PRESET, split_sysex
from sm.patches.library.sub37_params import PARAMS
from sm.patches.ui.sub37_ui import RandomDialog

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL = 16383


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def presets():
    with open(os.path.join(HERE, "data", "sub37_presets.syx"), "rb") as fh:
        return split_sysex(fh.read())


class FakeDev:
    def __init__(self, playing):
        self.buffer = S.data_of(playing)
        self.presets = {}

    def send(self, msg):
        m = bytes(msg)
        if len(m) == 756 and m[3] == S37_PRESET:
            self.presets[(m[5] << 7) | m[6]] = S.data_of(m)
        elif len(m) == 756 and m[3] == S37_BUFFER:
            self.buffer = S.data_of(m)

    def request(self, msg, test, timeout=2.0):
        return S.message(self.buffer, S37_BUFFER) if bytes(msg) == W.REQ_BUFFER else None


class FakeSession:
    def __init__(self, dev=None):
        self.dev = dev

    def device(self, synth):
        return self.dev if synth == "sub37" else None


# ---------------------------------------------------------------- the rolls themselves

def test_every_roll_builds_and_sets_only_parameters_that_exist():
    for wild in range(R.WILD_MIN, R.WILD_MAX + 1):
        for seed in range(60):
            r = R.recipe("any", wild, seed=seed)
            assert r.check() == [], (wild, seed, r.check())
            assert r.unknown() == []
            data, left = r.build()
            assert left == [] and len(data) == S.DATA_LEN


def test_no_roll_is_silence():
    """At every setting, at least one oscillator is up and the amp envelope lets the sound through."""
    for wild in range(R.WILD_MIN, R.WILD_MAX + 1):
        for seed in range(60):
            data, _ = R.recipe("any", wild, seed=seed).build()
            assert max(S.get(data, "Osc1 Level"), S.get(data, "Osc2 Level")) >= FULL // 4, (wild, seed)
            assert max(S.get(data, "A EG Decay"), S.get(data, "A EG Sustain")) >= FULL // 20, (wild, seed)


def test_every_value_is_inside_its_own_range():
    for seed in range(40):
        data, _ = R.recipe("any", R.WILD_MAX, seed=seed).build()
        for name, (_kind, _where, top) in PARAMS.items():
            assert 0 <= S.get(data, name) <= top, name


def test_the_same_seed_gives_the_same_patch_and_another_does_not():
    a, b = R.recipe("bass", 3, seed=42), R.recipe("bass", 3, seed=42)
    assert a.values == b.values and a.name == b.name
    assert R.recipe("bass", 3, seed=43).values != a.values


def test_a_roll_remembers_how_it_was_made():
    r = R.recipe("lead", 4, seed=7)
    assert r.raw["random"] == {"kind": "lead", "wild": 4, "seed": 7}
    assert "Seed 7" in r.for_ and "wild 4" in r.for_


def test_the_dial_widens_what_is_reachable():
    def spread(wild, name):
        vals = [S.get(R.recipe("bass", wild, seed=s).build()[0], name) for s in range(80)]
        return max(vals) - min(vals)
    assert spread(1, "Filter Cutoff") < spread(5, "Filter Cutoff")
    assert spread(1, "Filter Resonance") < spread(5, "Filter Resonance")


def test_a_kind_sounds_like_its_kind():
    """A pluck's amp decay is short and a pad's is long — at wild 1, where the shape is held to."""
    pluck = [S.get(R.recipe("pluck", 1, seed=s).build()[0], "A EG Decay") for s in range(40)]
    pad = [S.get(R.recipe("pad", 1, seed=s).build()[0], "A EG Decay") for s in range(40)]
    assert max(pluck) < min(pad)
    attacks = [S.get(R.recipe("pad", 1, seed=s).build()[0], "A EG Attack") for s in range(40)]
    assert min(attacks) > 0                                  # a pad always has some attack


def test_anything_picks_from_every_kind():
    kinds = {R.recipe("any", 3, seed=s).type for s in range(200)}
    assert kinds == set(R.KINDS) - {"any"}


def test_a_roll_has_a_name_of_its_own():
    names = {R.recipe("any", 3, seed=s).name for s in range(60)}
    assert len(names) > 20 and all(n and len(n) <= 20 for n in names)


# ---------------------------------------------------------------- the dialog

def test_randomize_goes_to_the_edit_buffer_and_stores_nothing(app, presets):
    dev = FakeDev(presets[1])
    d = RandomDialog(None, FakeSession(dev))
    d.roll()
    assert dev.presets == {}                                 # nothing stored, ever
    assert S.name_get(dev.buffer) == d.recipe.name
    assert "Nothing has been stored" in d.note.text()
    d.deleteLater()


def test_pressing_again_gives_another_one(app, presets):
    dev = FakeDev(presets[1])
    d = RandomDialog(None, FakeSession(dev))
    d.roll()
    first = d.recipe.values
    d.roll()
    assert d.recipe.values != first and dev.presets == {}
    d.deleteLater()


def test_keep_is_off_until_something_is_rolled(app, presets, tmp_path):
    d = RandomDialog(None, FakeSession(FakeDev(presets[1])), root=str(tmp_path))
    assert not d.keep.isEnabled() and not d.again.isEnabled()
    d.roll()
    assert d.keep.isEnabled() and d.again.isEnabled()
    d.deleteLater()


def test_keeping_one_writes_a_recipe_and_its_preset_into_the_ai_source(app, presets, tmp_path):
    root = str(tmp_path)
    d = RandomDialog(None, FakeSession(FakeDev(presets[1])), root=root, next_id=lambda t: "BS219")
    d.roll()
    d.keep_it()
    folder = os.path.join(root, "Sub 37", "Sources", "AI", "Claude")
    files = sorted(os.listdir(folder))
    assert len(files) == 2 and all(f.startswith("BS219 ") for f in files)
    recipe = json.load(open(os.path.join(folder, [f for f in files if f.endswith(".json")][0]), encoding="utf-8"))
    assert recipe["id"] == "BS219" and recipe["synth"] == "sub37" and recipe["made"]
    with open(os.path.join(folder, [f for f in files if f.endswith(".syx")][0]), "rb") as fh:
        msg = fh.read()
    assert len(msg) == 756 and S.checksum_ok(msg)
    assert S.name_get(S.data_of(msg)) == recipe["name"]
    assert not d.keep.isEnabled()                            # kept once, not twice by accident
    d.deleteLater()


def test_a_kept_roll_can_be_built_again_from_its_recipe(app, presets, tmp_path):
    root = str(tmp_path)
    d = RandomDialog(None, FakeSession(FakeDev(presets[1])), root=root, next_id=lambda t: "BS219")
    d.roll()
    was, _ = d.recipe.preset()
    d.keep_it()
    folder = os.path.join(root, "Sub 37", "Sources", "AI", "Claude")
    path = os.path.join(folder, [f for f in os.listdir(folder) if f.endswith(".json")][0])
    again, left = S.read_recipe(path).preset()
    assert left == [] and S.data_of(again) == S.data_of(was)
    d.deleteLater()


def test_a_synth_that_is_not_there_is_said_so(app, monkeypatch):
    d = RandomDialog(None, FakeSession(None))
    seen = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: seen.append(a)))
    d.roll()
    assert seen and d.recipe is None
    d.deleteLater()


def test_the_dialog_looks_right(app, presets, tmp_path):
    d = RandomDialog(None, FakeSession(FakeDev(presets[1])), root=str(tmp_path))
    d.resize(620, 620)
    d.roll()
    d.show()
    app.processEvents()
    out = tmp_path / "randomize.png"
    assert d.grab().save(str(out)) and out.stat().st_size > 3000
    d.deleteLater()
