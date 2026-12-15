"""Normalizing the MPC's drum programs to one note map, and keeping track of it (1.33).

Nigel, 8 December 2026: *the MPC is a drum machine (no sequencing) and sample player*. The Deluge keeps the
sequencer; the MPC receives notes and makes the sound. So a note number is the contract between the two
instruments, and the problem this module solves is that Akai does not keep a contract: every drum program on
the card arrives with its own pad-to-note map, so one pattern plays the kick on one kit and a rim shot on the
next.

**What it changes, and what it does not.** A drum program is a list of samples plus, for each, the pad it sits
on and the note that pad answers. This module rewrites *only the note each pad answers*. It never moves a
sample between pads, never touches a level, tuning or loop point, and never re-serialises the file: the notes
are patched in place and every other byte is carried over. A normalized kit sounds exactly as it did; it just
answers `standards` "MPC" (named "MPC DRUMS-2" until 1.33.2) instead of whatever Akai shipped.

**Three containers, two of them sharing one envelope.** Proven on Nigel's own content, 8 December 2026:

    .xtd   gzip, then a five-line text header and JSON. The map is at data.program.padNoteMap.noteForPad,
           128 entries keyed "value0".."value127" — so pads are ZERO-based there.
    .xpm   (MPC 3 desktop) the same envelope, header "SerialisableProgramData", map one level up at
           data.padNoteMap.
    .xpm   (older expansions: F9 Neptune, Techno) plain XML. <PadNoteMap> holds 128 <PadNote number="N">
           elements with a <Note> child, and N is ONE-based.

The JSON must never go through `json.dumps`: Akai writes `0.49900054931640625` and Python writes `...627`, so
a re-serialised file differs from the original in thousands of places that have nothing to do with the map.
Both JSON forms are patched as text.

**A missing voice is parked, not dropped.** Nigel, 8 December 2026: *The whole goal is to avoid the wrong
instrument being sounded.* A kit with no ride gets the ride's note put on a high empty pad, so a pattern's ride
row makes no sound rather than firing a crash. Every other pad keeps its own note where that note is still
free, and takes one from the spare pool otherwise, so the map stays a bijection over 0-127 and nothing the MPC
reads is ever ambiguous.

**A kit with no kick is refused.** `standards.CRITICAL` names the kick as the voice whose loss stops a send,
and the same rule holds here: if nothing on the pads reads as a kick, the kit is listed with its reason and
left alone. Of the 450 programs in Nigel's library, nine were refused for this.

**Normalizing does not bring a kit into the library.** It stays Akai's file in Akai's folder. Kits otherwise
either writes its own sources or writes `Songs\\<song ID>`; this is a third thing, and `record.py`'s note of
what was done is the only trace the library keeps. The originals are kept — in the library, not on the card,
because a backup that lives on the card it protects dies with it.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re

from sm import marker, trash
from sm.patterns import standards
from sm.samples.library import types as stypes, typereg

# The standard this module writes. Nigel's own standards.json wins for a name it also holds, so the numbers
# can be corrected without a release — but see the note in standards.py: correcting them means rewriting the
# kits too, because the numbers are already in the files.
STANDARD = "DRUMS-3"      # 1.57: what a kit is converted TO - by moving its sounds, `mpcmove.MovePlan`
OLD_STANDARD = "MPC"      # 1.33-1.56: the note-map normalization this module's own Plan still writes. Kits
                          # recorded with it are read by it; nothing new is written in it from the window

XTD = ".xtd"
XPM = ".xpm"
PROGRAMS = (XTD, XPM)

# ------------------------------------------------------------------ the containers
# The ACVS envelope: five lines, then the JSON. The fifth names the PLATFORM THAT WROTE THE FILE, so Akai's
# expansions (built on Windows) say `Windows` and anything the MPC itself saves says `Linux` — the instrument
# runs Linux. Splitting on the literal word "Windows" therefore made every file the MPC wrote unreadable,
# which is exactly the file a song kit will be. Proven 9 Dec 2026: his projects read
# `ACVS / 3.10.1.12 / SerialisableProjectData / json / Linux` and Akai's programs
# `ACVS / 0.1.0.995 / SerialisableTrackData / json / Windows`. Split on the envelope's own shape instead, and
# never on a list of platform names, which would need a release every time Akai ships on another one.
_ACVS = "ACVS"
_BODY_AT = "\n{"
# Scoped to the block's own braces rather than to a newline: noteForPad holds nothing but scalars, and a
# program whose JSON is written without indentation would otherwise read as having no map at all.
_NOTE_FOR_PAD = re.compile(r'"noteForPad"\s*:\s*\{[^{}]*\}', re.S)
_VALUE = re.compile(r'"value(\d+)"\s*:\s*(\d+)')

_XML_MAP = re.compile(r"<PadNoteMap>.*?</PadNoteMap>", re.S)
_XML_PADNOTE = re.compile(r'(<PadNote number="(\d+)">\s*<Note>)(\d+)(</Note>)', re.S)
_XML_INSTRS = re.compile(r"<Instruments>.*?</Instruments>", re.S)
_XML_INSTR = re.compile(r'<Instrument number="(\d+)">(.*?)</Instrument>', re.S)
_XML_SAMPLE = re.compile(r"<SampleName>([^<]*)</SampleName>")
# A program's OWN name, which the MPC puts on the track. One per file in each container; proven on Nigel's
# card 10 Dec 2026 — `<ProgramName>` appears exactly once in the XML, and in the JSON the program's name is
# the first `"name"` of 43 (standalone .xpm) or 298 (Akai .xtd). Position is never trusted on its own: the
# writer below parses the file for the name it expects and patches only that exact text.
_XML_PROGNAME = re.compile(r"(<ProgramName>)([^<]*)(</ProgramName>)")
_JSON_NAME = re.compile(r'("name"\s*:\s*")((?:[^"\\]|\\.)*)(")')

class Unreadable(Exception):
    """The file is not a drum program this module knows how to read."""


EXPANSION = "Expansion.xml"          # Akai's own manifest, at the root of every pack
# Folders whose contents belong to one program or one project, never to the kit library. Three suffixes,
# one per thing that can own audio, and **all three were learned the hard way**:
#   _[TrackData]    an MPC 3 DESKTOP drum program's samples, bound to it by name (bench check 39: rename
#                   one without the other and the kit loads silent)
#   _[ProjectData]  a project's samples (1.33.6: a program in one belongs to a song, so rewriting it
#                   changes that song)
#   _[ProgramData]  a program saved on the INSTRUMENT (10 Dec 2026, from Nigel's `ZZ99 Bench Kit` bench
#                   save). Akai's support article names the first two and not this one, because it only
#                   documents desktop saves; a standalone save writes `.xpm` plus this folder beside it.
#                   Today it holds only WAVs, so a walk that entered it would find no programs and do no
#                   harm — but that is luck, not design, and it is the same shape as the SM_TRASH gap that
#                   cost a release the night before.
DATA_FOLDERS = ("_[TrackData]", "_[ProjectData]", "_[ProgramData]")


class Pack:
    """What a pack says about itself, read from its `Expansion.xml`.

    1.33.6. The pack used to be `basename(dirname(program))`, which is not the pack: Akai nests, so
    `Infinite Escape - MPC Expansion\\Drums\\Kit.xtd` called its pack "Drums" - and so did Lone Forest's, which
    let two packs collide on one record key. 74 of Nigel's records were filed under a pack called "Drums".

    `pid` is the key and comes from `<identifier>`, which is unique across all 20 of his packs. `title` is for
    display and is NOT unique - `MPC Demos and Templates` and its 2026 edition declare the same title in
    different folders - so it must never be the key. `sep` is the separator Akai uses in kit names, which is
    what makes `HipHop-Kit-F9 Belmont Kit 98` readable as <genre>-<type>-<name>.
    """

    __slots__ = ("pid", "title", "folder", "sep", "vendor")

    def __init__(self, pid: str, title: str, folder: str, sep: str = "-", vendor: str = ""):
        self.pid, self.title, self.folder, self.sep, self.vendor = pid, title, folder, sep, vendor

    @property
    def genre_sep(self) -> str:
        return self.sep or "-"

    def genre_of(self, name: str) -> str:
        """The genre Akai put at the front of a kit's name, or "" when it carries none.

        361 of Nigel's 432 kits have one; the other 71 start with the type word (`Kit-SFM 808 Classy 124`) and
        get nothing rather than a guess.
        """
        stem = os.path.splitext(name)[0]
        parts = stem.split(self.genre_sep)
        if len(parts) < 2:
            return ""
        first = parts[0].strip()
        return "" if not first or first.lower() in TYPE_WORDS else first


TYPE_WORDS = {"kit", "multi", "synth", "bass", "keys", "perc", "fx"}   # a name that starts with the TYPE


def pack_at(folder: str) -> "Pack | None":
    """The pack rooted at `folder`, or None when there is no manifest there."""
    path = os.path.join(folder, EXPANSION)
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            s = f.read()
    except OSError:
        return None

    def tag(t: str) -> str:
        m = re.search(r"<%s>(.*?)</%s>" % (t, t), s, re.S)
        return m.group(1).strip() if m else ""

    pid, title = tag("identifier"), tag("title")
    name = os.path.basename(os.path.normpath(folder))
    if not pid:                                  # a manifest with no identifier: fall back to the folder
        pid = "folder:" + name
    return Pack(pid, title or name, name, tag("separator") or "-", tag("manufacturer"))


def pack_for(path: str, root: str, cache: dict | None = None) -> Pack:
    """The pack a program belongs to: the nearest folder at or above it carrying an `Expansion.xml`.

    With no manifest anywhere above it the pack is the program's own parent folder, keyed `folder:<name>` so
    it can never be confused with a real identifier. That parent folder is what the record always used, and
    it was only ever wrong because it was used even when a manifest sat above it: Akai's nesting turned
    `Infinite Escape - MPC Expansion/Drums/` into a pack called "Drums". With the manifest taking priority the
    fallback is just a stable name for a loose folder, which is all it needs to be.
    """
    cache = cache if cache is not None else {}
    here = os.path.dirname(os.path.abspath(path))
    stop = os.path.abspath(root)
    chain = []
    while True:
        if here in cache:
            got = cache[here]
            for c in chain:
                cache[c] = got
            return got
        got = pack_at(here)
        if got is not None:
            for c in chain + [here]:
                cache[c] = got
            return got
        chain.append(here)
        up = os.path.dirname(here)
        if here == stop or up == here or not here.startswith(stop):
            break
        here = up
    near = os.path.basename(os.path.dirname(os.path.abspath(path)))
    got = Pack("folder:" + near, near, near)
    for c in chain:
        cache[c] = got
    return got


def is_program(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in PROGRAMS


def _read_text(path: str) -> tuple[str, str, bool]:
    """(head, body, is_xml). head is "" for XML; body is the part the patchers work on."""
    ext = os.path.splitext(path)[1].lower()
    if ext == XPM:
        with open(path, "rb") as fh:
            first = fh.read(5)
        if first.startswith(b"<?xml") or first.startswith(b"<MPCV"):
            with open(path, encoding="utf-8") as fh:
                return "", fh.read(), True
    try:
        raw = gzip.open(path, "rb").read().decode("utf-8")
    except OSError as e:                                    # not gzip, and not the XML we recognise
        raise Unreadable(f"not a program this app can read ({e})") from e
    if not raw.startswith(_ACVS):
        raise Unreadable("no ACVS header")
    at = raw.find(_BODY_AT)                                 # no header line holds a brace
    if at < 0:
        raise Unreadable("no Akai header line")
    at += 1                                                 # the newline belongs to the head
    head = raw[:at]
    if "\njson\n" not in head:
        raise Unreadable(f"the header does not say json ({head.splitlines()[2:4]})")
    return head, raw[at:], False


def _write_text(path: str, head: str, body: str, is_xml: bool) -> None:
    if is_xml:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(body)
        return
    # mtime 0 so the same input gives the same bytes out; nothing reads a gzip timestamp here.
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write((head + body).encode("utf-8"))


# ------------------------------------------------------------------ reading a program
def pads_of(path: str) -> dict[int, str]:
    """pad number (1-based, as the MPC shows it) -> the pad's first named sample.

    A pad whose layers name no file is an empty pad and is left out, which is what makes it available for
    parking a missing voice's note.
    """
    head, body, is_xml = _read_text(path)
    pads: dict[int, str] = {}
    if is_xml:
        block = _XML_INSTRS.search(body)
        if not block:
            raise Unreadable("no <Instruments> section")
        for m in _XML_INSTR.finditer(block.group(0)):
            for s in _XML_SAMPLE.finditer(m.group(2)):
                if s.group(1).strip():
                    pads[int(m.group(1))] = s.group(1).strip()
                    break
        return pads
    # JSON: parse it to READ. Parsing is only dangerous on the way out — `json.dumps` would rewrite Akai's
    # float spellings — so the patchers below work on text and nothing ever goes back through the encoder.
    # The instruments are in pad order, so index i is pad i+1.
    try:
        data = json.loads(body)["data"]
    except (ValueError, KeyError) as e:
        raise Unreadable(f"the program's JSON would not read ({e})") from e
    prog = data.get("program", data)
    try:
        instruments = prog["drum"]["instruments"]
    except (KeyError, TypeError) as e:
        raise Unreadable("no drum instruments — not a drum program") from e
    for i, inst in enumerate(instruments):
        for layer in inst.get("layersv") or []:
            name = (layer.get("sampleName") or "").strip()
            if name:
                pads[i + 1] = name
                break
    return pads


def current_notes(path: str) -> list[int]:
    """The pad-to-note map as it stands: 128 notes, indexed by pad-1."""
    head, body, is_xml = _read_text(path)
    if is_xml:
        block = _XML_MAP.search(body)
        if not block:
            raise Unreadable("no <PadNoteMap>")
        got = {int(m.group(2)): int(m.group(3)) for m in _XML_PADNOTE.finditer(block.group(0))}
        if sorted(got) != list(range(1, 129)):
            raise Unreadable(f"<PadNoteMap> holds {len(got)} pads, expected 128")
        return [got[p] for p in range(1, 129)]
    block = _NOTE_FOR_PAD.search(body)
    if not block:
        raise Unreadable("no noteForPad block")
    got = {int(m.group(1)): int(m.group(2)) for m in _VALUE.finditer(block.group(0))}
    if sorted(got) != list(range(128)):
        raise Unreadable(f"noteForPad holds {len(got)} pads, expected 128")
    return [got[i] for i in range(128)]                     # value0 is pad 1


# ------------------------------------------------------------------ which pad is which voice
# The word lists belong to Nigel's sample-type registry, not to this module (1.28: "It would be ideal if I
# could manage this list instead of constantly changing the app"). So a pad's voice is whatever
# `types.guess` makes of its sample name, mapped through the registry's own voice field. Akai's naming —
# `<Genre>-<Type>-<name>`, with the type abbreviated to Kik, Snr, Clp, Prc — is read correctly by the
# registry already, because 1.28 taught it short forms and 1.31.2 checked it against `RnB-Kik-Deep1`.
#
# Two rules stay here, because they are about a KIT rather than about a sample, and no list of words can
# express them:
#   1. Hats. A kit usually ships "Hat1" and "Hat2" with nothing saying which is closed. Across the 27 kits
#      whose names did say, the lower pad was the closed hat every time, so that is the fallback.
#   2. Toms. The registry has one Tom type on purpose (1.27: of 829 toms only 28 say high, mid or low), so a
#      pitch word in the name decides when there is one, and otherwise several toms fill low, mid, high in
#      pad order — low first, because a kit with one tom is far more often a floor tom than a rack tom.
_PITCH = (
    ("tomh", re.compile(r"\b(hi|high|hat tom|rack)\b")),
    ("tomm", re.compile(r"\b(mid|middle|med|medium)\b")),
    ("toml", re.compile(r"\b(lo|low|floor|deep)\b")),
)
def _tom_score(name: str):
    """A tom's stated pitch: 0 low .. 4 high, or None when its name says none. "Mid Low" is 1, "Mid Hi" 3."""
    low = name.lower()
    hi, mid, lo = (rx.search(low) for _v, rx in _PITCH)
    if mid and hi:
        return 3
    if mid and lo:
        return 1
    if hi:
        return 4
    if mid:
        return 2
    if lo:
        return 0
    return None


