"""Reading the Sub 37's whole bank by request (1.29), and proving it is the same bank either way.

Until 7 December 2026 the only way to read all 256 presets was to ask Nigel to press SEND on the synth's
ALL PRESETS page and wait about three minutes for one 203,800-byte message. That morning the bench test
found that any preset can be asked for by number, so the app can read the bank unattended.

The test that matters is the last one. Two paths now produce the same set of sounds, and if their identities
disagreed the library would hold every preset twice — once from each path — and Initialize Factory Presets
would stop recognising anything it had read before.
"""
from __future__ import annotations

import os

import pytest

from sm.patches.drivers.sub37 import Sub37, slot_read, slots_from_all
from sm.patches.library import sub37 as S
from sm.patches.library import sub37send as W
from sm.patches.library.formats import S37_ALL, S37_BUFFER, S37_PRESET, S37_RECORD, S37_RECORD_DATA, split_sysex

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def presets():
    with open(os.path.join(HERE, "data", "sub37_presets.syx"), "rb") as fh:
        return split_sysex(fh.read())


def all_presets_dump(singles) -> bytes:
    """Build a 203,800-byte ALL PRESETS dump holding these presets, laid out as the real one is.

    256 records of 796 bytes after a 7-byte header, each record the 748 bytes that follow a single preset's
    header, then zero padding (bench test 18, 19 November 2026). Record byte 7 is left at 00, which is what
    the real dump carries for every record but the first — the difference `s37_split_all` exists to undo.

    The trailer is SEVENTEEN bytes — fifteen zeros then 01 F7 — measured from Nigel's own backup on
    7 December 2026. The 19 November note records only the last three of them, which is why 7 + 796x256 + 3
    comes to 203,786 rather than the 203,800 a real dump is. Nothing reads the trailer, so it never
    mattered; it matters here because the length is checked."""
    out = bytearray(b"\xF0\x04\x0C" + bytes([S37_ALL, 0x07, 0x00, 0x00]))
    for n in range(256):
        rec = bytearray(singles[n % len(singles)][7:7 + S37_RECORD_DATA])
        rec[7] = 0x00
        out += bytes(rec) + bytes(S37_RECORD - S37_RECORD_DATA)
    out += bytes(15) + b"\x01\xF7"
    return bytes(out)


class FakeBank:
    def __init__(self, presets, answers=True):
        self.bank = {n: presets[n % len(presets)] for n in range(W.SLOTS)}
        self.answers = answers

    def send(self, msg):
        pass

    def request(self, msg, test, timeout=2.0):
        m = bytes(msg)
        if not self.answers or len(m) != 17 or m[:4] != b"\xF0\x04\x0C\x06":
            return None
        if m[4] == 0x00:
            return S.message(S.data_of(self.bank[0]), S37_BUFFER)
        n = min((m[5] << 7) | m[6], W.SLOTS - 1)
        return S.as_stored(self.bank[n], n)


def driver(dev):
    d = Sub37(dev)
    return d


# ---------------------------------------------------------------- asking once whether it can

def test_the_driver_asks_before_assuming_the_request_works(presets):
    assert driver(FakeBank(presets)).can_request_presets() is True


def test_a_firmware_that_does_not_answer_falls_back_rather_than_raising(presets):
    assert driver(FakeBank(presets, answers=False)).can_request_presets() is False


# ---------------------------------------------------------------- the read

def test_reading_the_bank_gives_256_slot_reads(presets):
    reads = driver(FakeBank(presets)).read_slots()
    assert len(reads) == 256
    first, last = reads[0], reads[-1]
    assert (first.bank, first.slot, first.place) == (1, 1, "1-1")
    assert (last.bank, last.slot, last.place) == (16, 16, "16-16")
    assert all(r.synth == "sub37" and len(r.data) == 756 for r in reads)


def test_a_bank_read_that_is_stopped_saves_nothing(presets):
    assert driver(FakeBank(presets)).read_slots(cancelled=lambda: True) == []


def test_a_synth_that_stops_answering_part_way_raises_rather_than_filing_a_short_bank(presets):
    dev = FakeBank(presets)
    seen = {"n": 0}

    def request(msg, test, timeout=2.0):
        seen["n"] += 1
        return None if seen["n"] > 50 else FakeBank.request(dev, msg, test, timeout)

    dev.request = request
    with pytest.raises(RuntimeError, match="did not answer"):
        driver(dev).read_slots()


# ---------------------------------------------------------------- the one that matters

def test_a_bank_read_by_request_is_the_same_bank_as_one_split_from_all_presets(presets):
    """Same sounds, same identities, whichever way they were read.

    The two paths differ in exactly one byte before normalisation — message byte 14, which every single dump
    carries as 60 and every bulk record but the first carries as 00 — and `s37_split_all` undoes it. If that
    ever stopped happening, this is the test that would say so."""
    by_request = driver(FakeBank(presets)).read_slots()
    from_dump = slots_from_all(all_presets_dump(presets))

    assert len(by_request) == len(from_dump) == 256
    for a, b in zip(by_request, from_dump):
        assert (a.bank, a.slot, a.place) == (b.bank, b.slot, b.place)
        assert a.name == b.name
        assert a.hash == b.hash, f"{a.place}: read by request and split from a dump are different sounds"
        assert a.data == b.data
        assert a.blank == b.blank


def test_slot_read_puts_a_preset_in_the_place_the_panel_names(presets):
    for n, want in ((0, "1-1"), (15, "1-16"), (16, "2-1"), (148, "10-5"), (255, "16-16")):
        r = slot_read(n, S.as_stored(presets[n % len(presets)], n))
        assert r.place == want and r.bank == n // 16 + 1 and r.slot == n % 16 + 1
