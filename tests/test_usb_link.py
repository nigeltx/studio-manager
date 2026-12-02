"""Finding the Deluge on USB (1.18.1, fixed 1.18.2).

The Deluge presents three MIDI port pairs and serves the file commands on exactly one of them, port 1.
connect() used to try the whole cross product in an arbitrary order, so with three inputs and three outputs it
could open eighteen ports and wait for nine pings before giving up — which Nigel saw as the Samples screen
hanging on "Looking for the Deluge on USB" (2 Dec 2026: "The samples screen locks up alot").

1.18.1 ranked the pairs by the number in the port's name, which was wrong: Windows appends its OWN enumeration
number to a name it has already used, so Nigel's port 1 is "Deluge 3" in and "Deluge 4" out — two different
numbers — while port 2 is "MIDIIN2 (Deluge) 4" and "MIDIOUT2 (Deluge) 5", which share the 2 in their prefix.
Port 1 therefore sorted last and port 2 first, port 2 answered the ping, and Samples sat forever on the first
file it tried to read. The port names below are the real ones from his PC, which is the point: the old test used
tidy names with no enumeration numbers and so passed on broken code.
"""
from __future__ import annotations

from unittest import mock

import pytest

from sm.usb import link as L

# Exactly as they appear on Nigel's PC (sm.log, 2 Dec 2026).
INS = ["Deluge 3", "MIDIIN2 (Deluge) 4", "MIDIIN3 (Deluge) 5", "Some Other Synth"]
OUTS = ["Deluge 4", "MIDIOUT2 (Deluge) 5", "MIDIOUT3 (Deluge) 6", "Some Other Synth"]
PORT1 = ("Deluge 3", "Deluge 4")


@pytest.fixture
def ports():
    L._LAST_GOOD[0] = None
    with mock.patch.object(L, "_rtmidi_outs", lambda: OUTS), \
         mock.patch.object(L, "_rtmidi_ins", lambda: INS), \
         mock.patch.object(L.sys, "platform", "linux"):
        yield
    L._LAST_GOOD[0] = None


def test_the_port_number_comes_from_the_prefix_not_the_enumeration_number():
    """The whole 1.18.1 bug in one assertion: "Deluge 3" is port 1, not port 3."""
    assert L._deluge_port("Deluge 3") == 1
    assert L._deluge_port("Deluge") == 1
    assert L._deluge_port("MIDIIN2 (Deluge) 4") == 2
    assert L._deluge_port("MIDIOUT3 (Deluge) 6") == 3


def test_only_deluge_ports_are_considered(ports):
    pairs = L.deluge_port_pairs()
    assert pairs, "the Deluge's own ports should be found"
    for i, o in pairs:
        assert "deluge" in i.lower() and "deluge" in o.lower()


def test_port_one_is_tried_first(ports):
    """It is the only port that serves the file commands, so everything depends on this."""
    assert L.deluge_port_pairs()[0] == PORT1


def test_the_other_ports_come_after_their_own_pair(ports):
    """Ports 2 and 3 pair with themselves before any mismatched pair is tried."""
    pairs = L.deluge_port_pairs()
    assert pairs[:3] == [PORT1,
                         ("MIDIIN2 (Deluge) 4", "MIDIOUT2 (Deluge) 5"),
                         ("MIDIIN3 (Deluge) 5", "MIDIOUT3 (Deluge) 6")]


def test_a_pair_that_answered_before_is_tried_first(ports):
    """So a refresh costs one ping instead of nine — the thing that made it feel like a lock-up."""
    L._LAST_GOOD[0] = ("Deluge 3", "MIDIOUT3 (Deluge) 6")
    assert L.deluge_port_pairs()[0] == ("Deluge 3", "MIDIOUT3 (Deluge) 6")


def test_every_pair_is_still_tried_eventually(ports):
    """A Deluge named some other way must still be found, so nothing is dropped from the list."""
    pairs = L.deluge_port_pairs()
    assert len(pairs) == 9 and len(set(pairs)) == 9


def test_no_deluge_ports_says_so_plainly(ports):
    with mock.patch.object(L, "_rtmidi_outs", lambda: ["Some Other Synth"]), \
         mock.patch.object(L, "_rtmidi_ins", lambda: ["Some Other Synth"]):
        with pytest.raises(L.UsbError, match="No Deluge MIDI ports"):
            L.connect()


class FakeTransport:
    def __init__(self, i="in", o="out"):
        self.name = f"in {i!r} · out {o!r}"
        self.closed = False

    def close(self):
        self.closed = True


def test_the_first_candidate_gets_longer_than_the_rest(ports):
    """A Deluge just switched on can be slow to answer its first message, so the best guess is given time; the
    rest are only a search and are kept quick."""
    waits = []

    class FakeLink:
        def __init__(self, t):
            pass

        def ping(self, timeout=1.0):
            waits.append(timeout)
            return False

    with mock.patch.object(L, "MidiTransport", lambda i, o: FakeTransport(i, o)), \
         mock.patch.object(L, "DelugeLink", FakeLink):
        with pytest.raises(L.UsbError):
            L.connect(patience=2.5, quick=0.7)
    assert waits[0] == 2.5 and set(waits[1:]) == {0.7}
    assert sum(waits) < 10, "a failed search should not take all day"


