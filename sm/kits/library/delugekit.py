"""Reading a Deluge kit (1.25, Nigel 3 Dec 2026: *i'm going to be doing a lot of kit programming on the deluge.
As a result, I need the ability to read kits from the deluge and have them added to the kit library under a songs
category because they will all be song-specific*).

Read-only. Nothing in this module writes to the Deluge, and nothing writes to the card.

**Everything below was proven against the five kit files on Nigel's own card on 3 Dec 2026**, kept in
`tests/data/kits`: `Mpc.XML`, `Syntakt.XML`, `We01.XML`, `Template.XML` and `003 TR-909.XML`. Check this list
before changing anything here. **All five stay, `Syntakt.XML` included** (1.46): they are captures of what his
Deluge wrote, not code for an instrument, and that one is the only one with fourteen MIDI rows and the only
one where two rows send the same note. Renaming a bench capture would make it stop being one.

* The root element is `<kit>`. A standalone kit file has no wrapper — unlike a song, where the very same element
  sits inside `<song>` with `presetName` and `presetFolder` attributes that a standalone file does not have.
* **The settings live in two different places depending on who wrote the file.** Community Firmware 1.3 writes
  them as *attributes* of `<kit>` (`firmwareVersion`, `modFXType`, `currentFilterType` …) plus a
  `<defaultParams>` child. The factory kits that shipped on the card write the same things as *child elements*
  (`<lpfMode>`, `<modFXType>` …) and carry no attributes at all. `setting()` looks in both, so both read.
* `<soundSources>` holds one element per row, **bottom row first** — the same direction DRUMS-3 counts in, so a
  row's position in the file is its position in the standard with no arithmetic.
* A row is either `<sound>`, which has a `name` and a sample path on a `fileName` attribute somewhere below it,
  or `<midiOutput channel="0" note="36">`. **`channel` counts from 0**, so 0 is MIDI channel 1.
* **A sample row carries no note.** That is the reason a Deluge kit is a `rows` standard and not a `notes` one:
  the row's position is the only thing that identifies it.
* A row's own `name` is often empty on a MIDI row and is the sample's file stem on a sound row.

Row numbers in a kit.json are **1-based**, the way the Deluge shows them and the way Nigel talks about them
("add a vocal voice on 14 and move trig to 16"), while a standard's places are 0-based indexes. The conversion
happens here and nowhere else: `Row.index` is the 0-based one, `Row.row` the 1-based one.
"""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from sm.patterns import standards as S

FORMAT = "studio-manager-deluge-kit"      # this file's name for itself; see the Pattern files rule in CLAUDE.md
SCHEMA = 1
SYNTH = "deluge"
CARD_DIR = "KITS"                         # where the Deluge keeps saved kits on its card

# A row's kind. "other" covers anything a later firmware puts in soundSources that is neither of the two.
SOUND, MIDI, OTHER = "sound", "midi", "other"

