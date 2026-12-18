"""The Waldorf Iridium's patch file (`.qpat`), read from his own library on 12 Dec 2026.

**There is no SysEx route to this instrument** - CLAUDE.md records why, and the short version is that the
Computer USB port carries MIDI only and Waldorf publishes no model ID, so a message cannot be built even in
principle. Patches reach the PC as FILES: he exports from the instrument (`Load > Actions > Export`) to a
USB stick or MicroSD card, and they land in `Patches\\Iridium\\Sources\\…` like any other synth's sources.
Nothing here writes, and nothing is ever sent to the instrument.

**Everything below was measured, not taken on trust.** A third-party specification exists and was useful for
knowing where to look, but his library is older than the files that spec was written against, and it is
wrong about the layer fields for his. What follows is what 32 of his own patches say, chosen to span every
file size in the library - and the parser accounts for **every byte of all 32**, which is the check that
makes the rest of it believable.

    0    u32   magic 0x0033ECB4, little-endian - bytes B4 EC 33 00
    4    u32   format version. His library holds 6, 8 and 9
    8    char[32]  the patch NAME, as the instrument shows it. ASCII, NUL-padded, no terminator when full
    40   char[32]  author        ("Lukas S.", "AlbertZ")
    72   char[32]  bank          ("ZK", "Community Patches")
    104  4 x char[32]  four free-text attributes ("Pad", "Synth", "Atmo", "Epic")
    232  u16   how many parameter records follow
    236  16 x (u32 type, u32 offset, u32 length)   the resource table
    512  n x 68 bytes  the parameters: f32 value, char[32] name, char[32] hint
    then  the resource data, at the offsets the table gives, relative to the end of the parameters

**The size arithmetic is the proof.** `512 + 68 x count` lands exactly on the end of the parameter block,
and adding the resource table's extent lands exactly on the end of the file - or on the start of the next
layer. Nothing is left over anywhere.

**A multi-layer patch is complete patches CONCATENATED**, and the way to find them is to look for the magic
again where the previous layer ended. The spec says layer offsets live at 428/432/440/444; on his v6/v8/v9
files those bytes hold junk (25120, 28016 - values that are neither offsets nor modes), because that part of
the header was established on v15. Walking by magic works for every version, needs no table, and cannot
disagree with itself. Two of his are two-layer: `BT Sabers of Sinai` and `BT Break the Ice`.

**The parameters are a flat dictionary** - name to float - and the count varies by version and content
(1,173 to 2,163 across his). Unknown names are kept rather than refused, because a newer firmware will add
some. **The hint is display text and is never decoded**: "Resonator" beside Osc1Type = 3.0 is the
instrument's own label for the value, and a firmware that re-words it must not look like an edited patch.

**The five-digit prefix on the file name is not in the file.** `00001-Distant Galaxies Wheel 3.qpat` holds
only "Distant Galaxies Wheel 3", so the number is an import position and not identity - which is why the
patch's identity here is the hash of its bytes, as it is for every other synth in this section.
"""
from __future__ import annotations

import os
import struct

from sm.patches.library.formats import FormatError, Patch, sha

MAGIC = 0x0033ECB4
HEADER = 512
RECORD = 68                                   # f32 value, char[32] name, char[32] hint
COUNT_AT = 232
RESOURCES_AT = 236
RESOURCES = 16
NAME_AT, AUTHOR_AT, BANK_AT = 8, 40, 72
ATTRS_AT = (104, 136, 168, 200)
FIELD = 32

# What the resource table's types mean. 4-6 are the user sample maps for oscillators 1, 2 and 3, which is
# what his library uses; 1-3 are user wavetables. An unknown type is skipped rather than refused - a file
# this reader cannot fully explain is still a patch with a name.
RESOURCE_KINDS = {1: "wavetable 1", 2: "wavetable 2", 3: "wavetable 3",
                  4: "sample map 1", 5: "sample map 2", 6: "sample map 3"}