_SAYS_CLOSED = re.compile(r"\b(cl|clsd|closed|tight|tip|shut)\b")
_SAYS_OPEN = re.compile(r"\b(op|opn|open|loose)\b")


def _voice_of_type() -> dict[str, str]:
    """type name -> voice, from the registry (so Nigel's edits to the list reach this module)."""
    return {name: voice for voice, name in typereg.voices().items()}


# The registry keeps three drum types with no voice of their own, on purpose (1.27: Hat, Cymbal and Tom stay
# the general buckets for a name that doesn't say which). A bucket is not a dead end here — it is a pad whose
# voice has to be settled by position instead of by name, which is what the two rules above are for:
#   Hat    -> the hats list, closed or open by name, else by pad order
#   Cymbal -> the ride. Nigel, 8 December 2026: *unlabelled cymbals make ride*. A crash is the louder mistake
#             to make, and a kit that has a real crash almost always says "crash" in the name.
# Other drums stays a dead end: it is the bucket for a drum the registry could not place at all.
BUCKET_HAT = stypes.HAT
BUCKET_CYMBAL = "Cymbal"


def _guess_voice(sample: str, by_type: dict[str, str]) -> str:
    """The drum voice a pad's sample fills, "" when its type fills none, or a bucket name to settle later."""
    # types.guess wants a library-looking path and drops the top folder, so give it a throwaway one.
    found, _loop, _why = stypes.guess("x/" + sample + ".wav")
    for t in found:
        if t in by_type:
            return by_type[t]
    for t in found:
        if t in (BUCKET_HAT, BUCKET_CYMBAL):
            return t
    return ""


