"""The song copies' data and the two synths' write calls, for Prepare song (spec 5.3). Formats from the Patch Manager
(patchmgr/library/formats.py, drivers/take5.py) and its bench tests:

Take 5 (Sequential): a program is F0 01 35 02 bank prog <packed payload> F7, 4,695 bytes; the payload is packed in
groups of 8 (the first byte holds the top bits of the next 7). The name is 20 characters at byte 195 of the unpacked
payload, padded with spaces. A Program Data Dump to a user bank is stored at once; the slot can be read back with a
Request Program Dump (bench test 14).

Sub 37 (Moog): a single preset is 756 bytes, F0 04 0C type ver hi lo <data> <checksum> F7. Type 02 is a stored preset
and is STORED IN THE SELECTED SLOT (the embedded slot is ignored, bench test 7); type 04 is the edit buffer. From
byte 8 the data is groups of 3 bytes each holding a 16-bit word: (b0 & 0x0F) << 12 | (b1 & 0x3F) << 6 | (b2 & 0x3F),
b0's top bits are a flag kept as found. The name is 10 words (20 characters, space-padded) at byte 23. The last
group before F7 is the checksum: (1 − the sum of every word from byte 8) & 0xFFFF — found 28 Nov 2026 and true for
all 256 presets of Nigel's ALL PRESETS backup. The slot is selected with CC 32 (0 = presets 1-01…8-16, 1 = 9-01…16-16)
then a program change 0–127, on the Sub 37's channel 15 (bench test 8; Nigel's Deluge test, 28 Nov 2026). The Sub 37
can't be asked for a preset, so a write can't be read back.
"""
from __future__ import annotations

import hashlib
import time

T5_ID = b"\xF0\x01\x35"
T5_PROGRAM, T5_EDIT = 0x02, 0x03
T5_PROG_LEN, T5_EDIT_LEN = 4695, 4693
T5_NAME_AT, NAME_LEN = 195, 20
S37_ID = b"\xF0\x04\x0C"
S37_LEN = 756
S37_PRESET, S37_BUFFER = 0x02, 0x04
S37_NAME_AT = 23
S37_WORDS_FROM = 8
SUB37_CHANNEL = 15
WRITE_SETTLE = 0.15
SELECT_SETTLE = 0.4


class SynthError(ValueError):
    pass


