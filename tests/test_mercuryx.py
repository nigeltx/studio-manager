"""The Mercury X (1.72, spec 35): its preset bytes, reading it over USB, and filing what comes back.

SEEN is what Meris's own editor showed for Nigel's presets on 23 Dec 2026, beside the bytes the pedal sent for them:
every scale in sm/effects/mercuryx.py is held to it. The presets themselves are Meris's and this repository is
public, so no whole preset is kept here — the tests build their own bytes from these values. The full 99 are in
the bench folder on Drive."""
from __future__ import annotations

import json
import os
import re
import struct

import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QMessageBox

from sm.effects import devices as DV
from sm.effects import library as L
from sm.effects import mercuryx as M
from tests.conftest import pump_until

REV = {n: i * 16 for i, n in enumerate(M.STRUCTURES)}
# (bytes to set, control, what the screen said). The structure or type byte comes first where one is needed.
SEEN = [
    ({98: 96}, "Mix", "75%"), ({99: 64}, "Dry trim", "0%"), ({100: 64}, "Wet trim", "0%"),
    ({43: 93}, "Predelay · Feedback", "72.7%"), ({43: 82}, "Predelay · Feedback", "64.1%"),
    ({44: 85}, "Predelay · Cross feedback", "66.4%"), ({44: 58}, "Predelay · Cross feedback", "45.3%"),
    ({49: 18}, "Predelay · Modulation", "14.1%"), ({49: 90}, "Predelay · Modulation", "70.3%"),
    ({50: 0}, "Predelay · Damping", "Stock"), ({50: 33}, "Predelay · Damping", "25.8%"),
    ({50: 127}, "Predelay · Damping", "100%"), ({42: 28}, "Predelay · Dry blend", "21.9%"),
    ({42: 127}, "Predelay · Dry blend", "100%"),
    ({40: 27}, "Predelay · Structure", "Standard"), ({40: 92}, "Predelay · Structure", "Reverse"),
    ({40: 98}, "Predelay · Structure", "Reverse"),
    ({48: 0}, "Predelay · Type", "Digital"), ({48: 70}, "Predelay · Type", "BBD"),
    ({48: 83}, "Predelay · Type", "BBD"), ({48: 89}, "Predelay · Type", "Magnetic"),
    ({48: 116}, "Predelay · Type", "Magnetic"),
    ({47: 64}, "Predelay · Half speed", "On"), ({47: 113}, "Predelay · Half speed", "On"),
    ({47: 0}, "Predelay · Half speed", "Off"),
    ({45: 0}, "Predelay · Left division", "Off"), ({45: 8}, "Predelay · Left division", "Whole"),
    ({45: 46}, "Predelay · Left division", "Quarter"), ({45: 91}, "Predelay · Left division", "16th"),
    ({46: 24}, "Predelay · Right division", "Half"), ({46: 54}, "Predelay · Right division", "Triplet quarter"),
    ({46: 63}, "Predelay · Right division", "Dotted 8th"),
    ({53: 40}, "Predelay · MIDI clock", "Use global"),
    # the reverb
    ({55: 58}, "Reverb · Structure", "78 Room"), ({55: 105}, "Reverb · Structure", "Prism"),
    ({55: 11, 56: 95}, "Reverb · Mercury7 · Decay", "74.2%"), ({55: 22, 56: 72}, "Reverb · Mercury7 · Decay", "56.3%"),
    ({55: 11, 57: 64}, "Reverb · Mercury7 · Lo freq", "50%"), ({55: 22, 58: 89}, "Reverb · Mercury7 · Hi freq", "69.5%"),
    *[({55: 11, 60: b}, "Reverb · Mercury7 · Mod speed", v) for b, v in
      ((21, "1 Hz"), (30, "1.5 Hz"), (17, "0.8 Hz"), (11, "0.5 Hz"), (10, "0.5 Hz"))],
    ({55: 11, 59: 12}, "Reverb · Mercury7 · Mod depth", "9.4%"), ({55: 22, 59: 40}, "Reverb · Mercury7 · Mod depth", "31.3%"),
    ({55: 11, 61: 0}, "Reverb · Mercury7 · Pitch", "Off"), ({55: 27, 61: 44}, "Reverb · Mercury7 · Pitch", "Pitch down"),
    ({55: 11, 61: 127}, "Reverb · Mercury7 · Pitch", "Oct up"),
    ({55: 11, 62: 88}, "Reverb · Mercury7 · Pitch mix", "68.8%"), ({55: 22, 63: 79}, "Reverb · Mercury7 · Diffusion", "61.7%"),
    ({55: 44, 56: 32}, "Reverb · Spring · Dwell", "25%"), ({55: 44, 57: 73}, "Reverb · Spring · Lo freq", "57%"),
    ({55: 44, 58: 88}, "Reverb · Spring · Hi freq", "68.8%"),
    ({55: 58, 56: 89}, "Reverb · 78 · Mids", "69.5%"), ({55: 82, 56: 19}, "Reverb · 78 · Mids", "14.8%"),
    ({55: 58, 57: 64}, "Reverb · 78 · Bass", "50%"), ({55: 58, 58: 51}, "Reverb · 78 · Treble", "39.8%"),
    ({55: 58, 59: 51}, "Reverb · 78 · Cross", "274.1 Hz"), ({55: 82, 59: 80}, "Reverb · 78 · Cross", "674.6 Hz"),
    ({55: 90, 59: 127}, "Reverb · 78 · Cross", "1700 Hz"),
    ({55: 58, 60: 0}, "Reverb · 78 · Tank mod", "Low"), ({55: 82, 60: 22}, "Reverb · 78 · Tank mod", "Low"),
    ({55: 90, 60: 57}, "Reverb · 78 · Tank mod", "Medium"),
    ({55: 82, 61: 85}, "Reverb · 78 · Diffusion", "Medium"), ({55: 58, 61: 127}, "Reverb · 78 · Diffusion", "High"),
    ({55: 105, 57: 103}, "Reverb · Prism · Size", "80.5%"), ({55: 108, 58: 88}, "Reverb · Prism · Dispersion", "68.8%"),
    *[({55: 105, 59: b}, "Reverb · Prism · Distance", v) for b, v in
      ((9, "4.9 m"), (36, "19.4 m"), (19, "10.3 m"), (86, "46.5 m"), (127, "68.6 m"))],
    ({55: 105, 63: 0}, "Reverb · Prism · Lo cut", "0 Hz"), ({55: 105, 63: 35}, "Reverb · Prism · Lo cut", "469 Hz"),
    ({55: 104, 65: 105}, "Reverb · Prism · Highs", "13911 Hz"), ({55: 105, 65: 127}, "Reverb · Prism · Highs", "24000 Hz"),
    *[({55: 105, 60: b}, "Reverb · Prism · Mod speed", v) for b, v in
      ((25, "0.388 Hz"), (32, "0.635 Hz"), (33, "0.675 Hz"), (70, "3.038 Hz"))],
    ({55: 108, 62: 101}, "Reverb · Prism · Mod depth", "78.9%"),
    *[({55: 105, 61: b}, "Reverb · Prism · Mod phase", v) for b, v in
      ((80, "45°"), (86, "61.9°"), (87, "64.7°"), (96, "90°"))],
    ({55: 127, 57: 94}, "Reverb · Gravity · Tilt EQ", "46.9%"), ({55: 127, 57: 19}, "Reverb · Gravity · Tilt EQ", "-70.3%"),
    *[({55: 127, 58: b}, "Reverb · Gravity · Mod speed", v) for b, v in
      ((20, "0.039 Hz"), (96, "4.319 Hz"), (113, "7.044 Hz"))],
    ({55: 127, 59: 15}, "Reverb · Gravity · Mod depth", "11.7%"), ({55: 127, 60: 125}, "Reverb · Gravity · Mod feedback", "97.7%"),
    ({55: 127, 61: 86}, "Reverb · Gravity · Gain", "67.2%"),
    ({64: 101}, "Reverb · Predelay blend", "78.9%"),
    *[({68: b}, "Reverb · Gate attack", v) for b, v in ((0, "Off"), (9, "20 ms"), (39, "48 ms"), (127, "1000 ms"))],
    *[({66: b}, "Reverb · Gate hold", v) for b, v in
      ((0, "Off"), (33, "267 ms"), (47, "376 ms"), (106, "836 ms"), (126, "992 ms"))],
    *[({67: b}, "Reverb · Gate decay", v) for b, v in
      ((0, "Off"), (24, "205 ms"), (30, "251 ms"), (81, "645 ms"), (108, "853 ms"))],
    # dynamics
    *[({0: 21, 2: b}, "Dynamics · Threshold", v) for b, v in
      ((127, "0 dB"), (111, "-8.2 dB"), (87, "-20.5 dB"), (72, "-28.1 dB"), (35, "-47.1 dB"))],
    ({0: 85, 2: 69}, "Dynamics · Threshold", "-29.7 dB"), ({0: 103, 2: 65}, "Dynamics · Threshold", "-31.7 dB"),
    *[({0: 21, 3: b}, "Dynamics · Ratio", v) for b, v in
      ((0, "1:1"), (7, "3:1"), (16, "6:1"), (31, "11:1"), (37, "12:1"))],
    *[({0: 21, 4: b}, "Dynamics · Gain", v) for b, v in
      ((0, "0 dB"), (30, "4.7 dB"), (58, "9.1 dB"), (61, "9.6 dB"), (127, "20 dB"))],
    ({0: 103, 4: 6}, "Dynamics · Gain", "0.9 dB"), ({0: 87, 4: 16}, "Dynamics · Gain", "2.5 dB"),
    ({0: 21, 5: 0}, "Dynamics · Attack", "Fast"), ({0: 21, 6: 39}, "Dynamics · Release", "Fast"),
    ({0: 21, 6: 86}, "Dynamics · Release", "Slow"), ({0: 21, 7: 127}, "Dynamics · Mix", "100%"),
    ({0: 58, 2: 77}, "Dynamics · Swell · Attack time", "610.2 ms"), ({0: 58, 2: 112}, "Dynamics · Swell · Attack time", "883.1 ms"),
    ({0: 58, 3: 24}, "Dynamics · Swell · Gain", "1.1 dB"), ({0: 58, 3: 44}, "Dynamics · Swell · Gain", "2.1 dB"),
    ({0: 77, 2: 84}, "Dynamics · Diffusion · Density", "65.6%"),
    ({0: 77, 3: 116}, "Dynamics · Diffusion · Low pass", "16704 Hz"), ({0: 77, 3: 127}, "Dynamics · Diffusion · Low pass", "24000 Hz"),
    ({0: 127, 6: 16}, "Dynamics · Freeze · Freeze", "Off"), ({0: 127, 6: 64}, "Dynamics · Freeze · Freeze", "On"),
    ({0: 127, 5: 67}, "Dynamics · Freeze · Gain", "10.6 dB"), ({0: 127, 7: 96}, "Dynamics · Freeze · Mix", "75%"),
    # preamp, filter, pitch, modulate
    ({16: 38, 18: 127}, "Preamp · Volume pedal · Level", "100%"), ({16: 38, 19: 40}, "Preamp · Volume pedal · Balance", "-37.5%"),
    ({16: 61, 18: 32}, "Preamp · Gain", "25%"), ({16: 61, 22: 34}, "Preamp · Level", "26.6%"),
    ({24: 50, 26: 61}, "Filter · Ladder · Frequency", "1680 Hz"), ({24: 37, 26: 53}, "Filter · Ladder · Frequency", "1109 Hz"),
    ({24: 41, 26: 109}, "Filter · Ladder · Frequency", "9491 Hz"), ({24: 47, 26: 127}, "Filter · Ladder · Frequency", "15000 Hz"),
    ({24: 67, 26: 42}, "Filter · State variable · Frequency", "381 Hz"),
    ({24: 86, 26: 84}, "Filter · State variable · Frequency", "2908 Hz"),
    ({24: 125, 26: 69}, "Filter · Parametric · Frequency", "835 Hz"), ({24: 126, 26: 74}, "Filter · Parametric · Frequency", "1021 Hz"),
    *[({24: 50, 27: b}, "Filter · Resonance", v) for b, v in
      ((0, "0.5"), (20, "2"), (37, "3.3"), (41, "3.6"), (44, "3.8"), (57, "4.8"), (127, "10"))],
    ({24: 50, 28: 0}, "Filter · Topology", "Low pass"), ({24: 50, 28: 79}, "Filter · Topology", "Band pass"),
    ({24: 126, 28: 86}, "Filter · Topology", "High pass"), ({24: 37, 29: 36}, "Filter · Spread", "28.1%"),
    ({24: 125, 29: 123}, "Filter · Parametric · Gain", "9.22 dB"), ({24: 126, 29: 117}, "Filter · Parametric · Gain", "8.28 dB"),
    ({8: 42, 10: 0}, "Pitch · Poly chroma · Pitch", "-12 semitones"), ({8: 32, 10: 127}, "Pitch · Poly chroma · Pitch", "+12 semitones"),
    ({8: 96, 10: 101}, "Pitch · Lo-fi · Pitch left", "+7 semitones"), ({8: 96, 11: 27}, "Pitch · Lo-fi · Pitch right", "-7 semitones"),
    ({8: 64, 10: 80}, "Pitch · Micro shift · Pitch left", "12.5 cents"), ({8: 64, 11: 47}, "Pitch · Micro shift · Pitch right", "-13.3 cents"),
    ({8: 89, 10: 87}, "Pitch · Micro shift · Pitch left", "18 cents"), ({8: 42, 12: 44}, "Pitch · Mix", "34.4%"),
    *[({32: 29, 34: b}, "Modulate · 79 Chorus · Speed", v) for b, v in
      ((17, "0.274 Hz"), (30, "0.336 Hz"), (40, "0.439 Hz"), (54, "0.701 Hz"))],
    ({32: 30, 35: 80}, "Modulate · Depth", "62.5%"), ({32: 50, 34: 32}, "Modulate · Vibrato · Speed", "0.729 Hz"),
    ({32: 50, 34: 71}, "Modulate · Vibrato · Speed", "3.194 Hz"),
    ({32: 70, 34: 29}, "Modulate · Vowel mod · Speed", "0.616 Hz"), ({32: 70, 34: 0}, "Modulate · Vowel mod · Speed", "Manual"),
    ({32: 70, 35: 92}, "Modulate · Vowel mod · Vowel A", "Ahh"), ({32: 70, 35: 0}, "Modulate · Vowel mod · Vowel A", "Eah"),
    ({32: 70, 36: 110}, "Modulate · Vowel mod · Vowel B", "Eee"), ({32: 70, 37: 89}, "Modulate · Vowel mod · Resonance", "69.5%"),
    ({32: 70, 38: 64}, "Modulate · Vowel mod · Manual", "50%"),
    ({32: 98, 34: 126}, "Modulate · Tremolo · Speed", "9.8 Hz"), ({32: 98, 34: 101}, "Modulate · Tremolo · Speed", "6.3 Hz"),
    ({32: 98, 34: 32}, "Modulate · Tremolo · Speed", "0.6 Hz"), ({32: 98, 35: 64}, "Modulate · Tremolo · Wave shape", "Square"),
    ({32: 98, 38: 109}, "Modulate · Tremolo · Mix", "85.2%"), ({32: 98}, "Modulate · Tremolo · Voice", "Opto"),
    *[({32: 127, 34 + i: b}, f"Modulate · Hazy · {n}", v) for i, (n, b, v) in enumerate((
        ("Decimate", 61, "47.7%"), ("Warble", 30, "23.4%"), ("Age", 54, "42.2%"), ("Lows", 44, "34.4%"),
        ("Mix", 99, "77.3%"), ("Highs", 84, "65.6%")))],
]