def classify(pads: dict[int, str]) -> tuple[dict[str, int], list[str]]:
    """(voice -> pad, notes about how it was decided).

    The lowest pad wins when two pads read as the same voice: a kit's main kick sits below its alternates.
    """
    by_type = _voice_of_type()
    found: dict[str, list[int]] = {}
    hats, toms, kicks, why = [], [], [], []
    for pad in sorted(pads):
        name = pads[pad].lower()
        voice = _guess_voice(pads[pad], by_type)
        if voice in ("chat", "ohat", BUCKET_HAT):
            # a named closed or open hat still goes through the hats rule, so that two pads both named
            # "closed" cannot both claim chat and leave ohat silent
            hats.append((pad, name, "" if voice == BUCKET_HAT else voice))
            continue
        if voice == BUCKET_CYMBAL:
            found.setdefault("ride", []).append(pad)
            why.append("an unnamed cymbal taken as the ride")
            continue
        if voice == "tomm":
            toms.append((pad, name))
            continue
        if voice in ("kick", "kick2"):
            kicks.append(pad)
            continue
        if voice:
            found.setdefault(voice, []).append(pad)

    # 0. kicks, before anything else, because the kick is the voice that decides whether the kit can be
    # normalized at all. The registry is right that "Kick2" means a rumble — its Rumble type claims the
    # phrase, and narrow types sit above broad ones on purpose — but a KIT's lowest kick-family pad is its
    # kick whatever it is called. F9's Townhouse ships one kick, named "Townhouse Kick2"; reading that as a
    # rumble refused the whole kit for having no kick. So position decides here, and the name only decides
    # which of two kicks is the deeper one.
    if kicks:
        found.setdefault("kick", []).append(kicks[0])
        if len(kicks) > 1:
            found.setdefault("kick2", []).append(kicks[1])
            why.append("two kicks, the lower pad taken as the kick")

    # 1. hats. A pad the registry typed outright as closed or open counts as named, and so does one whose
    # name carries a word for it — Akai writes both "Hat-…ClHat" and "ClosedHat-…".
    def says(pad, name, voice):
        if voice == "chat" or _SAYS_CLOSED.search(name):
            return "chat"
        if voice == "ohat" or _SAYS_OPEN.search(name):
            return "ohat"
        return ""

    named = [(p, says(p, n, v)) for p, n, v in hats if says(p, n, v)]
    if named:
        for pad, voice in named:
            found.setdefault(voice, []).append(pad)
        rest = sorted(p for p, n, v in hats if not says(p, n, v))
        for voice in ("chat", "ohat"):                       # an unnamed hat fills whichever is still empty
            if voice not in found and rest:
                found.setdefault(voice, []).append(rest.pop(0))
        why.append("hats from their names")
    elif len(hats) >= 2:
        order = sorted(p for p, _n, _v in hats)
        found.setdefault("chat", []).append(order[0])
        found.setdefault("ohat", []).append(order[1])
        why.append("hats by pad order, lower pad closed")
    elif hats:
        found.setdefault("chat", []).append(hats[0][0])
        why.append("one hat, taken as closed")

    # 2. toms. A pitch word decides. For each pitch, the tom whose name is NEAREST it wins - "Low" before "Mid
    # Low" for the low tom, "High" before "Mid Hi" for the high one - and pad order breaks a tie only between
    # equals, which is the whole of the old rule for the single-word names nearly every kit uses. Both are
    # stable under the DRUMS-3 move: the winner lands on bank A, below the bank-B pad its rival goes to.
    # What was not (1.57.2): a "Mid Low" that lost the mid tom FELL THROUGH to the low tom, and only a tom whose
    # name says no pitch at all may fill by pad order - so five of Nigel's 491 read one way before their sounds
    # moved and another after, and F9 Mercury put "Tom Mid Low" on the low pad with "Tom Low" sent to bank B.
    placed = set()
    taken: set = set()
    targets = {"toml": 0, "tomh": 4, "tomm": 2}
    for voice in ("toml", "tomh", "tomm"):
        rx = dict(_PITCH)[voice]
        cands = [(abs(_tom_score(n) - targets[voice]), pad) for pad, n in toms
                 if pad not in taken and rx.search(n.lower())]
        if cands:
            _d, pad = min(cands)
            found.setdefault(voice, []).append(pad)
            taken.add(pad)
            placed.add(voice)
    rest = sorted(p for p, n in toms if _tom_score(n) is None)
    for voice, pad in zip(("toml", "tomm", "tomh"), rest):
        if voice not in placed:
            found.setdefault(voice, []).append(pad)
            placed.add(voice)
    if toms:
        why.append("toms by the pitch their names state, nearest first, then low to high in pad order")

    return {v: min(ps) for v, ps in found.items() if ps}, why