def _text(data: bytes, off: int) -> str:
    """One of the header's fixed 32-byte strings. NUL-padded, and a full one has no terminator."""
    raw = data[off:off + FIELD]
    return raw.split(b"\x00")[0].decode("latin-1", "replace").strip()


class Layer:
    """One layer of a patch: its own complete header, parameters and resources."""

    __slots__ = ("name", "version", "author", "bank", "attrs", "count", "start", "end", "resources")

    def __init__(self, data: bytes, start: int):
        if start + HEADER > len(data):
            raise FormatError(f"a layer at offset {start} is shorter than its own header")
        magic, self.version = struct.unpack_from("<II", data, start)
        if magic != MAGIC:
            raise FormatError(f"not an Iridium preset: magic at {start} is 0x{magic:08X}, expected 0x{MAGIC:08X}")
        self.start = start
        self.name = _text(data, start + NAME_AT)
        self.author = _text(data, start + AUTHOR_AT)
        self.bank = _text(data, start + BANK_AT)
        self.attrs = [a for a in (_text(data, start + o) for o in ATTRS_AT) if a]
        self.count = struct.unpack_from("<H", data, start + COUNT_AT)[0]
        params_end = start + HEADER + RECORD * self.count
        if params_end > len(data):
            raise FormatError(f"says it has {self.count} parameters, which runs {params_end - len(data)} "
                              f"bytes past the end of the file")
        self.resources = []
        after = 0
        for i in range(RESOURCES):
            kind, off, length = struct.unpack_from("<III", data, start + RESOURCES_AT + i * 12)
            if kind or length:
                self.resources.append((kind, off, length))
                after = max(after, off + length)
        self.end = params_end + after
        if self.end > len(data):
            raise FormatError(f"its resources run {self.end - len(data)} bytes past the end of the file")

    def params(self, data: bytes) -> dict:
        """{parameter name: value}. The hint beside each value is display text and is not read."""
        out = {}
        for i in range(self.count):
            base = self.start + HEADER + RECORD * i
            name = data[base + 4:base + 36].split(b"\x00")[0].decode("latin-1", "replace")
            if name:
                out[name] = struct.unpack_from("<f", data, base)[0]
        return out


def layers(data: bytes) -> list:
    """Every layer in the file, found by walking the magic. Raises if the file does not account for itself."""
    out, at = [], 0
    while at < len(data):
        layer = Layer(data, at)
        out.append(layer)
        if layer.end <= at:                      # a zero-length layer would loop for ever
            raise FormatError(f"a layer at offset {at} says it is empty")
        at = layer.end
    if not out:
        raise FormatError("empty file")
    if at != len(data):
        raise FormatError(f"{at - len(data) if at > len(data) else len(data) - at} bytes unaccounted for")
    return out


def read_qpat(data: bytes, path: str = "") -> list:
    """A `.qpat` as ONE Patch. A multi-layer patch is one sound played in layers or a split, not two sounds.

    The attributes go in `tags`, which is what the type guess reads; the author and the bank go in
    `meta_tags`, which it does not - they are worth searching for and say nothing about whether a sound is a
    pad or a lead, and a bank called "Community Patches" has no business deciding that.
    """
    ls = layers(data)
    first = ls[0]
    name = first.name or os.path.splitext(os.path.basename(path))[0]
    meta = [x for x in (first.author, first.bank) if x]
    p = Patch(synth="iridium", name=name, data=data, sound_hash=sha(data), fmt="patch",
              tags=list(first.attrs), kind="sound")
    p.meta_tags = meta
    p.layers = len(ls)
    p.version = first.version
    return [p]


def describe(data: bytes) -> str:
    """One line about a patch, for a log or a problem report."""
    ls = layers(data)
    bits = [f"{ls[0].name!r}", f"v{ls[0].version}", f"{ls[0].count} parameters"]
    if len(ls) > 1:
        bits.append(f"{len(ls)} layers")
    res = [RESOURCE_KINDS.get(k, f"resource {k}") for k, _o, _l in ls[0].resources]
    if res:
        bits.append("with " + ", ".join(res))
    return ", ".join(bits)
