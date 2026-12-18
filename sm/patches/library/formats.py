"""File readers for every patch format in Studio → Patches (spec 4.2).

Each reader takes the file's bytes and path and returns a list of Patch records, or raises
FormatError with a plain reason. A file is never half-read: any problem rejects the whole file.
"""
from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------- shared


class FormatError(Exception):
    """The file is not a patch file the app can read; the message says why, in plain words."""


@dataclass
class Patch:
    synth: str                      # "take5" | "sub37" | "deluge"
    name: str
    data: bytes                     # the bytes the app would send or copy, exactly as found
    sound_hash: str                 # identity: hash of the sound data alone (spec 4.3)
    fmt: str                        # "program", "edit buffer", "preset", "all presets", "xml"
    index: int = 0                  # position in the file
    bank: int | None = None         # original bank (1-based) where the file says
    slot: int | None = None         # original program/slot (1-based)
    tags: list[str] = field(default_factory=list)     # tags found in the file itself
    samples: list[str] = field(default_factory=list)  # Deluge sample paths referenced
    kind: str = "sound"             # "sound" | "project" | "backup"
    blank: bool = False             # an init / blank starting sound ("Init Preset"): never factory, slot counts as free
    # 1.49: tags that are NOT evidence of a patch's type. The Iridium's files name their author and their
    # bank, which are worth searching for and say nothing about whether a sound is a pad - and a bank called
    # "Community Patches" must not be allowed to decide. Stored with origin "meta", which the type guess
    # skips. **Added at the END**: a field in the middle of a dataclass silently moved one in 1.25.
    meta_tags: list = field(default_factory=list)
    layers: int = 1                 # a .qpat can hold several complete layers
    version: int = 0                # the file format's own version, where it has one


