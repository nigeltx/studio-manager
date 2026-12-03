"""Putting SysEx back together, once (1.19.1).

Both ways into the app's MIDI input split long messages up and have to rejoin them: winmm hands them over in
whatever pieces its buffers happened to hold, rtmidi in 1,024-byte ones. The same twenty lines were written
twice — in sm/usb/winmm_in.py and sm/patches/midi/hub.py — identical down to how they recover when a new
message starts before the last one finished. Two copies of a parser that reads bytes off a wire is two places
to fix the next time one of them is wrong, so there is one now.
"""
from __future__ import annotations


class Reassembler:
    """Joins raw SysEx bytes, split in any way at all, into complete F0…F7 messages.

    feed(chunk) -> the messages that completed with this chunk. A message that is still arriving is held in
    `pending`; if a fresh F0 turns up before the F7 that should have ended the last one, the broken one is
    dropped and the new one started, because half a message is worse than none.
    """

    def __init__(self):
        self.pending = bytearray()

    def feed(self, chunk: bytes) -> list[bytes]:
        out, start = [], 0
        while True:
            if not self.pending:
                s = chunk.find(b"\xF0", start)
                if s < 0:
                    return out
                start = s
            e = chunk.find(b"\xF7", start)
            if e < 0:
                self.pending += chunk[start:]
                return out
            s2 = chunk.rfind(b"\xF0", start + (0 if self.pending else 1), e)
            if s2 >= 0:                     # a new message started before this one ended: drop the broken one
                self.pending = bytearray()
                start = s2
                continue
            self.pending += chunk[start:e + 1]
            out.append(bytes(self.pending))
            self.pending = bytearray()
            start = e + 1