# ---------------------------------------------------------------- guessing a row's voice
# A sample's type folder is the best evidence there is, because the library put it there on purpose
# (sm/samples/importer/naming.py TYPE_DIRS). Two of them are honestly ambiguous and say so.
BY_FOLDER: dict = {
    "DRUMS/KICK": ("kick", True),
    "DRUMS/SNARE": ("snare", True),
    "DRUMS/CLAP": ("clap", True),
    "DRUMS/CLOSED HAT": ("chat", True),
    "DRUMS/OPEN HAT": ("ohat", True),
    "DRUMS/HATS": ("chat", False),            # which hat it is isn't said
    "DRUMS/CYMBAL": ("crash", False),         # crash or ride
    "DRUMS/TOM": ("tomm", False),             # high, mid or low
    "DRUMS/PERCUSSION": ("perc", True),
    "DRUMS/OTHER": ("perc", False),
    "VOCAL": ("vocal", True),
    "FX": ("perc", False),
    "BASS": ("kick2", False),                 # a rumble is a sustained sub, and that is where one would live
}
# Words in a row or sample name. The NAME is tried before the sample's folder, because a folder is a coarse
# bucket and a name is what somebody typed to tell two things apart: CYMBAL holds both the ride and the crash,
# SNARE holds the rim, and TOM holds all three toms, so "RIDE", "RIM" and "TOM_LOW" are better evidence than
# the folders they sit in. Order matters — the first match wins, so the specific form comes first.
# A word in VAGUE names a family rather than a voice, so a hit on one is never treated as certain.
VAGUE = {"hat", "hihat", "cymbal", "tom", "fx", "drum", "perc"}
BY_WORD: list = [
    ("rumble", "kick2"), ("sub kick", "kick2"), ("kick sub", "kick2"), ("kick2", "kick2"), ("kick 2", "kick2"),
    ("bass drum", "kick"), ("kick", "kick"), ("bd", "kick"),
    ("rimshot", "rim"), ("rim", "rim"),
    ("snare", "snare"), ("sd", "snare"),
    ("clap", "clap"),
    ("open hihat", "ohat"), ("open hat", "ohat"), ("openhat", "ohat"), ("ohat", "ohat"),
    ("closed hihat", "chat"), ("closed hat", "chat"), ("closedhat", "chat"), ("chat", "chat"),
    ("shaker", "shaker"), ("tambourine", "shaker"),
    ("crash", "crash"), ("ride", "ride"),
    ("tom low", "toml"), ("low tom", "toml"), ("tom lo", "toml"),
    ("tom high", "tomh"), ("high tom", "tomh"), ("tom hi", "tomh"),
    ("tom medium", "tomm"), ("tom mid", "tomm"), ("mid tom", "tomm"),
    ("vocal", "vocal"), ("vox", "vocal"), ("voice", "vocal"),
    ("trig", "trig"),
    ("conga", "perc"), ("bongo", "perc"), ("cowbell", "perc"), ("block", "perc"),
    # the vague ones last, so a specific word above always wins
    ("hihat", "chat"), ("hat", "chat"), ("cymbal", "crash"), ("tom", "tomm"), ("perc", "perc"), ("fx", "perc"),
]


def type_folder(sample: str) -> str:
    """'SAMPLES/DRUMS/KICK/KK0461 x.WAV' -> 'DRUMS/KICK'. '' when the path isn't in the library's layout."""
    parts = [p for p in (sample or "").replace("\\", "/").upper().split("/") if p]
    if not parts or parts[0] != "SAMPLES":
        return ""
    body = parts[1:-1]                       # drop SAMPLES and the file name
    for n in (2, 1):                         # DRUMS/KICK before BASS
        if len(body) >= n and "/".join(body[:n]) in BY_FOLDER:
            return "/".join(body[:n])
    return ""


def words_of(name: str, sample: str) -> str:
    """A row's name and its sample's file name as plain lower-case words, so "TM0016_909_TOM_LOW.WAV" can be
    searched for "tom low". The sample's folders are left out on purpose — they are handled by type_folder,
    and a folder word would otherwise beat the file's own name."""
    return re.sub(r"[_\-.]+", " ", f"{name} {os.path.basename((sample or '').replace(chr(92), '/'))}").lower()


def guess_voice(name: str, sample: str) -> tuple:
    """-> (voice, sure). ('', False) when there is nothing to go on, which is every unassigned MIDI row.

    `sure` means the evidence distinguishes this voice from its neighbours. A name that says "ride" is sure; a
    sample sitting in DRUMS/CYMBAL is not, because that folder holds both cymbals."""
    text = words_of(name, sample)
    for word, voice in BY_WORD:
        if word in text:
            return voice, word not in VAGUE
    folder = type_folder(sample)
    return BY_FOLDER[folder] if folder else ("", False)