# ------------------------------------------------------------------ planning the new map
def notes_of_standard(name: str = "") -> dict[str, int]:
    """voice -> note, from the standards registry, so Nigel's standards.json reaches this module."""
    name = name or STANDARD
    std = standards.load("").get(name) or standards.BUILT_IN[name]
    return dict(std.get("places") or {})


def mpc_notes() -> dict[str, int]:
    """The 1.33 MPC standard's notes - what this module's own note-map Plan writes and reads."""
    return notes_of_standard(OLD_STANDARD)


def plan_notes(by_voice: dict[str, int], current: list[int], pads: dict[int, str],
               notes: dict[str, int] | None = None) -> tuple[list[int], list[str]]:
    """(the 128 new notes indexed by pad-1, the voices parked silent).

    Raises ValueError when there are not enough empty pads to park the missing voices — which cannot happen
    with 128 pads and fourteen voices, but is checked rather than assumed.
    """
    notes = notes or mpc_notes()
    want = {pad: notes[v] for v, pad in by_voice.items() if v in notes}
    missing = [v for v in notes if v not in by_voice]
    empty = [p for p in range(128, 0, -1) if p not in pads and p not in want]
    if len(empty) < len(missing):
        raise ValueError("not enough empty pads to park the missing voices")
    for voice, pad in zip(missing, empty):
        want[pad] = notes[voice]

    taken, new = set(want.values()), {}
    for pad in range(1, 129):
        if pad in want:
            new[pad] = want[pad]
            continue
        mine = current[pad - 1]
        if mine not in taken:                               # a pad keeps its own note when it still can
            new[pad] = mine
            taken.add(mine)
    spare = sorted(set(range(128)) - set(new.values()))
    for pad in range(1, 129):
        if pad not in new:
            new[pad] = spare.pop(0)
    out = [new[p] for p in range(1, 129)]
    if sorted(out) != list(range(128)):
        raise ValueError("the new note map is not a bijection over 0-127")
    return out, missing