def test_a_port_that_pings_but_serves_no_files_is_passed_over(ports):
    """Ports 2 and 3 answer a ping. Keeping one of those is worse than finding nothing: the app looks
    connected and then hangs on the first file it reads, which is what Nigel hit."""
    tried = []

    class FakeLink:
        def __init__(self, t):
            self.t = t

        def ping(self, timeout=1.0):
            return True

        def start_session(self):
            pass

        def listdir(self, path):
            tried.append(self.t.name)
            if "MIDIIN2" in self.t.name:            # a port that pings and nothing more
                raise L.UsbError("The Deluge didn't answer 'dir'. Is it still connected?")
            return [{"name": "SONGS", "attr": 16}]

    with mock.patch.object(L, "MidiTransport", lambda i, o: FakeTransport(i, o)), \
         mock.patch.object(L, "DelugeLink", FakeLink):
        L._LAST_GOOD[0] = ("MIDIIN2 (Deluge) 4", "MIDIOUT2 (Deluge) 5")
        link = L.connect()
    assert "MIDIIN2" in tried[0], "the remembered pair is tried first"
    assert "MIDIIN2" not in link.t.name, "but it must not be kept once it fails to serve a file"
    assert L._LAST_GOOD[0] == PORT1, "and the pair that does work is what gets remembered"


def test_our_own_message_coming_back_is_not_a_reply():
    """A port that loops SysEx round would otherwise look like an answer, and the app would read nonsense out
    of it. The message we just sent is never the reply to it."""
    import queue

    class Loopback:
        def __init__(self):
            self.q = queue.Queue()

        def send(self, msg):
            self.q.put(bytearray(msg))          # straight back at us

    link = L.DelugeLink(Loopback(), timeout=0.3)
    with pytest.raises(L.UsbError, match="didn't answer"):
        link.request("dir", {"path": "/"})


def test_a_deluge_with_no_card_is_still_the_deluge(ports):
    """"No such path" is a proper protocol answer: the port is the Deluge and the card is simply missing. The
    section says so far better than a failed search would."""
    class FakeLink:
        def __init__(self, t):
            self.t = t

        def ping(self, timeout=1.0):
            return True

        def start_session(self):
            pass

        def listdir(self, path):
            raise FileNotFoundError(path)

    with mock.patch.object(L, "MidiTransport", lambda i, o: FakeTransport(i, o)), \
         mock.patch.object(L, "DelugeLink", FakeLink):
        link = L.connect()
    assert "Deluge 3" in link.t.name and "MIDIIN" not in link.t.name
    assert L._LAST_GOOD[0] == PORT1


# ---------------------------------------------------------------- reading big files (1.18.3)
class FakeDeluge:
    """Answers open/read/close from a bytes buffer, counting the round trips a read costs.

    `limit` is the biggest block this pretend firmware will serve; a bigger ask is an error, which is how a
    real Deluge that doesn't like BIG_BLOCK would behave.
    """

    def __init__(self, data: bytes, limit: int = 1 << 30):
        self.data, self.limit, self.reads, self.block = data, limit, 0, None

    def request(self, cmd, args, data=None, timeout=None):
        if cmd == "open":
            return {"fid": 1, "size": len(self.data)}, b""
        if cmd == "read":
            self.reads += 1
            want = args["size"]
            self.block = want if self.block is None else max(self.block, want)
            if want > self.limit:
                raise L.UsbError("read failed on the Deluge (error 1)")
            addr = args["addr"]
            d = self.data[addr:addr + want]
            return {"size": len(d)}, d
        return {}, b""


def link_over(fake) -> L.DelugeLink:
    link = L.DelugeLink(object())
    link.request = fake.request
    return link


def test_a_big_file_is_read_in_big_blocks():
    """Every block is a round trip, so this is the whole difference between a scan that looks dead and one
    that does not."""
    fake = FakeDeluge(bytes(range(256)) * 2000)          # 512,000 bytes
    got = link_over(fake).read("SONGS/HT01.XML")
    assert got == fake.data
    assert fake.reads == -(-len(fake.data) // L.BIG_BLOCK), "should take one round trip per big block"
    assert fake.reads < len(fake.data) // L.BLOCK, "and far fewer than the old 512-byte block did"


def test_a_firmware_that_refuses_a_big_block_still_gets_the_whole_file():
    """The app asks for the bigger block rather than assuming it; a Deluge that objects is not left broken."""
    fake = FakeDeluge(bytes(range(256)) * 40, limit=L.BLOCK)
    link = link_over(fake)
    assert link.read("SONGS/HT01.XML") == fake.data, "the file must still arrive whole"
    assert link.block == L.BLOCK, "and the smaller block is kept for the rest of the session"


def test_dropping_back_happens_once_not_once_per_block():
    fake = FakeDeluge(bytes(range(256)) * 40, limit=L.BLOCK)
    link = link_over(fake)
    link.read("SONGS/HT01.XML")
    refused = 1
    assert fake.reads == refused + -(-len(fake.data) // L.BLOCK)


def test_a_short_read_that_never_advances_is_an_error_not_a_hang():
    class Stuck(FakeDeluge):
        def request(self, cmd, args, data=None, timeout=None):
            if cmd == "read":
                return {"size": 0}, b""
            return FakeDeluge.request(self, cmd, args, data, timeout)

    with pytest.raises(L.UsbError, match="stopped at"):
        link_over(Stuck(b"x" * 5000)).read("SONGS/HT01.XML")


def test_listing_cannot_loop_for_ever():
    """A firmware that ignores the offset would hand back the same full page endlessly: the one loop here
    that would never end and never raise."""
    class Groundhog:
        def request(self, cmd, args, data=None, timeout=None):
            return {"list": [{"name": f"F{i}.XML"} for i in range(20)]}, b""

    link = L.DelugeLink(object())
    link.request = Groundhog().request
    with pytest.raises(L.UsbError, match="giving up"):
        link.listdir("/SONGS")