# ---------------------------------------------------------------- a row
@dataclass
class Row:
    index: int                  # 0-based, counting from the bottom row, as the file stores it
    kind: str = OTHER           # sound | midi | other
    name: str = ""
    sample: str = ""            # the card path of its sample, for a sound row
    channel: int = -1           # 1-based MIDI channel for a midi row, -1 when it has none
    note: int = -1
    voice: str = ""             # what it looks like it plays, guessed
    sure: bool = False          # True only when the sample's type folder said so

    @property
    def row(self) -> int:
        """The row number the Deluge shows, counting from 1 at the bottom."""
        return self.index + 1

    @property
    def unset(self) -> bool:
        """A MIDI row still on the Deluge's defaults — channel 1, note 0. Nigel's spare rows look like this,
        and they are not silent: they send note 0 on channel 1 to whatever is listening."""
        return self.kind == MIDI and self.channel == 1 and self.note == 0

    @property
    def what(self) -> str:
        """One short phrase for a plan line or the verdict."""
        if self.kind == MIDI:
            return f"MIDI channel {self.channel}, note {self.note}" if self.channel > 0 else "a MIDI row"
        if self.kind == SOUND:
            return self.name or os.path.basename(self.sample) or "a sound"
        return self.kind

    def to_dict(self) -> dict:
        return {"row": self.row, "kind": self.kind, "name": self.name, "sample": self.sample,
                "channel": self.channel, "note": self.note, "voice": self.voice, "sure": self.sure}


def row_from_dict(d: dict) -> Row:
    return Row(index=max(0, int(d.get("row", 1)) - 1), kind=str(d.get("kind") or OTHER),
               name=str(d.get("name") or ""), sample=str(d.get("sample") or ""),
               channel=int(d.get("channel", -1)), note=int(d.get("note", -1)),
               voice=str(d.get("voice") or ""), sure=bool(d.get("sure")))


# ---------------------------------------------------------------- the file
def setting(root: ET.Element, name: str) -> str:
    """A kit setting, from wherever this file keeps it: an attribute of <kit> (Community Firmware 1.3) or a
    child element of the same name (the factory kits). '' when the file has neither."""
    if root.get(name) is not None:
        return str(root.get(name))
    el = root.find(name)
    return (el.text or "").strip() if el is not None and el.text else ""


def _value(el: ET.Element, name: str) -> str:
    """A value that may be an attribute or a child element with text. The split runs right through these files:
    Community Firmware 1.3 writes `name="KICK"` on the row, the factory kits write `<name>KICK</name>` inside
    it, and the same is true of `fileName`. Reading only one of the two is what made a factory kit come back
    with eleven nameless rows."""
    if el.get(name) is not None:
        return str(el.get(name))
    kid = el.find(name)
    return (kid.text or "").strip() if kid is not None and kid.text else ""


def _sample_of(el: ET.Element) -> str:
    """The first sample path below a <sound> row. A sound holds several oscillators and only some are samples
    (osc2's fileName is routinely empty), so the first non-empty one is the sound the row plays."""
    for e in el.iter():
        fn = (e.get("fileName") or "").strip() or ((e.text or "").strip() if e.tag == "fileName" else "")
        if fn:
            return str(fn)
    return ""


def rows_of(root: ET.Element) -> list:
    """The kit's rows, bottom row first, as the file has them."""
    out = []
    ss = root.find("soundSources")
    if ss is None:
        return out
    for i, el in enumerate(list(ss)):
        if el.tag == "midiOutput":
            ch = el.get("channel")
            r = Row(index=i, kind=MIDI, name=_value(el, "name"),
                    channel=int(ch) + 1 if ch is not None and str(ch).lstrip("-").isdigit() else -1,
                    note=int(el.get("note")) if (el.get("note") or "").lstrip("-").isdigit() else -1)
        elif el.tag == "sound":
            r = Row(index=i, kind=SOUND, name=_value(el, "name"), sample=_sample_of(el))
        else:
            r = Row(index=i, kind=OTHER, name=_value(el, "name") or el.tag)
        r.voice, r.sure = guess_voice(r.name, r.sample)
        out.append(r)
    return out


def read_xml(data) -> list:
    """Parse a Deluge kit file -> its rows. Raises ValueError when it isn't one."""
    if isinstance(data, bytes):
        data = data.decode("utf-8", "replace")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise ValueError(f"not XML: {e}") from e
    if root.tag != "kit":
        raise ValueError(f"the root element is <{root.tag}>, not <kit> — this isn't a saved kit file")
    if root.find("soundSources") is None:
        raise ValueError("no <soundSources>: nothing in it is a kit row")
    return rows_of(root)