# ------------------------------------------------------------------ writing it
def patch(body: str, notes: list[int], is_xml: bool) -> str:
    """The body with its note map replaced and nothing else touched."""
    if is_xml:
        block = _XML_MAP.search(body)
        if not block:
            raise Unreadable("no <PadNoteMap>")
        old = block.group(0)
        if body.count(old) != 1:
            raise Unreadable("<PadNoteMap> is not unique")
        seen = []

        def one_xml(m):
            pad = int(m.group(2))
            seen.append(pad)
            return m.group(1) + str(notes[pad - 1]) + m.group(4)

        new = _XML_PADNOTE.sub(one_xml, old)
        if sorted(seen) != list(range(1, 129)):
            raise Unreadable(f"patched {len(seen)} pads, expected 128")
        return body.replace(old, new, 1)

    block = _NOTE_FOR_PAD.search(body)
    if not block:
        raise Unreadable("no noteForPad block")
    old = block.group(0)
    if body.count(old) != 1:
        raise Unreadable("the noteForPad block is not unique")
    seen = []

    def one_json(m):
        i = int(m.group(1))
        seen.append(i)
        return '"value%d": %d' % (i, notes[i])

    new = _VALUE.sub(one_json, old)
    if sorted(seen) != list(range(128)):
        raise Unreadable(f"patched {len(seen)} pads, expected 128")
    return body.replace(old, new, 1)


def _blank_map(body: str, is_xml: bool) -> str:
    """The body with the map's contents removed, for the differ-only-here check."""
    if is_xml:
        return _XML_MAP.sub("<PadNoteMap/>", body)
    return _NOTE_FOR_PAD.sub('"noteForPad": {}', body)