def payload(at=None, name="TEST", ms=20.0) -> bytes:
    p = bytearray(M.DATA_LEN)
    p[99] = p[100] = 64
    for i, b in enumerate(struct.pack("<f", ms)):
        p[193 + 2 * i], p[194 + 2 * i] = b >> 7, b & 0x7F
    p[205:205 + len(name)] = name.encode()
    for i, b in (at or {}).items():
        p[i] = b
    return bytes(p)


@pytest.mark.parametrize("at,key,want", SEEN, ids=[f"{k} {w}" for _, k, w in SEEN])
def test_a_value_reads_as_the_pedals_own_editor_showed_it(at, key, want):
    assert M.decode(payload(at)).get(key) == want


def test_the_exact_predelay_time_is_read_not_the_20_ms_steps():
    for ms, want in ((718.0, "718 ms"), (2414.84, "2415 ms"), (545.45, "545 ms"), (0.0, "0 ms")):
        assert M.decode(payload(ms=ms))["Predelay · Time"] == want


def test_what_was_never_proven_is_left_empty():
    assert "Reverb · Prism · Lo cut" not in M.decode(payload({55: 105, 63: 60}))
    assert "Dynamics · Ratio" not in M.decode(payload({0: 21, 3: 90}))
    d = M.decode(payload({32: 98, 36: 50}))
    assert "Modulate · Tremolo · Voice" not in d and "Modulate · Note division" not in d