def read_file(path: str) -> list:
    with open(path, "rb") as f:
        return read_xml(f.read())


def name_of(path: str) -> str:
    """The kit's name, which is its file name: 'KITS/We01.XML' -> 'We01'. The Deluge has no name inside a
    standalone kit file — `presetName` only exists on the copy held inside a song."""
    return os.path.splitext(os.path.basename((path or "").replace("\\", "/")))[0]


# ---------------------------------------------------------------- is it built to the standard?
# Voices a coarse signal cannot tell apart. A sample in DRUMS/TOM is some tom; a row called "HAT" is some hat.
# When the evidence is that vague and the standard wants a different member of the same family, the kit is
# given the benefit of the doubt rather than reported — otherwise every honest kit comes back covered in
# complaints, which is the same as saying nothing.
FAMILY: dict = {"tomh": "tom", "tomm": "tom", "toml": "tom",
                "crash": "cymbal", "ride": "cymbal",
                "chat": "hat", "ohat": "hat",
                "perc": "perc", "perc2": "perc", "perc3": "perc", "perc4": "perc"}


OPTIONAL = {"kick2"}       # a row a kit may stop before without being short (1.58)


@dataclass
class Verdict:
    standard: str = S.WRITTEN_IN
    rows: int = 0
    positions: int = 0
    placed: int = 0                                 # rows whose voice is where the standard wants it
    notes: list = field(default_factory=list)       # a line per row worth looking at, in row order
    extra: list = field(default_factory=list)       # things about the kit as a whole
    good: list = field(default_factory=list)        # what it confirms; never counts against the kit

    @property
    def ok(self) -> bool:
        return not self.notes and not self.extra

    @property
    def summary(self) -> str:
        if self.ok:
            return f"matches {self.standard}"
        n = len(self.notes) + len(self.extra)
        return f"{n} thing{'' if n == 1 else 's'} to look at against {self.standard}"


def _label(voices) -> str:
    return " / ".join(S.VOICE_LABELS.get(v, v) for v in voices)


def _runs(nums: list) -> bool:
    """True when these are consecutive and ascending — 36, 37, 38 … — which is what chromatic means."""
    return len(nums) > 1 and all(b - a == 1 for a, b in zip(nums, nums[1:]))


def _midi_findings(rows: list, v: Verdict):
    """What can actually be checked about MIDI rows.

    A MIDI row carries no evidence of what it plays: the sound is on the other machine. So it is never compared
    against a voice — doing that produced a complaint on every row of Nigel's MIDI kits, which is
    noise, not a finding. What *can* be checked is the shape of the kit: one channel, no two rows sending the
    same note, no rows left on the defaults, and whether the notes run chromatically.
    """
    midi = [r for r in rows if r.kind == MIDI and r.channel > 0]
    if not midi:
        return
    by_chan: dict = {}
    for r in midi:
        by_chan.setdefault(r.channel, []).append(r.row)
    if len(by_chan) > 1:
        main = max(by_chan, key=lambda c: len(by_chan[c]))
        odd = [f"row {n} on channel {c}" for c, ns in sorted(by_chan.items()) if c != main for n in ns]
        v.extra.append(f"its MIDI rows are not all on one channel: {', '.join(odd)}, "
                       f"the rest on channel {main} — a kit aimed at one instrument would use one channel")

    used: dict = {}
    for r in midi:
        if not r.unset:
            used.setdefault(r.note, []).append(r.row)
    for note, which in sorted(used.items()):
        if len(which) > 1:
            where = ", ".join(str(n) for n in which[:-1]) + f" and {which[-1]}"
            both = "both send" if len(which) == 2 else "all send"
            v.extra.append(f"rows {where} {both} note {note}, so they play the same thing")

    spare = [r.row for r in rows if r.unset]
    if spare:
        where = ", ".join(str(n) for n in spare)
        v.extra.append(f"row{'' if len(spare) == 1 else 's'} {where} "
                       f"{'is' if len(spare) == 1 else 'are'} still on the Deluge's defaults (channel 1, "
                       f"note 0), which is not silent — a MIDI row always sends. Delete the row if it should "
                       f"do nothing")

    live = [r for r in midi if not r.unset]
    # Chromatic is a fact about the notes alone, so it is confirmed even when the channels are a mess —
    # the split is a finding of its own above, and Nigel still wants to know the run is right.
    if len(live) > 2 and _runs([r.note for r in sorted(live, key=lambda r: r.index)]):
        lo, hi = live[0].note, live[-1].note
        v.good.append(f"its notes run {lo} to {hi}, one per row from the bottom — chromatic, which is what a "
                      f"modern MPC's factory kit answers")