def sha(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def split_sysex(data: bytes) -> list[bytes]:
    """Split a .syx file into whole F0…F7 messages. Anything outside a message, or an unfinished one, is an error."""
    msgs, i, n = [], 0, len(data)
    while i < n:
        if data[i] != 0xF0:
            if data[i] in (0x0A, 0x0D, 0x20, 0x00) and not data[i:].strip(b"\r\n \x00"):
                break                                  # trailing padding some tools add
            raise FormatError(f"stray byte {data[i]:02X} at offset {i} (not inside a SysEx message)")
        j = data.find(b"\xF7", i + 1)
        if j < 0:
            raise FormatError(f"a SysEx message starting at offset {i} never ends (no F7)")
        msg = data[i:j + 1]
        bad = next((k for k, x in enumerate(msg[1:-1], 1) if x & 0x80), None)
        if bad is not None:
            raise FormatError(f"status byte {msg[bad]:02X} inside a SysEx message at offset {i + bad}")
        msgs.append(msg)
        i = j + 1
    if not msgs:
        raise FormatError("empty file")
    return msgs


# ---------------------------------------------------------------- Sequential Take 5

T5_ID = b"\xF0\x01\x35"
T5_PROGRAM, T5_EDIT = 0x02, 0x03
T5_PROG_LEN, T5_EDIT_LEN = 4695, 4693
T5_NAME_AT, T5_NAME_LEN = 195, 20


def unpack_ms(b: bytes) -> bytes:
    """Sequential 'packed MS bit': in each group of 8 the first byte holds the top bits of the next 7."""
    out = bytearray()
    for k in range(0, len(b), 8):
        hi = b[k]
        for n, x in enumerate(b[k + 1:k + 8]):
            out.append(x | (((hi >> n) & 1) << 7))
    return bytes(out)


def pack_ms(b: bytes, pad: bool = False) -> bytes:
    """The reverse. pad=True fills the last group out to seven, which is what the Take 5 does: 4,096 bytes
    become 586 groups of 8 = 4,688, and that is what makes Sequential's two published message lengths agree
    (4,688 + F0 01 35 03 .. F7 = 4,693, + bank and program = 4,695). Left off by default because the Deluge
    path packs data of its own length and must not gain trailing zeros."""
    out = bytearray()
    for k in range(0, len(b), 7):
        chunk = bytes(b[k:k + 7])
        if pad:
            chunk = chunk.ljust(7, b"\0")
        hi = 0
        for n, x in enumerate(chunk):
            hi |= ((x >> 7) & 1) << n
        out.append(hi)
        out.extend(x & 0x7F for x in chunk)
    return bytes(out)


def t5_payload(msg: bytes) -> bytes:
    return msg[6:-1] if msg[3] == T5_PROGRAM else msg[4:-1]


def t5_name(unpacked: bytes) -> str:
    raw = unpacked[T5_NAME_AT:T5_NAME_AT + T5_NAME_LEN]
    return raw.split(b"\x00")[0].decode("latin-1").strip()


def read_take5(data: bytes, path: str) -> list[Patch]:
    msgs = split_sysex(data)
    out = []
    for i, m in enumerate(msgs):
        if not m.startswith(T5_ID):
            raise FormatError(f"message {i + 1} is not a Take 5 message (starts {m[:4].hex(' ').upper()})")
        if m[3] == T5_PROGRAM and len(m) == T5_PROG_LEN:
            fmt, bank, slot = "program", m[4] + 1, m[5] + 1
        elif m[3] == T5_EDIT and len(m) == T5_EDIT_LEN:
            fmt, bank, slot = "edit buffer", None, None
        else:
            raise FormatError(f"message {i + 1} is a Take 5 message of type {m[3]:02X} and {len(m):,} bytes, "
                              "not a program (4,695) or edit buffer (4,693)")
        un = unpack_ms(t5_payload(m))
        name = t5_name(un) or f"Program {i + 1}"
        out.append(Patch("take5", name, m, sha(b"take5" + un), fmt, i, bank, slot))
    return out


def t5_to_edit(msg: bytes) -> bytes:
    return b"\xF0\x01\x35\x03" + t5_payload(msg) + b"\xF7"


# ---------------------------------------------------------------- Moog Sub 37

S37_ID = b"\xF0\x04\x0C"
S37_BUFFER, S37_PRESET, S37_ALL = 0x04, 0x02, 0x01
S37_LEN, S37_ALL_LEN = 756, 203800
S37_DATA_FROM = 7                    # F0 04 0C type ver slotH slotL | data … | checksum(3) F7


S37_RECORD = 796                     # ALL PRESETS: 7-byte header, 256 records of 796 bytes, then 00 01 F7 (test 18)
S37_RECORD_DATA = 748                # a record = the 748 bytes after a single preset's header (data + checksum), then zeros
S37_NAME_AT, S37_NAME_GROUPS = 23, 10
S37_BLANK_NAMES = {"init preset"}


def s37_sound(msg: bytes) -> bytes:
    return msg[S37_DATA_FROM:-4]


def s37_name(msg: bytes) -> str:
    """The preset's own name: 3-byte groups each holding two characters as a 16-bit word
    ((b0 & 0x0F) << 12 | b1 << 6 | b2), starting at byte 23 of a single-preset message."""
    out = bytearray()
    for i in range(S37_NAME_AT, S37_NAME_AT + 3 * S37_NAME_GROUPS, 3):
        if i + 2 >= len(msg):
            break
        w = ((msg[i] & 0x0F) << 12) | ((msg[i + 1] & 0x3F) << 6) | (msg[i + 2] & 0x3F)
        out += bytes([w >> 8, w & 0xFF])
    text = out.split(b"\x00")[0].decode("latin-1", "replace")
    return "".join(c for c in text if c.isprintable()).strip()


def s37_split_all(data: bytes) -> list[bytes]:
    """An ALL PRESETS dump → 256 single stored-preset messages (F0 04 0C 02 07 hi lo … F7), slot 0 = 1-1.
    Message byte 14 is 60 in every single dump but 00 in most records; the checksum ignores it, so it is set to 60
    and a slot split from a backup is byte-for-byte the same as a CUR PRESET dump of that slot (bench test 18)."""
    if len(data) != S37_ALL_LEN or not data.startswith(S37_ID + bytes([S37_ALL])):
        raise FormatError("not a Sub 37 ALL PRESETS dump (203,800 bytes starting F0 04 0C 01)")
    out = []
    for n in range(256):
        rec = bytearray(data[7 + S37_RECORD * n: 7 + S37_RECORD * n + S37_RECORD_DATA])
        rec[7] = 0x60
        out.append(bytes([0xF0, 0x04, 0x0C, S37_PRESET, data[4], n >> 7, n & 0x7F]) + bytes(rec) + b"\xF7")
    return out


NUM_PREFIX = re.compile(r"^\s*(\d{1,4})\s*[-_. ]\s*")


# the slot this app puts in front of a kept sound's file name (factory.sound_file_name), e.g. "16-16 " or "U16-15 "
SLOT_PREFIX = re.compile(r"^[A-Z]?\d{1,3}-\d{1,2} ")


def name_from_file(path: str) -> str:
    base = os.path.splitext(os.path.basename(path))[0]
    return base.strip()


def read_sub37(data: bytes, path: str) -> list[Patch]:
    if len(data) == S37_ALL_LEN and data.startswith(S37_ID + bytes([S37_ALL])):
        stem = name_from_file(path)
        out = []
        for n, m in enumerate(s37_split_all(data)):
            name = s37_name(m) or f"{stem} {n // 16 + 1}-{n % 16 + 1}"
            out.append(Patch("sub37", name, m, sha(b"sub37" + s37_sound(m)), "stored preset", n,
                             bank=n // 16 + 1, slot=n % 16 + 1, blank=name.lower() in S37_BLANK_NAMES))
        out.append(Patch("sub37", stem, data, sha(b"sub37all" + data), "all presets", 256, kind="backup"))
        return out
    msgs = split_sysex(data)
    out = []
    stem = name_from_file(path)
    for i, m in enumerate(msgs):
        if not m.startswith(S37_ID):
            raise FormatError(f"message {i + 1} is not a Moog Sub 37 message (starts {m[:4].hex(' ').upper()})")
        if len(m) != S37_LEN or m[3] not in (S37_BUFFER, S37_PRESET):
            raise FormatError(f"message {i + 1} is a Sub 37 message of type {m[3]:02X} and {len(m):,} bytes, "
                              "not a 756-byte preset")
        slot = None
        if m[3] == S37_PRESET:
            n = (m[5] << 7) | m[6]
            slot = n
        own = s37_name(m)
        name = stem if len(msgs) == 1 else f"{stem} #{i + 1}"
        if len(msgs) == 1 and own and SLOT_PREFIX.match(stem):
            name = own                       # a sound this app kept from a read ("16-16 PT01.syx"): its own name
        fmt = "preset" if m[3] == S37_BUFFER else "stored preset"
        out.append(Patch("sub37", name, m, sha(b"sub37" + s37_sound(m)), fmt, i,
                         bank=(slot // 16 + 1) if slot is not None else None,
                         slot=(slot % 16 + 1) if slot is not None else None,
                         blank=own.lower() in S37_BLANK_NAMES))
    return out


# ---------------------------------------------------------------- Deluge

DELUGE_SAMPLE_TAG = re.compile(rb"<fileName>([^<]+)</fileName>|fileName=\"([^\"]+)\"")


def read_deluge(data: bytes, path: str) -> list[Patch]:
    head = data[:600].lstrip(b"\xef\xbb\xbf \r\n\t")
    if not head.startswith(b"<?xml") and b"<sound" not in head:
        raise FormatError("not a Deluge preset (no XML header)")
    if b"<sound" not in data:
        if b"<kit" in data:
            raise FormatError("a Deluge kit, not a synth preset (kits belong to the Samples section)")
        if b"<song" in data:
            raise FormatError("a Deluge song, not a synth preset")
        raise FormatError("XML without a <sound> preset in it")
    if not data.rstrip().endswith(b">"):
        raise FormatError("the XML is cut short")
    samples = []
    for a, b in DELUGE_SAMPLE_TAG.findall(data):
        s = (a or b).decode("utf-8", "replace").strip()
        if s and s not in samples:
            samples.append(s)
    return [Patch("deluge", name_from_file(path), data, sha(b"deluge" + data), "xml", samples=samples)]


# ---------------------------------------------------------------- slots on a synth

def place(synth: str, bank: int, slot: int, path: str | None = None) -> str:
    """How the synth's own panel names a slot: Take 5 U3-07 or F12-01, Sub 37 10-5, Deluge a file. Its
    description says (spec 33)."""
    from sm import instruments
    from sm.instruments.base import Instrument
    return (instruments.get(synth) or Instrument()).place(bank, slot, path)


# ---------------------------------------------------------------- dispatch

from sm import instruments as _instruments     # noqa: E402 - 1.69: one description per instrument (spec 33)
SYNTH_FOLDERS = {i.dir_name.lower(): i.key for i in _instruments.with_role("presets")}
SYNTH_LABEL = {i.key: i.dir_name for i in _instruments.with_role("presets")}
PATCH_EXT = {".syx", ".xml", ".qpat"}
AUDIO_EXT = {".wav", ".mp3", ".aif", ".aiff", ".flac"}


def read_file(data: bytes, path: str, synth_hint: str | None) -> list[Patch]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".syx":
        if data.startswith(T5_ID):
            return read_take5(data, path)
        if data.startswith(S37_ID):
            return read_sub37(data, path)
        if not data:
            raise FormatError("empty file")
        raise FormatError(f"SysEx for a synth the app does not know (starts {data[:4].hex(' ').upper()})")
    if ext == ".xml":
        return read_deluge(data, path)
    if ext == ".qpat":
        from sm.instruments.iridium.qpat import read_qpat   # deferred: qpat imports Patch from here
        return read_qpat(data, path)
    raise FormatError("not a preset file")