def test_only_the_controls_that_apply_are_read():
    d = M.decode(payload({55: 58}))
    assert "Reverb · 78 · Mids" in d and "Reverb · Prism · Size" not in d
    assert d["Dynamics · Type"] == "Off" and "Dynamics · Location" not in d


def test_the_definition_is_valid_and_every_default_is_one_of_its_choices():
    dev = DV.Device(M.definition())
    assert DV.check(dev) == ""
    assert {c["group"] for c in dev.controls} <= set(DV.GROUP_ORDER)
    shown = {c["key"]: c for c in DV.shown(dev, dev.defaults)}
    for k, v in M.STUDIO.items():
        assert k in shown, k                                # a default nobody could see would be a typo
        assert not DV.choices(shown[k]) or v in DV.choices(shown[k]), (k, v)
    assert [k for k in shown if k not in M.STUDIO] == ["Kill dry"]      # everything else in it is stated


def test_nothing_but_a_program_change_and_the_preset_request_is_ever_sent():
    src = open(M.__file__, encoding="utf-8").read()
    assert re.findall(r"PEDAL \+ bytes\(\[(.*?)\]\)", src) == ["0x25, 0xF7"]
    assert {M.request(c)[:4] + M.request(c)[5:] for c in range(1, 17)} == {bytes.fromhex("F000021002 0125F7")}
    assert [M.request(c)[4] for c in range(1, 17)] == list(range(16))          # only the channel ever differs
    assert M.request(1) == bytes.fromhex("F0000210 00 0201 25F7")              # what his pedal answered at the bench
    sends = re.findall(r"\.(?:send|request)\((.*?)[,)]", src)
    assert len(sends) == 2 and any("request(" in s for s in sends) and any("0xC0" in s for s in sends)