def sha(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


# ---------------------------------------------------------------- Take 5
def unpack_ms(b: bytes) -> bytes:
    out = bytearray()
    for k in range(0, len(b), 8):
        hi = b[k]
        for n, x in enumerate(b[k + 1:k + 8]):
            out.append(x | (((hi >> n) & 1) << 7))
    return bytes(out)


def pack_ms(b: bytes) -> bytes:
    out = bytearray()
    for k in range(0, len(b), 7):
        chunk = b[k:k + 7]
        hi = 0
        for n, x in enumerate(chunk):
            hi |= ((x >> 7) & 1) << n
        out.append(hi)
        out.extend(x & 0x7F for x in chunk)
    return bytes(out)


def t5_payload(msg: bytes) -> bytes:
    return msg[6:-1] if msg[3] == T5_PROGRAM else msg[4:-1]


def t5_check(data: bytes):
    if not data.startswith(T5_ID) or not ((data[3] == T5_PROGRAM and len(data) == T5_PROG_LEN) or
                                          (data[3] == T5_EDIT and len(data) == T5_EDIT_LEN)):
        raise SynthError("not a single Take 5 program")


def t5_name(msg: bytes) -> str:
    un = unpack_ms(t5_payload(msg))
    return un[T5_NAME_AT:T5_NAME_AT + NAME_LEN].split(b"\x00")[0].decode("latin-1").strip()


def t5_program(data: bytes, name: str, bank: int, prog: int) -> bytes:
    """A library Take 5 file → a Program Data Dump for user slot U<bank>-<prog>, named `name`."""
    t5_check(data)
    if not 1 <= bank <= 16 or not 1 <= prog <= 16:
        raise SynthError(f"U{bank}-{prog:02d} is not a user slot")
    payload = t5_payload(data)
    un = bytearray(unpack_ms(payload))
    un[T5_NAME_AT:T5_NAME_AT + NAME_LEN] = name.encode("ascii", "replace")[:NAME_LEN].ljust(NAME_LEN, b" ")
    packed = pack_ms(bytes(un))[:len(payload)]
    return bytes([0xF0, 0x01, 0x35, T5_PROGRAM, bank - 1, prog - 1]) + packed + b"\xF7"


def req_program(bank, prog):
    return [0xF0, 0x01, 0x35, 0x05, bank - 1, prog - 1, 0xF7]


def is_program(bank, prog):
    def test(m):
        return m.startswith(T5_ID) and len(m) == T5_PROG_LEN and m[3] == T5_PROGRAM and m[4] == bank - 1 \
            and m[5] == prog - 1
    return test


def t5_read(dev, bank, prog, timeout=2.0):
    m = dev.request(req_program(bank, prog), is_program(bank, prog), timeout)
    if m is None:
        m = dev.request(req_program(bank, prog), is_program(bank, prog), timeout)
    return m


def t5_write(dev, msg: bytes, bank: int, prog: int):
    """Store and read back. → (ok, what came back)."""
    dev.send(msg)
    time.sleep(WRITE_SETTLE)
    back = t5_read(dev, bank, prog)
    return (back is not None and t5_payload(back) == t5_payload(msg)), back


# ---------------------------------------------------------------- Sub 37
def _word(a, b, c) -> int:
    return ((a & 0x0F) << 12) | ((b & 0x3F) << 6) | (c & 0x3F)


def _group(lead: int, w: int) -> bytes:
    return bytes([(lead & 0xF0) | (w >> 12), (w >> 6) & 0x3F, w & 0x3F])


def s37_check(data: bytes):
    if not data.startswith(S37_ID) or len(data) != S37_LEN or data[3] not in (S37_PRESET, S37_BUFFER):
        raise SynthError("not a single Sub 37 preset")


def s37_checksum(msg: bytes) -> int:
    s = sum(_word(*msg[i:i + 3]) for i in range(S37_WORDS_FROM, len(msg) - 4, 3))
    return (1 - s) & 0xFFFF


def s37_checksum_ok(msg: bytes) -> bool:
    return _word(*msg[-4:-1]) == s37_checksum(msg)


def s37_name(msg: bytes) -> str:
    out = bytearray()
    for i in range(S37_NAME_AT, S37_NAME_AT + 3 * (NAME_LEN // 2), 3):
        w = _word(*msg[i:i + 3])
        out += bytes([w >> 8, w & 0xFF])
    return out.split(b"\x00")[0].decode("latin-1", "replace").strip()


def s37_preset(data: bytes, name: str, bank: int, slot: int) -> bytes:
    """A library Sub 37 file → a stored-preset dump (type 02) for <bank>-<slot>, named `name`, checksum remade."""
    s37_check(data)
    if not 10 <= bank <= 16 or not 1 <= slot <= 16:
        raise SynthError(f"{bank}-{slot:02d} is not one of your Sub 37 slots (banks 10–16)")
    n = (bank - 1) * 16 + (slot - 1)
    m = bytearray(data)
    m[3] = S37_PRESET
    m[5], m[6] = n >> 7, n & 0x7F
    text = name.encode("ascii", "replace")[:NAME_LEN].ljust(NAME_LEN, b" ")
    for k in range(NAME_LEN // 2):
        i = S37_NAME_AT + 3 * k
        m[i:i + 3] = _group(m[i], (text[2 * k] << 8) | text[2 * k + 1])
    m[-4:-1] = _group(m[-4], s37_checksum(bytes(m)))
    return bytes(m)


def s37_select(dev, bank: int, slot: int, channel: int = SUB37_CHANNEL):
    """CC 32 then a program change: the Sub 37 jumps to that slot (needs MIDI › RCV PGM CHG on)."""
    n = (bank - 1) * 16 + (slot - 1)
    dev.send([0xB0 | (channel - 1), 32, n // 128])
    dev.send([0xC0 | (channel - 1), n % 128])
    time.sleep(SELECT_SETTLE)


def s37_write(dev, msg: bytes, bank: int, slot: int):
    """Select the slot, then send the stored-preset dump: the Sub 37 stores it in the selected slot."""
    s37_select(dev, bank, slot)
    dev.send(msg)
    time.sleep(WRITE_SETTLE)