def sha1(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class Plan:
    """What normalizing one program would do. Nothing is written until `write` is called."""

    def __init__(self, path: str, pack: str = "", pack_id: str = "", genre: str = ""):
        self.path = path
        self.pack = pack or os.path.basename(os.path.dirname(path))
        # 1.33.6: the record's key, and NOT the display name - two packs can declare the same title.
        # With no identifier supplied the pack is a folder rather than a declared pack, and it is keyed
        # `folder:<name>` so it can never be mistaken for an identifier - the same spelling `pack_for` uses,
        # so a Plan built by hand and one resolved from disk agree on the key.
        self.pack_id = pack_id or ("folder:" + self.pack if self.pack else "")
        self.genre = genre
        self.standard = OLD_STANDARD        # 1.57: the note-map normalization writes the old MPC notes
        self.name = os.path.basename(path)
        self.problem = ""
        self.by_voice: dict[str, int] = {}
        self.missing: list[str] = []
        self.why: list[str] = []
        self.notes: list[int] = []
        self.pads: dict[int, str] = {}
        try:
            self.pads = pads_of(path)
            current = current_notes(path)
        except (Unreadable, OSError) as e:
            self.problem = str(e)
            return
        self.by_voice, self.why = classify(self.pads)
        for voice in standards.CRITICAL:
            if voice not in self.by_voice:
                self.problem = f"no {standards.VOICE_LABELS.get(voice, voice).lower()}"
                return
        try:
            self.notes, self.missing = plan_notes(self.by_voice, current, self.pads)
        except ValueError as e:
            self.problem = str(e)

    @property
    def ok(self) -> bool:
        return not self.problem and bool(self.notes)

    @property
    def filled(self) -> int:
        return len(self.by_voice)

    def map_of(self) -> dict[str, int]:
        """voice -> pad, for the record and for the plan dialog."""
        return dict(self.by_voice)

    def write(self, dest: str = "") -> str:
        """Write the normalized program, to `dest` or over the original. Returns the path written.

        Every check is made against the built text before anything reaches the disk: the map must read back
        as planned and be a bijection, and the file must differ from the original nowhere but inside the map.
        """
        if not self.ok:
            raise ValueError(f"{self.name}: {self.problem or 'nothing to write'}")
        head, body, is_xml = _read_text(self.path)
        out = patch(body, self.notes, is_xml)
        if _blank_map(out, is_xml) != _blank_map(body, is_xml):
            raise ValueError(f"{self.name}: something outside the note map changed")
        if is_xml:
            before, after = _XML_INSTRS.search(body), _XML_INSTRS.search(out)
            if (before and before.group(0)) != (after and after.group(0)):
                raise ValueError(f"{self.name}: the <Instruments> section changed")
        dest = dest or self.path
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        _write_text(dest, head, out, is_xml)
        back = current_notes(dest)
        if back != self.notes:
            raise ValueError(f"{self.name}: the map read back differently from what was planned")
        return dest


def _program_obj(data: dict) -> dict:
    """The program inside a parsed file, whichever shape the container uses.

    `SerialisableTrackData` (Akai's `.xtd`, and the `.xpm` their desktop writes) wraps it: `data.program`.
    `SerialisableProgramData` — what the INSTRUMENT writes on a standalone save — is the program itself, so
    the fields sit directly on `data`. Proven on both, 10 Dec 2026.
    """
    inner = data.get("program")
    return inner if isinstance(inner, dict) else data


def program_name(path: str) -> str:
    """The name the kit carries INSIDE it — what the MPC shows on the track.

    Not the file name. The 1.37 rename renamed files only, so every one of Nigel's 454 kits browsed as
    `TMMP002 Astral F#m 135.xpm` and loaded as `Techno-Kit-Astral F#m 135` (his report, 10 Dec 2026: *the
    track name for the kit shows the old name, not the new one*).

    **A `SerialisableTrackData` file carries TWO names** — `data.name` for the track and
    `data.program.name` for the program — and on all of Akai's they hold the same string. A
    `SerialisableProgramData` file, which is what the instrument saves, is the program itself and carries
    one. This returns the program's, which is the one that is always there.
    """
    head, body, is_xml = _read_text(path)
    if is_xml:
        m = _XML_PROGNAME.search(body)
        return _xml_unescape(m.group(2) if m else "").strip()
    data = json.loads(body).get("data") or {}
    return str(_program_obj(data).get("name") or "").strip()


def set_program_name(path: str, new_name: str) -> str:
    """Set every name this file carries for the kit. Returns the name it had. **Text, never re-serialised.**

    Same rule as the note map: `json.dumps` rewrites Akai's `0.49900054931640625` as `...627`, so a
    re-encoded program differs in thousands of places that have nothing to do with the change.

    Two names in a `SerialisableTrackData` file (the track's and the program's) and one in a
    `SerialisableProgramData`. **A third `"name"` can hold the same string and must not change**: Akai
    names the track's arrangement clip after the kit too (`data.arrangementClipMap[0].value.name`), which
    1.42.0 renamed along with the other two and was refused by the check below on 118-plus of Nigel's kits.
    So each field is patched where it lives — the first `"name"` inside the object that owns it — and the
    rest of the body is not searched at all.

    Whatever the patch does, the result is PROVED before anything is written: parse the file, apply the
    intended change to that parsed copy, parse the patched text, and require the two to be equal. That is
    what caught the clip, and it is why a wrong anchor can only refuse the write, never corrupt the file.
    The whole-body replace is kept as a fallback for a shape the anchors miss, under the same proof.

    **Position is never the test**, only a candidate the proof then accepts or rejects. Trusting an offset
    or a name as evidence in itself is how 1.41.2 adopted 33 of Akai's own files.
    """
    head, body, is_xml = _read_text(path)
    was = program_name(path)
    if was == new_name:
        return was                                       # nothing to do, and no write
    if is_xml:
        if not _XML_PROGNAME.search(body):
            raise Unreadable("no <ProgramName> to set")
        out = _XML_PROGNAME.sub(lambda m: m.group(1) + _xml_escape(new_name) + m.group(3), body, count=1)
    else:
        want = json.loads(body)
        data = want.get("data") or {}
        prog = _program_obj(data)
        if prog.get("name") != was:
            raise Unreadable("the program's name is not where it was read from")
        prog["name"] = new_name
        owners = ['"program": {'] if prog is not data else ['"data": {']
        if data is not prog and data.get("name") == was:
            data["name"] = new_name                      # the track's own name, same string on all of Akai's
            owners.append('"data": {')
        pat = '"name": "' + json.dumps(was)[1:-1] + '"'
        if pat not in body:
            raise Unreadable("the program's name is not written the way this patch expects")
        rep = '"name": "' + json.dumps(new_name)[1:-1] + '"'
        out = _patch_names(body, owners, pat, rep)
        if out is None or json.loads(out) != want:
            # The anchors missed this shape. Try the blunt instrument, under the same proof.
            out = body.replace(pat, rep)
            if json.loads(out) != want:
                raise Unreadable("patching the name changed something else")
    _write_text(path, head, out, is_xml)
    if program_name(path) != new_name:                   # read it back off the disk, as a send does
        raise Unreadable("the name did not survive the write")
    return was


def _patch_names(body: str, owners: list, pat: str, rep: str) -> str | None:
    """Replace `pat` with `rep` once inside each object in `owners`, or None if any of them can't be found.

    An owner is the literal key that opens the object the field belongs to — `"program": {` — and the field
    is the first `pat` after it. Edits are applied from the end so earlier offsets stay valid. This looks
    for nothing else in the body, which is the point: a kit's name can appear in `"name"` fields that have
    nothing to do with what the MPC calls the track.
    """
    spots = []
    for owner in owners:
        at = body.find(owner)
        if at < 0:
            return None
        found = body.find(pat, at)
        if found < 0:
            return None
        spots.append(found)
    if len(set(spots)) != len(spots):                    # two owners resolving to one field: not our shape
        return None
    out = body
    for at in sorted(spots, reverse=True):
        out = out[:at] + rep + out[at + len(pat):]
    return out


def _xml_escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace('"', "&quot;").replace("'", "&apos;"))