# ------------------------------------------------------------------------------------------------ a pretend pedal
class Pretend:
    """Answers as his did: it follows ONE MIDI channel and always hands over the preset that is loaded."""

    def __init__(self, channel=1, start=14, presets=None, answers=True):
        self.channel, self.now, self.answers, self.sent = channel, start, answers, []
        self.presets = presets or {n: payload({98: n}, f"P{n}" if n <= 93 else "BLANK") for n in range(1, 100)}

    def send(self, m):
        self.sent.append(list(m))
        if m[0] == 0xC0 | (self.channel - 1):
            self.now = m[1]

    def request(self, m, test, timeout=2.0):
        self.sent.append(list(m))
        if not self.answers or m[4] != self.channel - 1:    # Meris: the channel byte must be the pedal's own
            return None
        r = bytes(m[:7]) + bytes([0x26, self.now]) + self.presets[self.now] + b"\xf7"
        return r if test(r) else None

    def close(self):
        pass


@pytest.mark.parametrize("ch", (14, 1, 5, 16))
def test_every_preset_is_read_and_the_pedal_is_put_back(ch):
    dev, seen = Pretend(channel=ch), []
    r = M.read_all(progress=lambda i, n, s: seen.append((i, n)), dev=dev, settle=0)
    assert r["channel"] == ch and len(r["presets"]) == 99 and r["presets"][42] == dev.presets[42]
    assert dev.now == 14 and seen[-1] == (99, 99)
    assert {tuple(m[:1]) for m in dev.sent} <= {(0xF0,), (0xC0 | ch - 1,)}


