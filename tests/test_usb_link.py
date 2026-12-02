"""Finding the Deluge on USB (1.18.1).

The Deluge presents several MIDI port pairs and answers on one of them. connect() used to try the whole cross
product in an arbitrary order, so with three inputs and three outputs it could open eighteen ports and wait for
nine pings before giving up — which Nigel saw as the Samples screen hanging on "Looking for the Deluge on USB"
(2 Dec 2026: "The samples screen locks up alot"). These tests pin the order that fixed it.
"""
from __future__ import annotations

from unittest import mock

import pytest

from sm.usb import link as L

INS = ["MIDIIN2 (Deluge)", "MIDIIN3 (Deluge)", "Deluge", "Some Other Synth"]
OUTS = ["MIDIOUT2 (Deluge)", "MIDIOUT3 (Deluge)", "Deluge", "Some Other Synth"]


@pytest.fixture
def ports():
    L._LAST_GOOD[0] = None
    with mock.patch.object(L, "_rtmidi_outs", lambda: OUTS), \
         mock.patch.object(L, "_rtmidi_ins", lambda: INS), \
         mock.patch.object(L.sys, "platform", "linux"):
        yield
    L._LAST_GOOD[0] = None


def test_only_deluge_ports_are_considered(ports):
    pairs = L.deluge_port_pairs()
    assert pairs, "the Deluge's own ports should be found"
    for i, o in pairs:
        assert "deluge" in i.lower() and "deluge" in o.lower()


def test_the_same_numbered_pair_is_tried_first(ports):
    """Which is how the pair that answers is almost always named."""
    i, o = L.deluge_port_pairs()[0]
    assert L._port_digit(i) and L._port_digit(i) == L._port_digit(o)


def test_a_pair_that_answered_before_is_tried_first(ports):
    """So a refresh costs one ping instead of nine — the thing that made it feel like a lock-up."""
    L._LAST_GOOD[0] = ("Deluge", "MIDIOUT3 (Deluge)")
    assert L.deluge_port_pairs()[0] == ("Deluge", "MIDIOUT3 (Deluge)")


def test_every_pair_is_still_tried_eventually(ports):
    """A Deluge named some other way must still be found, so nothing is dropped from the list."""
    pairs = L.deluge_port_pairs()
    assert len(pairs) == 9 and len(set(pairs)) == 9


def test_no_deluge_ports_says_so_plainly(ports):
    with mock.patch.object(L, "_rtmidi_outs", lambda: ["Some Other Synth"]), \
         mock.patch.object(L, "_rtmidi_ins", lambda: ["Some Other Synth"]):
        with pytest.raises(L.UsbError, match="No Deluge MIDI ports"):
            L.connect()


def test_the_first_candidate_gets_longer_than_the_rest(ports):
    """A Deluge just switched on can be slow to answer its first message, so the best guess is given time; the
    rest are only a search and are kept quick."""
    waits = []

    class FakeTransport:
        name = "fake"

        def close(self):
            pass

    class FakeLink:
        def __init__(self, t):
            pass

        def ping(self, timeout=1.0):
            waits.append(timeout)
            return False

    with mock.patch.object(L, "MidiTransport", lambda i, o: FakeTransport()), \
         mock.patch.object(L, "DelugeLink", FakeLink):
        with pytest.raises(L.UsbError):
            L.connect(patience=2.5, quick=0.7)
    assert waits[0] == 2.5 and set(waits[1:]) == {0.7}
    assert sum(waits) < 10, "a failed search should not take all day"