def _xml_unescape(text: str) -> str:
    """The reader has to undo what the writer does, or a name with an ampersand never round-trips and
    `set_program_name`'s read-back check refuses its own write. `&amp;` is undone LAST, so `&amp;lt;`
    does not come back as `<`."""
    for entity, char in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&")):
        text = text.replace(entity, char)
    return text


def is_akai_default(notes: list[int]) -> bool:
    """Akai's untouched map: pad 1 answers 36 and the pads run chromatically up (*chromatic C1*).

    An MPC kit arrives this way and normalizing moves the notes off that run — the standard has gaps at 40,
    41, 44, 45 and 48 that a chromatic map cannot have — so a file still carrying it has not been normalized,
    whatever its name says.
    """
    return all(notes[i] == (i + 36) % 128 for i in range(16))


def looks_normalized(path: str) -> bool:
    """Whether this program's map is one the app (or a careful hand) would have written. Reads the file.

    1.41.2, and it is the check that was missing. Akai's installer put the Techno pack's 33 original
    programs back on Nigel's card on 9 Dec 2026; the names matched the by-hand backup folder, so
    `_adopt_by_hand` claimed all 33 and the record described Akai's untouched files as normalized work with
    an eleven-voice map. 220 voices across them answered the wrong note, and nothing said so.

    Two decisive tests, no heuristics and no thresholds:

      * the map is not Akai's own default, and
      * the pad holding the kick answers the kick's note — `standards.CRITICAL`, the same voice whose loss
        blocks a send and refuses a normalization.

    The kick alone is not enough: Akai's default starts at 36, which IS the kick's note, so on a chromatic
    map the kick is right by coincidence and everything above it is wrong. That coincidence is why this went
    unnoticed, and it is why the default test comes first.
    """
    notes = current_notes(path)
    if is_akai_default(notes):
        # 1.57: a chromatic map is ALSO what a DRUMS-3 kit has - the sounds moved, the map stayed Akai's.
        # So the sounds decide: in DRUMS-3 layout it is converted work; otherwise it is Akai's untouched kit.
        from sm.kits.library import mpcmove
        return mpcmove.is_drums3_layout(path)
    by_voice, _silent = classify(pads_of(path))
    want = mpc_notes()
    for voice in standards.CRITICAL:
        pad = by_voice.get(voice)
        if pad and notes[pad - 1] != want.get(voice):
            return False
    return True


def map_from_file(path: str) -> tuple[dict[str, int], list[str]]:
    """(voice -> pad, the voices parked silent), read out of a program that is already normalized.

    The opposite direction from `classify`: instead of asking what each pad's sample is, it asks which pad
    answers each voice's note and whether that pad has a sample on it. That is the only honest way to read a
    normalization back — a map written by an earlier version of the classifier placed different voices from
    the ones this version would place, and re-planning the file would describe the current code rather than
    the file in front of it.
    """
    notes, pads = current_notes(path), pads_of(path)
    by_voice, silent = {}, []
    # 1.57: which standard's notes to read by follows the map - Akai's chromatic one is DRUMS-3's
    want = notes_of_standard() if is_akai_default(current_notes(path)) else mpc_notes()
    for voice, note in want.items():
        try:
            pad = notes.index(note) + 1
        except ValueError:                                  # the note is not in this map at all
            silent.append(voice)
            continue
        if pad in pads:
            by_voice[voice] = pad
        else:
            silent.append(voice)
    return by_voice, silent


def _skip_built(root: str, here: str, dirs: list) -> list:
    """1.63: the card's top-level `Kits` folder holds the kits Nigel BUILT (`mpcbuild`). They are DRUMS-3 from
    the start and live in the library already; walked as Akai's, MPC kits… would offer to normalize them and
    the record would gain entries for files that are not Akai's. Only the top level is skipped - a pack may
    well have a folder of its own called Kits."""
    from . import mpcbuild
    return mpcbuild.skips_on_card(root, here, dirs)