def test_a_silent_pedal_says_so_and_so_does_one_that_ignores_program_changes():
    dev = Pretend(channel=5)
    dev.send = lambda m: dev.sent.append(list(m))
    with pytest.raises(M.PedalError, match="channel 5"):
        M.read_all(dev=dev, settle=0)
    with pytest.raises(M.PedalError, match="didn't answer"):
        M.read_all(dev=Pretend(answers=False), settle=0)


def test_stopping_saves_nothing_and_puts_the_pedal_back():
    dev, n = Pretend(), []
    with pytest.raises(M.Stopped):
        M.read_all(progress=lambda i, *_: n.append(i), cancelled=lambda: len(n) >= 10, dev=dev, settle=0)
    assert dev.now == 14


# ------------------------------------------------------------------------------------------------ filing them
def test_factory_presets_are_read_only_and_blank_ones_are_left_out(tmp_path):
    lib = L.Library(str(tmp_path))
    r = L.take_in(lib, "MX", Pretend().presets)
    assert (r["factory"], r["new"], r["updated"]) == (93, [], [])
    lib.scan()
    f = lib.factory["MX"]
    assert len(f) == 93 and f[14].sid == "MX-15" and f[14].name == "P15" and f[14].kind == "factory"
    with pytest.raises(PermissionError):
        f[14].save()
    assert all(s.kind != "factory" for s in lib.every("MX"))
    c = lib.make_song_copy(f[14], "PG04", "PG04 Ember Gate")        # but a song can take a copy of one
    assert c.get("Mix") == M.pct(15) and c.d["from"] == "MX-15"
    assert lib.save_as(f[14], "My room").sid == "MX001"