def check(rows: list, standard: str = "", reg: dict = None) -> Verdict:
    """Compare a kit's rows against a standard and say what doesn't line up.

    Read-only and advisory. A kit is Nigel's to change on the Deluge, so this names things and fixes nothing,
    and it is careful not to claim a row is wrong when the evidence cannot tell: see FAMILY above, and
    _midi_findings for why a MIDI row is never matched against a voice.
    """
    all_std = reg if reg is not None else S.load()
    name = standard or S.WRITTEN_IN
    std = all_std.get(name) or {}
    v = Verdict(standard=name, rows=len(rows))
    if not std:
        v.extra.append(f"{name} isn't a standard this library knows")
        return v

    # 1.58: a ROW, through `row_for`. DRUMS-3 is a notes standard - its places are MPC notes 36 up - and a
    # Deluge kit's rows are those notes less its base, so reading `places` as rows would put the kick on row
    # 37 and call every kit too short. And a notes standard's `positions` is 128 MIDI notes, not its rows.
    wants: dict = {}
    for voice in (std.get("places") or {}):
        at = S.row_for(std, voice)
        if isinstance(at, int):
            wants.setdefault(at, []).append(voice)
    # What to CALL a row. Several voices can share one place — MPC's one Perc / FX note takes three — and
    # listing them all reads as a mouthful, so the standard's own row name is used when it has one. `wants`
    # still holds them all, because any of them is a match.
    names = list(S.row_names(std) or [])
    v.positions = len(names) if std.get("kind") != "rows" else int(std.get("positions") or len(names))
    called = {i: S.VOICE_LABELS.get(n, n) for i, n in enumerate(names)}

    _midi_findings(rows, v)

    for r in rows:
        expected = wants.get(r.index) or []
        if not expected:
            v.notes.append(f"row {r.row} is past the end of {name}, which has {v.positions} rows — "
                           f"it holds {r.what}")
            continue
        if r.kind == MIDI:                      # nothing here says what it plays; see _midi_findings
            continue
        if r.voice in expected:
            v.placed += 1
        elif FAMILY.get(r.voice) == "perc" and "perc" in {FAMILY.get(x) for x in expected}:
            v.placed += 1                       # 1.58: DRUMS-3's four Perc / FX rows take any perc, in any order
        elif not r.sure and FAMILY.get(r.voice) and FAMILY.get(r.voice) in {FAMILY.get(x) for x in expected}:
            v.placed += 1                       # some tom where a tom belongs: the evidence can't say which
        elif not r.voice:
            v.notes.append(f"row {r.row} wants {called.get(r.index) or _label(expected)} and holds {r.what} — "
                           f"nothing in its name says what that plays")
        else:
            v.notes.append(f"row {r.row} wants {called.get(r.index) or _label(expected)} but holds a "
                           f"{S.VOICE_LABELS.get(r.voice, r.voice).lower()} sample ({r.what})")

    # 1.58: DRUMS-3's rumble row (row 17, pad B01) is for a kit that HAS a second kick and is left empty on
    # one that has none, so a kit that stops before it is not short of anything.
    short = [i for i in sorted(wants) if i >= v.rows and not set(wants[i]) <= OPTIONAL]
    if short:
        missing = [called.get(i) or _label(wants[i]) for i in short]
        v.extra.append(f"the kit stops at row {v.rows}, so {name} has no row for "
                       f"{' / '.join(dict.fromkeys(missing))}")
    return v