def find_programs(folder: str, recurse: bool = True) -> list:
    """`[(path, Pack)]` for every drum program under `folder`. **Opens no program.**

    **The trash is not a source** (1.41.3). `SM_TRASH` was missing from these skips, so the 33 files the
    cleanup job moved there on 10 Dec 2026 — Akai's own programs, moved out precisely because they were
    never normalized — were found four minutes later and normalized where they lay. Nothing was lost (the
    kept originals hold Akai's bytes) but the record gained 33 entries for files in a bin. `trash.ALL`
    covers the old names too, which is why `trash.OLD` exists.

    1.40: the one walk every other finder is built on, so they cannot drift on what counts as a kit or what
    gets skipped — and, more to the point, the "look" half of the look/read split. Walking the card and
    resolving each pack costs a directory pass and one small `Expansion.xml` read per pack; *reading* the
    programs costs 454 file opens on an SD card, which is seconds. Separating them is what lets the window
    know how many kits there are before it starts, so it can show a progress bar instead of freezing with
    nothing to say - the 1.28.1 lesson, which `_adopt_by_hand` was still breaking by calling `plan_folder`
    on the UI thread every time the dialog opened.

    The skips are the ones that have each been paid for: the app's own folder (`marker.SKIP`, 1.33.5, where
    `MPC originals` lives - normalizing a backup overwrites the one thing Revert depends on), Akai's
    bracketed folders, and `_[TrackData]` / `_[ProjectData]` (1.33.6 - a program inside a project belongs to
    a song, not to the kit library).
    """
    out, cache = [], {}
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith("[")
                   and not any(d.endswith(x) for x in DATA_FOLDERS)
                   and d.lower() not in marker.SKIP
                   and d.upper() not in trash.ALL]
        dirs[:] = _skip_built(folder, here, dirs)
        for name in sorted(files):
            full = os.path.join(here, name)
            if is_program(full):
                out.append((full, pack_for(full, folder, cache)))
        if not recurse:
            break
    return out


def find_packs(folder: str) -> list:
    """Every pack under `folder`, read from its own `Expansion.xml`. **Opens no program.**

    The manifest walk, as `find_programs` is the program walk, and for the same reason: `mpcgenres_ui` and
    `mpcpacks_ui` both need the packs, and two copies of this loop are two chances for the skips to drift
    apart — which is exactly how 1.33.5 and 1.33.8 each came back offering a backup as live work.

    20 manifests instead of 454 programs, which is the 1.34.2 lesson in one line: the separator and the kind
    are per PACK, so resolving them through `plan_folder` paid 454 file opens for 20 answers.
    """
    out, seen = [], set()
    for here, dirs, _files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith("[")
                   and not any(d.endswith(x) for x in DATA_FOLDERS)
                   and d.lower() not in marker.SKIP
                   and d.upper() not in trash.ALL]
        dirs[:] = _skip_built(folder, here, dirs)
        pack = pack_at(here)
        if pack is not None and pack.pid not in seen:
            seen.add(pack.pid)
            out.append(pack)
    return out


def program_paths(folder: str) -> dict:
    """`{file name: path}` for every drum program under `folder` — no pack resolution, nothing opened.

    1.33.9. `_rekey_record` needs to know whether a rebuild could actually do anything before it offers one,
    and the only entry it can re-file is one whose program it can still find AND whose key names the wrong
    pack. Testing "this entry has no pack_id" instead offered the rebuild for ever on thirteen of Nigel's:
    ten are programs inside Akai demo projects, which `plan_folder` rightly skips from 1.33.6, so no rebuild
    will ever reach them; three came from `adopt`, whose keys were right all along.

    The paths are what makes the test exact rather than a guess at the shape of a key — the caller asks the
    disk for each one's identifier. Same skips as `plan_folder`, so the two agree on what a kit is.
    """
    out = {}
    for full, _pack in find_programs(folder):
        out.setdefault(os.path.basename(full), full)
    return out


def program_keys(folder: str) -> dict:
    """`{record key: path}` for every drum program under `folder` — the pack resolved, nothing parsed.

    1.36. `program_paths` keys on the file NAME, and 32 of Nigel's kits are the same name in two packs, so
    one of each pair is lost to `setdefault`. The rename has to find the exact file an entry means, and the
    record's key (`<pack identifier>/<name>`) is the only thing that tells them apart. `pack_for` caches each
    manifest, so this still costs a directory walk and twenty small reads, not a pass over 453 programs.
    """
    out = {}
    for full, pack in find_programs(folder):
        out.setdefault(pack.pid + "/" + os.path.basename(full), full)
    return out


def plan_folder(folder: str, recurse: bool = True) -> list[Plan]:
    """A Plan for every drum program under `folder`, deepest name order, reading nothing else.

    **The app's own folder is skipped** (`marker.SKIP`, 1.33.5), and that is not housekeeping: `MPC
    originals` lives inside it, holding the un-normalized copy of every program the app has rewritten.
    Walking into it offers each BACKUP as a kit to normalize, and normalizing a backup overwrites the one
    thing Revert depends on. The old marker names are skipped too, for the reason they always are - a folder
    left by a PC that has not updated must never be read as a source.

    `_[ProjectData]` is skipped alongside `_[TrackData]` (1.33.6). A program inside one belongs to a PROJECT,
    not to the kit library - the MPC embeds its programs in a project and saves them there - so rewriting one
    changes somebody's song rather than a kit. Ten of Nigel's records were programs in Akai's demo projects.

    Each program's pack is resolved from the nearest `Expansion.xml` at or above it (`pack_for`), never from
    the name of its parent folder.
    """
    return [plan_for(path, pack) for path, pack in find_programs(folder, recurse)]


def plan_for(path: str, pack):
    """One program's plan, given the pack `find_programs` already resolved. This is the "read" half.

    1.57: the plan is DRUMS-3's - `mpcmove.MovePlan`, which moves the sounds onto bank A - not this module's
    note-map Plan. Same identity fields, `ok`, `filled`, `missing`, `map_of()` and `write()`."""
    from sm.kits.library import mpcmove
    return mpcmove.MovePlan(path, pack.title, pack.pid, pack.genre_of(os.path.basename(path)))