def test_your_own_presets_are_kept_up_to_date_with_the_pedal(tmp_path):
    lib = L.Library(str(tmp_path))
    ps = dict(Pretend().presets)
    ps[94] = payload({55: 58, 98: 127}, "STUDIO ROOM")
    r = L.take_in(lib, "MX", ps)
    assert [s.name for s in r["new"]] == ["STUDIO ROOM"] and r["new"][0].get("Preset number") == "94"
    assert L.take_in(lib, "MX", ps)["new"] == []                    # reading again adds nothing
    ps[94] = payload({55: 58, 98: 64}, "STUDIO ROOM 2")
    r = L.take_in(lib, "MX", ps)
    assert not r["new"] and [s.name for s in r["updated"]] == ["STUDIO ROOM 2"]
    lib.scan()
    s, = lib.user["MX"]
    assert s.sid == "MX001" and s.get("Mix") == "50%" and s.path.endswith("MX001 STUDIO ROOM 2.json")
    assert len(s.d["pedal"]["earlier"]) == 1                        # what it was before is not lost


def test_values_changed_in_the_app_are_never_written_over(tmp_path):
    lib = L.Library(str(tmp_path))
    ps = dict(Pretend().presets)
    ps[95] = payload({98: 127}, "MINE")
    s = L.take_in(lib, "MX", ps)["new"][0]
    s.values["Mix"] = "80%"; s.save()
    ps[95] = payload({98: 32}, "MINE")
    lib.scan()
    r = L.take_in(lib, "MX", ps)
    assert [x.sid for x in r["new"]] == ["MX002"]
    lib.scan()
    assert [x.get("Mix") for x in lib.user["MX"]] == ["80%", "25%"]


def test_a_factory_slot_he_saved_over_is_his_and_meriss_is_kept(tmp_path):
    lib = L.Library(str(tmp_path))
    ps = dict(Pretend().presets)
    L.take_in(lib, "MX", ps)
    ps[15] = payload({98: 100}, "NIGELS HALL")
    r = L.take_in(lib, "MX", ps)
    assert [s.name for s in r["new"]] == ["NIGELS HALL"]
    lib.scan()
    assert lib.factory["MX"][14].name == "P15"


