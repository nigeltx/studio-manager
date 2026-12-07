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


# ---------------------------------------------------------------- reading the whole bank by request
#
# Proven on Nigel's synth on 7 December 2026: opcode 06 with payload byte 0 = 01 and the slot in bytes 1-2
# returns that stored preset, with nobody at the synth. Slots 0, 1, 5, 127 and 200 all came back as
# themselves and matched his ALL PRESETS backup byte for byte. Findings:
# claude/sub37-bench-test/findings-2026-12-07.md, and Bench Findings > Moog Sub 37.pdf on Drive.

class FakeBank:
    """A Sub 37 with a full bank that answers a request for any slot.

    It clamps an out-of-range slot the way the real one did — slot 896 came back as the LAST preset, not an
    error — so the range check and the header check are both exercised against real behaviour."""

    def __init__(self, presets, answers=True, deaf_slots=()):
        self.bank = {n: presets[n % len(presets)] for n in range(W.SLOTS)}
        self.answers = answers
        self.deaf_slots = set(deaf_slots)
        self.asked = []

    def send(self, msg):
        pass

    def request(self, msg, test, timeout=2.0):
        m = bytes(msg)
        if not self.answers or len(m) != 17 or m[:4] != b"\xF0\x04\x0C\x06":
            return None
        if m[4] == 0x00:
            return S.message(S.data_of(self.bank[0]), S37_BUFFER)
        n = (m[5] << 7) | m[6]
        self.asked.append(n)
        if n in self.deaf_slots:
            return None
        n = min(n, W.SLOTS - 1)                  # the real synth clamps rather than refusing
        return S.as_stored(self.bank[n], n)


def test_the_request_frame_is_the_one_proven_at_the_bench():
    assert W.req_preset(0).hex(" ").upper() == "F0 04 0C 06 01 00 00 00 00 00 00 00 00 00 00 00 F7"
    for slot, hi, lo in ((1, 0, 1), (5, 0, 5), (127, 0, 127), (200, 1, 72), (255, 1, 127)):
        f = W.req_preset(slot)
        assert len(f) == 17 and f[4] == 0x01 and f[5] == hi and f[6] == lo
        assert (f[5] << 7) | f[6] == slot


def test_an_out_of_range_slot_is_refused_here_because_the_synth_will_not_refuse_it():
    # Slot 896 answered with the preset in the last slot and no error, so a typo would read the wrong sound.
    for bad in (-1, 256, 896, 1000):
        with pytest.raises(ValueError):
            W.req_preset(bad)


def test_asking_for_one_preset_gives_that_slot(presets):
    dev = FakeBank(presets)
    m = W.ask_preset(dev, 200)
    assert m is not None and len(m) == 756 and m[3] == S37_PRESET
    assert (m[5] << 7) | m[6] == 200
    assert dev.asked == [200]


def test_a_reply_from_another_slot_stops_the_read(presets):
    """The header check: better to stop than to file a preset under the wrong slot."""
    class Liar(FakeBank):
        def request(self, msg, test, timeout=2.0):
            r = super().request(msg, test, timeout)
            return S.as_stored(r, 3) if r and r[3] == S37_PRESET else r
    with pytest.raises(W.Sub37Error):
        W.ask_preset(Liar(presets), 200)


def test_reading_the_bank_gets_every_preset(presets):
    dev = FakeBank(presets)
    seen = []
    got = W.read_bank(dev, progress=lambda d, t, s: seen.append((d, t)))
    assert got["stopped"] is False and got["missed"] == []
    assert sorted(got["msgs"]) == list(range(256))
    assert dev.asked == list(range(256))
    for n, m in got["msgs"].items():
        assert (m[5] << 7) | m[6] == n
    assert seen[0] == (0, 256) and seen[-1] == (256, 256)


def test_a_bank_read_can_be_stopped_and_keeps_what_it_had(presets):
    dev = FakeBank(presets)
    got = W.read_bank(dev, cancelled=lambda: len(dev.asked) >= 10)
    assert got["stopped"] is True
    assert len(got["msgs"]) == 10 and sorted(got["msgs"]) == list(range(10))


def test_slots_that_do_not_answer_are_reported_not_skipped_silently(presets):
    got = W.read_bank(FakeBank(presets, deaf_slots={7, 200}), timeout=0.01)
    assert got["missed"] == [7, 200] and len(got["msgs"]) == 254
