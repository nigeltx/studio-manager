"""Moog Sub 37 driver, audition only (spec 2.2, 6.2): every library file is a BUFFER SND dump, which plays and
stores nothing. A stored-preset dump (type 02) is turned into a buffer dump before sending; the checksum covers
only the data, so changing the type byte is safe (bench test 13)."""
from __future__ import annotations

from ..midi import hub

from ..library.formats import S37_ALL, S37_ALL_LEN, S37_BUFFER, S37_ID, S37_LEN, S37_PRESET, place, read_sub37

INQUIRY = [0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7]


def is_inquiry_reply(m):
    return len(m) >= 13 and m[1] == 0x7E and m[3] == 0x06 and m[4] == 0x02 and m[5] == 0x04 and m[7] == 0x0C


def buffer_from(data: bytes) -> bytes:
    if not data.startswith(S37_ID) or len(data) != S37_LEN or data[3] not in (S37_BUFFER, S37_PRESET):
        raise ValueError("not a single Sub 37 preset")
    return data[:3] + bytes([S37_BUFFER]) + data[4:]


class Sub37:
    key = "sub37"
    label = "Sub 37"

    def __init__(self, device, channel=15):
        self.dev = device
        self.channel = channel
        self.loaded = None
        self.pre = None

    def preflight(self):
        from .take5 import Preflight
        p = Preflight(False)
        r = hub.ask(self.dev, INQUIRY, is_inquiry_reply)
        if r is None:
            p.lines.append(("bad", "The Sub 37 did not answer the device inquiry. Check MIDI › 2.1 IN PORTS and "
                                   "2.2 OUT PORTS are USB."))
            return p
        p.os_version = ".".join(str(x) for x in r[11:14])
        p.lines.append(("ok", f"Sub 37 found — firmware {p.os_version}"))
        p.lines.append(("warn", f"Test phrases go out on channel {self.channel}: MIDI › 1.1 IN CHANNEL must match "
                                "(SysEx audition works on any channel)"))
        p.ok = True
        p.channel = self.channel
        self.pre = p
        return p

    def load(self, data: bytes, h: str, name: str):
        self.dev.send(buffer_from(data))
        self.loaded = (h, name)

    def put_back(self):
        return False

    # ---------------------------------------------------------------- reading slots (M3)
    def wait_all_presets(self, timeout=600, progress=None, cancelled=None):
        """Wait for you to press SEND on ALL PRESETS (SYSEX page). -> the 203,800-byte dump, or None."""
        def test(m):
            return m.startswith(S37_ID) and len(m) == S37_ALL_LEN and m[3] == S37_ALL
        return self.dev.wait_for(test, timeout, progress, cancelled)

    def can_request_presets(self, timeout=3.0) -> bool:
        """Does this firmware answer a request for a stored preset? Asked once, by asking for slot 0.

        Nigel's answers on 1.2.0. It is still asked rather than assumed, because the request is
        undocumented and the fallback — waiting for a SEND press — costs nothing to keep."""
        from ..library import sub37send as W
        try:
            return W.ask_preset(self.dev, 0, timeout) is not None
        except Exception:                            # noqa: BLE001 — a refusal is an answer: use the fallback
            return False

    def read_slots(self, progress=None, cancelled=None, known=None, timeout=3.0):
        """All 256 presets, by number, with nobody at the synth (7 December 2026).

        `known` is accepted and ignored: a preset costs one round trip either way, so there is nothing to
        skip, and a refresh that silently kept an old reading would be worse than one that took 4 minutes."""
        from ..library import sub37send as W
        got = W.read_bank(self.dev, progress=progress, cancelled=cancelled, timeout=timeout)
        if got["stopped"]:
            return []
        if got["missed"]:
            n = len(got["missed"])
            raise RuntimeError(f"The Sub 37 did not answer for {n} of {W.SLOTS} presets "
                               f"(first was {W.slot_label(got['missed'][0])}). Nothing was saved.")
        return [slot_read(n, m) for n, m in sorted(got["msgs"].items())]


def slot_read(n: int, msg: bytes):
    """One 756-byte stored preset → a SlotRead, exactly as `slots_from_all` builds them.

    The identity has to match the bulk path's, or a bank read by request and the same bank read from an
    ALL PRESETS dump would look like two different sets of sounds. It does: `s37_split_all` sets message
    byte 14 to 60 on every record it splits out, which is what a single dump carries anyway (bench test 18),
    and the hash is over `s37_sound`, which spans it."""
    from ..library.factory import SlotRead
    from ..library.formats import S37_BLANK_NAMES, s37_name, s37_sound, sha
    bank, slot = n // 16 + 1, n % 16 + 1
    name = s37_name(msg) or f"{bank}-{slot}"
    return SlotRead("sub37", bank, slot, place("sub37", bank, slot), name, bytes(msg),
                    sha(b"sub37" + s37_sound(msg)), blank=name.lower() in S37_BLANK_NAMES)


def slots_from_all(data: bytes):
    """ALL PRESETS → 256 SlotRead (bench test 18)."""
    from ..library.factory import SlotRead
    out = []
    for p in read_sub37(data, "ALL PRESETS.syx"):
        if p.kind == "sound":
            out.append(SlotRead("sub37", p.bank, p.slot, place("sub37", p.bank, p.slot), p.name, p.data, p.sound_hash,
                                blank=p.blank))
    return out