# ------------------------------------------------------------------------------------------------ the window
@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_read_from_pedal_through_the_window(tmp_path, app, monkeypatch):
    from sm.effects import ui as U
    said = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: said.append(a[2])))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: said.append(a[2])))
    ps = dict(Pretend().presets)
    ps[94] = payload({55: 58}, "STUDIO ROOM")
    monkeypatch.setattr(M, "open_pedal", lambda: Pretend(presets=ps))
    monkeypatch.setattr(M, "SETTLE", 0)
    w = U.EffectsWindow(str(tmp_path))
    assert not w.b_read.isVisibleTo(w)                              # Julianna has no presets to read
    w.show_setting("MX")
    assert w.b_read.isVisibleTo(w)
    w.b_read.click()
    assert pump_until(app, lambda: bool(said), 20)
    assert "93" in said[0] and "STUDIO ROOM" in said[0] and "channel 1" in said[0]
    assert [s.name for s in w.lib.user["MX"]] == ["STUDIO ROOM"]
    w.view = ("factory", "MX"); w._fill_tree(); w._fill_list()
    assert w.table.rowCount() == 93 and not w.b_delete.isEnabled() and w.b_copy.isEnabled()
    body = w.editor.scroll.widget()
    assert not body.findChildren(QComboBox) and all(e.isReadOnly() for e in body.findChildren(QLineEdit))
    assert w.lib.not_noted(w.selected()) == ["Kill dry"]            # Globals are the pedal's, not a preset's
    w.view = ("smart", "notnoted")
    assert not any(s.kind == "factory" for s in w._rows())


def test_a_pedal_that_is_not_there_is_said_plainly(tmp_path, app, monkeypatch):
    from sm.effects import ui as U
    said = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: said.append(a[2])))

    def gone():
        raise M.PedalError("The Mercury X isn't connected by USB.")
    monkeypatch.setattr(M, "open_pedal", gone)
    w = U.EffectsWindow(str(tmp_path))
    w.show_setting("MX")
    w.b_read.click()
    assert pump_until(app, lambda: bool(said), 20)
    assert said == ["The Mercury X isn't connected by USB."] and w.lib.factory["MX"] == []
    assert w.b_read.isEnabled()


# ------------------------------------------------------------------------------------------------ Julianna
def test_julianna_moves_in_line_only_where_nobody_changed_it(tmp_path):
    from sm import migrations
    assert "Sub 37" in DV.builtin()[0].patched
    root = str(tmp_path)
    lib = L.Library(root)
    ju = lib.defaults["JU"]
    ju.d["values"] = dict(migrations.JULIANNA_LOOP); ju.save()      # what 1.62 wrote
    assert migrations._julianna_in_line(root)
    assert L.Library(root).defaults["JU"].get("D-C-V") == "12:00"
    ju.d["values"] = {**migrations.JULIANNA_LOOP, "Rate": "10:00"}; ju.save()
    assert not migrations._julianna_in_line(root)                   # he has changed it: his
    assert json.load(open(ju.path, encoding="utf-8"))["values"]["D-C-V"] == "5:00"
    assert os.path.isfile(ju.path)


def test_the_sheet_prints_the_mercury_x_a_line_to_a_page_of_it(studio, tmp_path):
    from sm import sheet
    lib = L.Library(str(tmp_path / "fx"))
    L.take_in(lib, "MX", {**Pretend().presets, 15: payload({55: 105, 57: 51}, "PRISMATIC")})
    lib.scan()
    card = studio.new_song("PC", "Glass")
    lib.make_song_copy(lib.factory["MX"][14], card.sid, card.label)
    card.d["effects"] = {"MX": "song"}
    h = sheet.effects_page(card, lib)
    assert "MERCURY X · room reverb" in h and "Structure&nbsp;<b>Prism</b>&nbsp;<span class='was'>(78&nbsp;Room)" in h
    assert "Size&nbsp;<b>39.8%</b>" in h and "Kill&nbsp;dry" in h
