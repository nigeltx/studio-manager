"""MIDI-CI Property Exchange, as far as the Iridium MK2 needs it (1.67, spec 32.6).

What the 17 Dec 2026 bench found, and the whole of why this module is small:

- The Iridium answers MIDI-CI **Discovery** (Waldorf 3E 00 00, model 2C 00, firmware 4.0.5.0) with a capability
  byte of 0x00 - and then answers **Property Exchange** anyway when it is asked. Its MIDI USB In and USB Out must
  both be On ([Global] › MIDI), and it answered in MIDI 2.0 mode.
- **Every resource is read-only** (`canSet: none`), and ProgramList is a stub of 128 placeholders. So the one thing
  worth asking for is **ChannelList**, whose `programTitle` is the name of the patch loaded now. That is all this
  does: it never writes, and it never sends anything but the three universal MIDI-CI questions below.

**Only universal SysEx (F0 7E 7F 0D ...) is ever sent.** Waldorf's own ID (3E) never appears in a message built
here: Waldorf publishes no model ID, and the Sub 37 lost its firmware to an opcode sweep (7 Dec 2026).
tests/patches/test_iridium_ci.py reads the source for it.
"""
from __future__ import annotations

import json
import logging
import random

log = logging.getLogger("sm.patches.midici")

CI_VER = 0x02                        # MIDI-CI message version 1.2
BROADCAST = [0x7F, 0x7F, 0x7F, 0x7F]
OUR_MFR = [0x7D, 0x00, 0x00]         # 7D: non-commercial, the ID the MIDI Association sets aside for this
DISCOVERY, DISCOVERY_REPLY = 0x70, 0x71
PE_CAPS, PE_CAPS_REPLY = 0x30, 0x31
PE_GET, PE_GET_REPLY = 0x34, 0x35
PORT_WORD = "iridium"


def u28(n):
    return [n & 0x7F, (n >> 7) & 0x7F, (n >> 14) & 0x7F, (n >> 21) & 0x7F]


def u14(n):
    return [n & 0x7F, (n >> 7) & 0x7F]


def r28(b):
    return b[0] | (b[1] << 7) | (b[2] << 14) | (b[3] << 21)


def r14(b):
    return b[0] | (b[1] << 7)


def new_muid() -> int:
    return random.randint(0x00000001, 0x0FFFFEFF)


# ---------------------------------------------------------------- messages (whole, F0 ... F7)
def discovery(me: int) -> bytes:
    return bytes([0xF0, 0x7E, 0x7F, 0x0D, DISCOVERY, CI_VER] + u28(me) + BROADCAST + OUR_MFR + [0, 0, 0, 0, 0, 0, 0, 0]
                 + [0x08] + u28(4096) + [0x00, 0xF7])


def pe_caps(me: int, them: int) -> bytes:
    return bytes([0xF0, 0x7E, 0x7F, 0x0D, PE_CAPS, CI_VER] + u28(me) + u28(them) + [0x01, 0x00, 0x00, 0xF7])


def pe_get(me: int, them: int, req: int, resource: str) -> bytes:
    header = json.dumps({"resource": resource}, separators=(",", ":")).encode("ascii")
    return bytes([0xF0, 0x7E, 0x7F, 0x0D, PE_GET, CI_VER] + u28(me) + u28(them) + [req & 0x7F]
                 + u14(len(header)) + list(header) + u14(1) + u14(1) + u14(0) + [0xF7])


def _is(kind: int, me: int):
    def test(m: bytes) -> bool:
        return (len(m) >= 14 and m[0] == 0xF0 and m[1] == 0x7E and m[3] == 0x0D and m[4] == kind
                and r28(m[10:14]) == me)
    return test


def their_muid(reply: bytes) -> int:
    return r28(reply[6:10])


def chunk(reply: bytes):
    """A Property Data reply -> (request id, total chunks, this chunk, body bytes)."""
    req = reply[14]
    p = reply[15:-1]
    hlen = r14(p[0:2])
    q = p[2 + hlen:]
    return req, r14(q[0:2]), r14(q[2:4]), bytes(q[6:6 + r14(q[4:6])])


def program_title(channel_list) -> str:
    """The loaded patch's name out of a ChannelList reply: the first channel that names one."""
    for ch in channel_list if isinstance(channel_list, list) else [channel_list]:
        if isinstance(ch, dict) and ch.get("programTitle"):
            return str(ch["programTitle"]).strip()
    return ""


# ---------------------------------------------------------------- asking the instrument
def ports():
    """(input name, output name) of the Iridium's USB port, or (None, None)."""
    from sm.patches.midi.hub import list_ports
    ins, outs = list_ports()
    pick = lambda names: next((n for n in names if PORT_WORD in n.lower()), None)      # noqa: E731
    return pick(ins), pick(outs)


def loaded_name(timeout: float = 3.0) -> tuple[str, str]:
    """-> (the loaded patch's name, '') or ('', why not). Opens the port through hub.Device, which holds the one
    MIDI-stack lock (sm/usb/driver.py) for every open, send and close."""
    from sm.patches.midi.hub import Device, rtmidi, RTMIDI_ERROR
    if rtmidi is None:
        return "", RTMIDI_ERROR
    i, o = ports()
    if not i or not o:
        return "", "The Iridium isn't connected by USB (or its MIDI USB In and Out are off in [Global] › MIDI)."
    dev = Device("iridium", i, o)
    try:
        me = new_muid()
        r = dev.request(discovery(me), _is(DISCOVERY_REPLY, me), timeout)
        if r is None:
            return "", "The Iridium didn't answer. Check [Global] › MIDI: USB In and USB Out both On."
        them = their_muid(r)
        dev.request(pe_caps(me, them), _is(PE_CAPS_REPLY, me), timeout)      # asked first, as the spec has it
        req = 1
        got = {}
        test = lambda m: _is(PE_GET_REPLY, me)(m) and m[14] == req           # noqa: E731
        reply = dev.request(pe_get(me, them, req, "ChannelList"), test, timeout)
        while reply is not None:
            _, total, this, body = chunk(reply)
            got[this] = body
            if total == 0 or len(got) >= total:
                break
            reply = dev.wait_for(test, timeout)
        if not got:
            return "", "The Iridium answered but sent no channel list."
        try:
            data = json.loads(b"".join(got[k] for k in sorted(got)).decode("ascii", "replace"))
        except ValueError:
            return "", "The Iridium's channel list didn't read."
        name = program_title(data)
        return (name, "") if name else ("", "The Iridium didn't say which preset is loaded.")
    except Exception as e:                       # noqa: BLE001 - a USB question must never take the window down
        log.exception("asking the Iridium")
        return "", f"Couldn't ask the Iridium: {e}"
    finally:
        dev.close()
