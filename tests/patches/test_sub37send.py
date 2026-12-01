"""Writing a preset to the Sub 37 (1.10): read first, send, read back, and Put it back.

The fake answers the way the real synth did on the bench on 1 December 2026: it hands over its edit buffer when
asked, a stored-preset message goes into whichever preset is selected, and storing does NOT change what the
edit buffer is playing.
"""
from __future__ import annotations

import os

import pytest

from sm.patches.library import sub37 as S
from sm.patches.library import sub37send as W
from sm.patches.library.formats import S37_BUFFER, S37_PRESET, split_sysex

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def presets():
    with open(os.path.join(HERE, "data", "sub37_presets.syx"), "rb") as fh:
        return split_sysex(fh.read())


class FakeSub37:
    """Deaf, silent and stubborn in the ways the real one is."""

    def __init__(self, playing: bytes, selected: int = 255):
        self.buffer = S.data_of(playing)
        self.presets = {}
        self.selected = selected
        self.sent = []
        self.answers = True
        self.takes_sysex = True

    def send(self, msg):
        m = bytes(msg)
        self.sent.append(m)
        if len(m) != 756 or m[:3] != b"\xF0\x04\x0C" or not self.takes_sysex:
            return
        if m[3] == S37_PRESET:
            self.presets[self.selected] = S.data_of(m)      # stored; the buffer is NOT touched
        elif m[3] == S37_BUFFER:
            self.buffer = S.data_of(m)

    def request(self, msg, test, timeout=2.0):
        if not self.answers or bytes(msg) != W.REQ_BUFFER:
            return None
        return S.message(self.buffer, S37_BUFFER)

    def recall(self):
        """What the synth does when you change preset and come back."""
        if self.selected in self.presets:
            self.buffer = self.presets[self.selected]


def recipe(name="Tar Pit"):
    return S.Recipe({"id": "BS219", "name": name, "synth": "sub37", "type": "bass",
                     "values": {"Filter Cutoff": 4200, "A EG Decay": 2600}})


# ---------------------------------------------------------------- slots

def test_slot_labels_match_the_synth():
    assert W.slot_label(0) == "1-01" and W.slot_label(255) == "16-16" and W.slot_label(16) == "2-01"
    assert W.slot_number("16-16") == 255 and W.slot_number("1-01") == 0 and W.slot_number("9-04") == 131
    for bad in ("0-1", "17-1", "1-17", "", "nope"):
        with pytest.raises(ValueError):
            W.slot_number(bad)


# ---------------------------------------------------------------- reading before writing

def test_reading_the_slot_gives_its_name(presets):
    dev = FakeSub37(presets[1])
    got = W.read_slot(dev)
    assert got["name"] == "BRASH B@SS"
    assert S.checksum_ok(got["msg"])


def test_a_silent_synth_is_said_so_not_guessed_at(presets):
    dev = FakeSub37(presets[0])
    dev.answers = False
    with pytest.raises(W.Sub37Error):
        W.read_slot(dev)


def test_unsaved_edits_are_spotted(presets):
    assert W.unsaved_edits(presets[0], presets[1]) is True
    assert W.unsaved_edits(presets[0], presets[0]) is False
    assert W.unsaved_edits(presets[0], None) is False


# ---------------------------------------------------------------- writing

def test_a_write_reads_the_slot_first_and_keeps_it(presets):
    dev = FakeSub37(presets[1])
    msg, _ = recipe().preset()
    r = W.send_preset(dev, 255, msg, settle=0)
    assert r["ok"] and r["differ"] == 0
    assert S.name_get(S.data_of(r["backup"])) == "BRASH B@SS"       # the sound that was there, kept
    assert "16-16" in r["note"]


def test_nothing_is_sent_when_the_slot_cannot_be_read(presets):
    dev = FakeSub37(presets[0])
    dev.answers = False
    msg, _ = recipe().preset()
    with pytest.raises(W.Sub37Error):
        W.send_preset(dev, 255, msg, settle=0)
    assert dev.sent == []


def test_what_lands_in_the_slot_is_the_recipe(presets):
    dev = FakeSub37(presets[1])
    msg, _ = recipe().preset()
    W.send_preset(dev, 12, msg, settle=0)
    dev.selected = 12
    dev.recall()
    assert S.name_get(dev.buffer) == "Tar Pit"
    assert S.get(dev.buffer, "Filter Cutoff") == 4200
    assert S.get(dev.buffer, "A EG Decay") == 2600


def test_the_stored_message_carries_the_slot(presets):
    dev = FakeSub37(presets[1])
    msg, _ = recipe().preset()
    r = W.send_preset(dev, 131, msg, settle=0)
    assert r["sent"][3] == S37_PRESET and (r["sent"][5] << 7 | r["sent"][6]) == 131


def test_a_synth_ignoring_sysex_is_reported_not_called_a_success(presets):
    dev = FakeSub37(presets[1])
    dev.takes_sysex = False
    msg, _ = recipe().preset()
    r = W.send_preset(dev, 255, msg, settle=0)
    assert not r["ok"] and "ignored it" in r["note"]


def test_a_synth_that_goes_quiet_mid_write_keeps_its_backup(presets):
    dev = FakeSub37(presets[1])
    msg, _ = recipe().preset()
    real = dev.request

    def once(m, t, timeout=2.0):
        dev.request = lambda *a, **k: None
        return real(m, t, timeout)

    dev.request = once
    r = W.send_preset(dev, 255, msg, settle=0)
    assert not r["ok"] and r["backup"] is not None and "Put it back" in r["note"]


# ---------------------------------------------------------------- proving the store, and undo

def test_check_stored_proves_the_store_not_the_wire(presets):
    dev = FakeSub37(presets[1])
    msg, _ = recipe().preset()
    W.send_preset(dev, 255, msg, settle=0)
    dev.buffer = S.data_of(presets[0])        # you changed preset …
    dev.recall()                              # … and came back
    got = W.check_stored(dev, msg)
    assert got["ok"] and got["name"] == "Tar Pit"


def test_check_stored_says_so_when_the_preset_does_not_hold_it(presets):
    dev = FakeSub37(presets[1])
    msg, _ = recipe().preset()
    dev.buffer = S.data_of(presets[0])
    got = W.check_stored(dev, msg)
    assert not got["ok"] and "does not hold" in got["note"]


def test_put_it_back_restores_what_was_there(presets):
    dev = FakeSub37(presets[1])
    msg, _ = recipe().preset()
    r = W.send_preset(dev, 255, msg, settle=0)
    back = W.put_back(dev, 255, r["backup"], settle=0)
    assert back["ok"]
    dev.recall()
    assert S.name_get(dev.buffer) == "BRASH B@SS"
    assert dev.presets[255] == S.data_of(presets[1])


# ---------------------------------------------------------------- audition

def test_audition_stores_nothing(presets):
    dev = FakeSub37(presets[1])
    msg, _ = recipe().preset()
    W.audition(dev, msg)
    assert dev.presets == {}
    assert S.name_get(dev.buffer) == "Tar Pit"
    assert dev.sent[-1][3] == S37_BUFFER
