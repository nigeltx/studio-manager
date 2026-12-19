"""Sets, patterns and notes (spec section 5 and Appendix B), the checker (4.3), IDs (6.2), and the Deluge pattern file
(section 7.1, Table 7.1) read and written.

One note everywhere in the app is a tuple (t, length, key, vel, prob, iter, fill):
  t, length  ticks, 96 per beat (24 per 16th, 384 per 4/4 bar), as the Deluge counts them
  key        kit and drum patterns: the row index from the bottom (in the pattern's layout, DRUMS-3 since 1.58);
             melodic: the MIDI note number
  vel        1–127
  prob       percent, 5–100 in steps of 5
  iter       the Deluge's iterance code: divisor << 8 | bitmask of the repeats that play (0 = off)
  fill       0 off, 1 not fill, 2 fill
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace

from sm.patterns import standards

STEP, BAR = 24, 384
# Kit row layouts (spec Table 7.2): row index 0 = the kit's bottom row. A set names its layout ("layout"); sets
# without one are DRUMS-1. DRUMS-3 (1.58) is the library's layout: the kick on row 0 up to Perc/FX 4 on row 15,
# which is MPC pads A01-A16, and the rumble on row 16 (pad B01). DRUMS-1 and DRUMS-2 are brought across on
# the way in (`bring_forward`, `convert_old_set`).
# The row layouts are standards now (1.20, sm/patterns/standards.py): a standard
# says where each voice lives on a device, and a pattern declares which ones it is good for. These tables are
# built from the registry so that every older code path — and every .pmpat already written — goes on working.
STANDARDS: dict = standards.load()


def _layouts() -> dict:
    out = {}
    for name, std in STANDARDS.items():
        if not standards.is_deluge_kit(std):        # 1.58: DRUMS-3 is a notes standard with a base
            continue
        out[name] = (standards.row_names(std), standards.row_labels(std))
    return out


LAYOUTS = _layouts()
DEFAULT_LAYOUT = standards.WRITTEN_IN      # for patterns that don't come from a set: Deluge files, imports


def _old_to_now(std: dict | None = None) -> dict:
    """{retired layout: {its row name: the written-in standard's row name}}, for bringing an old file across.

    DRUMS-1 left the registry in 1.50 and DRUMS-2 in 1.58, so this is built from `standards.OLD_ROWS` rather
    than from registry entries. **A row the written-in standard cannot express maps to "" and its notes are
    DROPPED, with one named exception: the kick click folds into the kick**, because a click belongs in the
    kick sample. That drops TRIG from both and DRUMS-2's Vocal (Nigel, 12 Dec 2026: *drop them*). Until 1.50
    anything unplaceable fell back to "kick", which was right for the click and for nothing else — it would
    have turned all 219 TRIG notes in the library into kicks.
    """
    now = std or STANDARDS.get(standards.WRITTEN_IN)
    if not now:
        return {}
    names, out = standards.row_names(now), {}
    for layout, voices in standards.OLD_ROWS.items():
        table = out[layout] = {}
        for n, voice in voices.items():
            at = standards.row_for(now, voice)
            table[n] = names[at] if at is not None else ("kick" if voice == "click" else "")
    return out


OLD_TO_NOW = _old_to_now()


def rebuild_from_standards() -> None:
    """Build the tables older code reads — LAYOUTS, OLD_TO_NOW — from STANDARDS as it stands now. Call
    this after a standard is edited, before anything asks for a row order again (1.20)."""
    global LAYOUTS, OLD_TO_NOW
    LAYOUTS = _layouts()
    OLD_TO_NOW = _old_to_now()


def reload_standards(root: str = "") -> None:
    """Called when the Studio folder is known, or after the standards file is edited (1.20)."""
    global STANDARDS
    STANDARDS = standards.load(root)
    rebuild_from_standards()
ROWS, ROW_LABELS = LAYOUTS[DEFAULT_LAYOUT]      # kept for old code paths and tests


def rows(layout: str = "") -> list:
    return LAYOUTS.get(layout or DEFAULT_LAYOUT, LAYOUTS[DEFAULT_LAYOUT])[0]


def row_labels(layout: str = "") -> list:
    return LAYOUTS.get(layout or DEFAULT_LAYOUT, LAYOUTS[DEFAULT_LAYOUT])[1]


SCALES = {"major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10], "dorian": [0, 2, 3, 5, 7, 9, 10],
          "phrygian": [0, 1, 3, 5, 7, 8, 10], "lydian": [0, 2, 4, 6, 7, 9, 11], "mixolydian": [0, 2, 4, 5, 7, 9, 10],
          "harmonic-minor": [0, 2, 3, 5, 7, 8, 11], "chromatic": list(range(12))}
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11,
        "Db": 1, "Eb": 3, "Gb": 6, "Ab": 8, "Bb": 10}
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
PART_CODES = {"drums": "DR", "bass": "BA", "chords": "CH", "lead": "LD", "perc": "PX", "fx": "PX"}   # sets (0.x)
# Studio Manager 1.1 (spec Table 11.2): the parts of the pattern library and their codes in a pattern ID
PARTS = {"drums": "DR", "bass": "BS", "chords": "CH", "lead": "LD", "perc": "PR", "arp": "AR", "fx": "FX"}
PART_OF_CODE = {v: k for k, v in PARTS.items()}
# 1.52: the sections a song pattern can be a variation FOR (Nigel, 12 Dec 2026: *i can ask for variations
# on that pattern for scenes like intro, break, rise, chorus, verse, etc*, then *use section*). **Section**
# is already the app's word for this: a song card carries `section_names` and an `arrangement`, and a
# `.pmset` numbered its own sections. `Pattern.section` held a SET's section id, and sets were retired in
# 1.50, so the field is free — and one word across the app beats a second one meaning the same thing.
# It goes in the `.pmpat` and in the file NAME, because the name is what Nigel reads on the Deluge.
SECTIONS = ("Intro", "Verse", "Build", "Rise", "Chorus", "Drop", "Break", "Fill", "Outro")

PART_TITLES = {"drums": "Drums", "bass": "Bass", "chords": "Chords", "lead": "Lead", "perc": "Perc", "arp": "Arp",
               "fx": "FX"}
from sm import genres as _genres                                           # noqa: E402 — one table for the app
GENRE_OF_CODE: dict = {}
CODE_OF_GENRE: dict = {}
# Both tables follow sm.genres; see _refresh_genres below.
GENRES: dict = {}


def _refresh_genres():
    """Remake the tables from sm.genres.GENRES (1.1.3: the user edits the list in Settings › Genres)."""
    GENRE_OF_CODE.clear()
    GENRE_OF_CODE.update({c: g.lower() for c, g in _genres.GENRES.items()})
    CODE_OF_GENRE.clear()
    CODE_OF_GENRE.update({v: k for k, v in GENRE_OF_CODE.items()})
    GENRES.clear()
    GENRES.update(_genres.GENRES)


_refresh_genres()
_genres.LISTENERS.append(_refresh_genres)
PATTERN_ID = re.compile(r"^([A-Z]{2})(DR|BS|CH|LD|PR|AR|FX)(\d{3,})$")
COPY_ID = re.compile(r"^([A-Z]{2}\d{2}) (DR|BS|CH|LD|PR|AR|FX)(\d*)$")
# A .pmset's "drum_kit" named the kit pattern its drums played on, on a machine Nigel no longer owns (1.26).
# The field is read and carried but means nothing to the app — the archived sets still hold it, and nothing
# should silently drop a field it does not understand.
FILL_WORDS = {None: 0, "": 0, "notfill": 1, "fill": 2}


# ------------------------------------------------------------------ small conversions
def note_name(n: int) -> str:
    """Deluge naming: middle C (60) is C3."""
    return f"{NAMES[n % 12]}{n // 12 - 2}"


def parse_note_name(s: str) -> int | None:
    m = re.fullmatch(r"\s*([A-Ga-g][#b]?)(-?\d)\s*", s or "")
    if not m:
        return None
    pc = NOTE.get(m.group(1)[0].upper() + m.group(1)[1:])
    return None if pc is None else (int(m.group(2)) + 2) * 12 + pc


def iter_code(it) -> int:
    """'1/4' → 0x0401, '2,4/4' → 0x040A, 'first' → 1, 'last' → 2, None → 0. An int is passed through."""
    if not it:
        return 0
    if isinstance(it, int):
        return it
    if it == "first":
        return 1
    if it == "last":
        return 2
    plays, div = it.split("/")
    mask = 0
    for p in plays.split(","):
        mask |= 1 << (int(p) - 1)
    return (int(div) << 8) | mask


def iter_text(code: int) -> str:
    if not code:
        return ""
    div, mask = code >> 8, code & 0xFF
    if div == 0:
        return {1: "first", 2: "last"}.get(mask, f"?{code:04X}")
    plays = [str(i + 1) for i in range(div) if mask >> i & 1]
    return ",".join(plays) + "/" + str(div)


def plays(code: int, rep: int) -> bool:
    """Does a note with iterance `code` play on repeat `rep` (1-based)?"""
    if not code:
        return True
    div, mask = code >> 8, code & 0xFF
    if div == 0:
        return rep == 1 if mask == 1 else True
    return bool(mask >> ((rep - 1) % div) & 1)


def prob_code(pct: int) -> int:
    return max(1, min(20, round(pct / 5)))


# ------------------------------------------------------------------ patterns
@dataclass
class Pattern:
    pid: str                     # "PC01 DR2", "IM0003", "US0012" (filled in by the library for imports)
    name: str                    # "Groove A", or a file's name
    kind: str                    # "kit", "drum" (one row) or "melodic"
    bars: int
    notes: list                  # tuples as in the module docstring
    root: int = 0                # melodic: the bottom row's note (the set's root)
    source: str = "claude"       # claude, imported, user, deluge
    set_id: str = ""
    part: str = ""
    # a song pattern: which section it is for ("Intro", "Break"); see SECTIONS.
    # An archived .pmset's pattern: that set's own section id ("s1").
    section: str = ""
    section_no: int = 0
    genre: str = ""
    path: str = ""               # file it came from
    comment: str = ""
    revision: int = 0
    width: int = 0               # ticks; bars * BAR unless a Deluge file says otherwise
    layout: str = ""             # kit patterns: the standard it was written in ("" = DEFAULT_LAYOUT)
    # 1.20: the other standards this pattern is good for, checked when it was saved (Nigel, 3 Dec 2026: "each
    # pattern has one or more translation standards"). The one it was written in is always good and is not listed.
    suits: list = field(default_factory=list)
    # Studio Manager 1.1 (spec 11.2): a library of single patterns
    key_root: str = ""           # "D"; "" for kit patterns or any key
    scale: str = ""              # "phrygian"
    bpm: tuple = ()              # (95, 110)
    style: list = field(default_factory=list)
    song: str = ""               # a song copy: the song's ID (PG01); else ""
    origin: str = ""             # a song copy: the pattern it was made from ("from")
    data: dict = field(default_factory=dict)   # the .pmpat as read
    _hash: str = ""

    def __post_init__(self):
        if not self.width:
            self.width = self.bars * BAR

    @property
    def label(self) -> str:
        # 1.60: a song pattern's ID already carries its section ("IM02 DR Intro A") and its name is that
        # section, so ID + name read "IM02 DR Intro Intro" (Nigel: *The section names are duplicated*)
        if self.name and self.pid and self.name.lower() in self.pid.lower():
            return self.pid
        return f"{self.pid} {self.name}".strip()

    @property
    def code(self) -> str:
        """The part code: DR, BS …"""
        return PARTS.get(self.part, "")

    @property
    def genre_title(self) -> str:
        return (self.genre or "").title()

    @property
    def genre_folder(self) -> str:
        """1.12: a pattern lives under its genre and then its sub-genre — Psy\\Chill — so a genre's
        sub-genres sit together (spec 3.2). A pattern with no genre the list knows keeps its own name."""
        return genre_folder(self.genre)

    @property
    def key_text(self) -> str:
        return f"{self.key_root} {self.scale}".strip() if self.key_root else ("" if self.kind != "melodic" else "any")

    @property
    def bpm_text(self) -> str:
        if not self.bpm:
            return ""
        return f"{self.bpm[0]:g}–{self.bpm[1]:g}" if len(self.bpm) > 1 and self.bpm[1] != self.bpm[0] else f"{self.bpm[0]:g}"

    @property
    def hash(self) -> str:
        if not self._hash:
            self._hash = content_hash(self.kind, self.width, self.notes, self.root)
        return self._hash

    @property
    def kit_layout(self) -> str:
        return self.layout or DEFAULT_LAYOUT

    def depth(self) -> dict:
        ns = self.notes
        return dict(notes=len(ns), accents=sum(1 for n in ns if n[3] >= 120),
                    ghosts=sum(1 for n in ns if n[4] < 100), iterance=sum(1 for n in ns if n[5]),
                    fill=sum(1 for n in ns if n[6] == 2), notfill=sum(1 for n in ns if n[6] == 1),
                    nudged=sum(1 for n in ns if n[0] % STEP))


def content_hash(kind: str, width: int, notes, root: int = 0) -> str:
    """Identity of a pattern by its notes, as the Deluge would store them: the same for a set's pattern and the file
    made from it, whatever the file is called. Melodic keys count from the bottom row; lift is not part of it."""
    k = "kit" if kind in ("kit", "drum") else "melodic"
    rows = sorted((n[2] - (root if k == "melodic" else 0), n[0], n[1], n[3], prob_code(n[4]), n[5], n[6]) for n in notes)
    blob = json.dumps([k, width, rows], separators=(",", ":"))
    return hashlib.sha1(blob.encode()).hexdigest()


# ------------------------------------------------------------------ sets
@dataclass
class PatternSet:
    sid: str
    name: str
    genre: str
    bpm: float
    swing: int
    root: str
    scale: str
    revision: int
    path: str
    data: dict
    patterns: list = field(default_factory=list)
    sections: list = field(default_factory=list)       # [(id, name, bars)]
    parts: list = field(default_factory=list)          # part dicts
    warnings: list = field(default_factory=list)
    layout: str = standards.OLD_DEFAULT      # a set with no layout field is DRUMS-1 by history (retired 1.50)
    drum_kit: str = ""                                  # carried from an archived .pmset; unread since 1.26

    @property
    def label(self) -> str:
        return f"{self.sid} {self.name}"

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path)

    def pattern(self, part: str, section: str):
        for p in self.patterns:
            if p.part == part and p.section == section:
                return p
        return None


class SetError(ValueError):
    pass


def part_root(part: dict) -> int:
    if isinstance(part.get("root_midi"), int):
        return part["root_midi"]
    r = parse_note_name(part.get("octave", ""))
    return r if r is not None else 0


def load_set(path: str) -> PatternSet:
    """Read and check a .pmset. Raises SetError with the reasons when the checker refuses it."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        raise SetError(f"can't be read: {e}") from e
    return set_from_dict(d, path)


def set_from_dict(d: dict, path: str = "") -> PatternSet:
    # The format name written inside every .pmset and .pmpat on Drive. It is the file's own name for
    # itself, not the app's, so 1.19 left it alone: changing it would make the app reject the lot.
    if d.get("format") != "pattern-manager-set":
        raise SetError("not a Studio Manager set file")
    for k in ("id", "name", "genre", "bpm", "key", "parts", "sections", "patterns"):
        if k not in d:
            raise SetError(f"missing field '{k}'")
    # 1.50: a set in a retired layout is brought across rather than refused. Every set written before 1.1 is
    # DRUMS-1, a set with no `layout` field at all is DRUMS-1 by history, and the sets were retired into
    # Claude\Archive\Sets in 1.19 — so refusing them would make the whole archive unreadable, and the
    # PC01.pmset that ships with the app for the self-test along with it. `convert_old_set` moves the kit
    # rows across and drops the TRIG notes; the kick click folds into the kick, which is what it has always
    # done. 1.58: a DRUMS-2 set (every set from 28 Nov 2026 on, and his archived PT01) comes the same way.
    if standards.retired(d.get("layout") or standards.OLD_DEFAULT):
        d = convert_old_set(d)
    else:
        # 1.50.2: and a set in a LIVE layout needs its TRIG notes dropped too. Nigel's archived PT01 was
        # DRUMS-2 then and carries 88 of them, and `to_tuple` failed to place row "trig" — one `ValueError`
        # that took down the whole library read. Since 1.58 DRUMS-2 is retired and goes through the
        # conversion above, so this is for a set that says DRUMS-3 and still carries one.
        d = drop_set_triggers(d)
    errs, warns = check(d)
    if errs:
        raise SetError("; ".join(errs[:6]) + (f" (and {len(errs) - 6} more)" if len(errs) > 6 else ""))
    s = PatternSet(sid=d["id"], name=d["name"], genre=d["genre"], bpm=d["bpm"], swing=d.get("swing", 50),
                   root=d["key"]["root"], scale=d["key"]["scale"], revision=d.get("revision", 1), path=path, data=d,
                   sections=[(x["id"], x["name"], x.get("bars", 0)) for x in d["sections"]], parts=d["parts"],
                   warnings=warns, layout=d.get("layout") or standards.OLD_DEFAULT,
                   drum_kit=str(d.get("drum_kit") or ""))
    parts = {p["id"]: p for p in d["parts"]}
    order = [x["id"] for x in d["sections"]]
    names = {x["id"]: x["name"] for x in d["sections"]}
    for pat in d["patterns"]:
        p = parts[pat["part"]]
        kind = p["kind"]
        no = order.index(pat["section"]) + 1
        code = PART_CODES.get(pat["part"], pat["part"][:2].upper())
        if pat.get("transition"):
            code = "TR"
        given = (pat.get("id") or "").split()
        pid = " ".join(given[:2]) if len(given) >= 2 else f"{d['id']} {code}{no}"
        root = part_root(p) if kind == "melodic" else 0
        notes = [to_tuple(n, kind, s.layout) for n in pat["notes"]]
        s.patterns.append(Pattern(pid=pid,
                                  name=names[pat["section"]], kind=kind, bars=pat["bars"], notes=notes, root=root,
                                  source="claude", set_id=d["id"], part=pat["part"], section=pat["section"],
                                  section_no=no, genre=d["genre"], path=path, comment=pat.get("comment", ""),
                                  revision=s.revision, layout=s.layout if kind == "kit" else ""))
    return s


def to_tuple(n: list, kind: str, layout: str = "") -> tuple:
    t, ln, k, vel, prob, it, fill = n[:7]
    if kind == "kit":
        names = rows(layout)
        if k not in names:
            # 1.50.2: a row this layout has not got names itself and the file it is in, instead of raising a
            # bare `ValueError` out of `.index()` that says only "'trig' is not in list" and takes the whole
            # library read down with it. Same lesson as `_notes_in` in 1.47.
            raise SetError(f"no row {k!r} in {layout or DEFAULT_LAYOUT}")
        key = names.index(k)
    else:
        key = int(k)
    return (int(t), int(ln), key, int(vel), int(prob), iter_code(it), FILL_WORDS.get(fill, 0))


def check(s: dict):
    """The checker (spec Table 4.2). -> (errors, warnings). The same rules Claude's writer runs before saving."""
    errs, warn = [], []
    try:
        scale = {(NOTE[s["key"]["root"]] + i) % 12 for i in SCALES[s["key"]["scale"]]}
    except KeyError:
        return [f"unknown key {s.get('key')}"], []
    layout = s.get("layout") or standards.OLD_DEFAULT
    if layout not in LAYOUTS:
        # A retired standard is RECOGNISED and reported, never read as something else. A set with no layout
        # field at all is DRUMS-1 by history, so it lands here too — and saying so is the point: read as
        # DRUMS-3 instead, most of its thirteen rows would play the wrong voice.
        why = standards.retired(layout)
        return [why or f"unknown kit layout '{layout}'"], []
    kit_rows = rows(layout)
    # 1.26: drum_kit used to be checked against another machine's kit patterns. There are none to check
    # against now, and refusing a field the app no longer uses would reject the archived sets that carry it.
    parts = {p["id"]: p for p in s["parts"]}
    sections = {x["id"] for x in s["sections"]}
    any_fill = False
    for pat in s["patterns"]:
        if pat.get("part") not in parts or pat.get("section") not in sections:
            errs.append(f"pattern for unknown part/section {pat.get('part')}/{pat.get('section')}")
            continue
        p = parts[pat["part"]]
        bars = pat.get("bars", 0)
        if not 1 <= bars <= 8:
            errs.append(f"{pat['part']}/{pat['section']}: {bars} bars (1–8 allowed)")
            continue
        L = bars * BAR
        where = f'{pat["part"]}/{pat["section"]}'
        for n in pat["notes"]:
            try:
                t, ln, k, vel, prob, it, fill = n[:7]
                code = iter_code(it)
            except (ValueError, TypeError):
                errs.append(f"{where}: unreadable note {n}")
                continue
            tag = n[7] if len(n) > 7 else None
            if not (0 <= t < L and 1 <= ln and t + ln <= L):
                errs.append(f"{where}: note outside the pattern {n}")
            if not (1 <= vel <= 127) or prob % 5 or not (5 <= prob <= 100):
                errs.append(f"{where}: velocity or probability out of range {n}")
            if code >> 8 > 8:
                errs.append(f"{where}: iterance divisor above 8 {n}")
            if fill not in FILL_WORDS:
                errs.append(f"{where}: fill must be fill or notfill {n}")
            any_fill |= fill == "fill"
            if p["kind"] == "kit":
                if str(k).lower() == RETIRED_ROW:
                    # A pre-1.50 file: TRIG was row 15 of DRUMS-2 and row 8 of DRUMS-1. The row went, the
                    # files did not, so this is RECOGNISED and the notes are dropped on the way in
                    # (`bring_forward`) — never an error. Refusing the file instead would have made
                    # every Archive revision, every pattern restored from a library's trash and every file
                    # from a PC that has not migrated unreadable, and the migration a prerequisite for
                    # opening the app rather than a tidy-up.
                    warn.append(f"{where}: TRIG notes, dropped — the row went in 1.50")
                elif k not in kit_rows:
                    errs.append(f"{where}: no row '{k}' in {layout}")
            else:
                lo, hi = p.get("range", [0, 127])
                if not isinstance(k, int) or not lo <= k <= hi:
                    errs.append(f"{where}: note {k} outside the part's range {lo}–{hi}")
                elif k % 12 not in scale and tag != "passing":
                    errs.append(f"{where}: {note_name(k)} is out of key")
        if p["kind"] == "melodic":
            ns = pat["notes"]
            voices = p.get("voices", 16)
            done = False
            for i, n in enumerate(ns):
                if done:
                    break
                a, b = n[0], n[0] + n[1]
                ci = iter_code(n[5])
                for r in range(1, 9):       # notes whose iterances never coincide don't clash
                    if not plays(ci, r):
                        continue
                    over = [x for j, x in enumerate(ns) if j != i and x[0] < b and x[0] + x[1] > a
                            and plays(iter_code(x[5]), r)]
                    if len(over) + 1 > voices:
                        errs.append(f"{where}: more than {voices} voice(s) at tick {a}")
                        done = True
                        break
        else:
            vels = {n[3] for n in pat["notes"]}
            prob = any(n[4] < 100 for n in pat["notes"])
            its = any(n[5] for n in pat["notes"])
            if bars >= 2 and (len(vels) < 3 or not prob or not its):
                warn.append(f"{where}: thin — {len(vels)} velocity levels, "
                            f"{'some' if prob else 'no'} probability, {'some' if its else 'no'} iterance")
    if s["patterns"] and not any_fill:
        errs.append("the set has no fill anywhere")
    return errs, warn


# ------------------------------------------------------------------ the Deluge pattern file
def note_hex(n: tuple) -> str:
    t, ln, _, vel, prob, it, fill = n
    return f"{t:08X}{ln:08X}{vel:02X}40{prob_code(prob):02X}{it:04X}{fill:02X}"


def voices_of(p: Pattern) -> list:
    """1.20: the voices a kit pattern actually uses, in its own standard's terms translated to the vocabulary.
    This is what a translation works on — the row index in a note is only an index into the pattern's own
    standard."""
    if p.kind not in ("kit", "drum"):
        return []
    std = STANDARDS.get(p.kit_layout) or STANDARDS[standards.WRITTEN_IN]
    names = standards.row_names(std)
    out = []
    for n in p.notes:
        k = n[2]
        if isinstance(k, int) and 0 <= k < len(names):
            v = standards.voice_of(std, names[k])
            if v not in out:
                out.append(v)
    return out


def readable_standard(name: str):
    """The standard `name` means when READING something already written: the registry's, or a retired one
    that is frozen for reading (`standards.FROZEN`, DRUMS-2 since 1.58). None for a name neither knows."""
    return STANDARDS.get(standards.resolve(name)) or standards.FROZEN.get(standards.resolve(name))


def translated_rows(p: Pattern, to: str = "") -> tuple:
    """1.20: ({row index in the target: [notes]}, {voice: why it has no place}). With no target, or a target a
    pattern is already in, the rows are its own and nothing is left out."""
    rows: dict = {}
    if p.kind not in ("kit", "drum") or not to or to == p.kit_layout:
        for n in p.notes:
            rows.setdefault(n[2], []).append(n)
        return rows, {}
    own = STANDARDS.get(p.kit_layout) or STANDARDS[standards.WRITTEN_IN]
    tgt = readable_standard(to)      # 1.33.2: a saved setting may still say an old name; 1.58: or DRUMS-2
    if tgt is None:
        raise PatternFileError(f"unknown standard '{to}'")
    if not standards.is_deluge_kit(tgt):
        raise PatternFileError(f"{to} is not a Deluge kit — it addresses {tgt.get('device') or 'another device'}")
    names = standards.row_names(own)
    left: dict = {}
    for n in p.notes:
        k = n[2]
        voice = standards.voice_of(own, names[k]) if isinstance(k, int) and 0 <= k < len(names) else ""
        row = standards.row_for(tgt, voice) if voice else None
        if row is None:
            left.setdefault(voice or f"row {k}", standards.why_not(tgt, voice) if voice else "not a known voice")
            continue
        rows.setdefault(row, []).append(n)
    return rows, left


def translated_notes(p: Pattern, to: str = "") -> tuple:
    """1.21: ([notes with the target's row indices], {voice: why it has no place}). The notes `deluge_xml` is
    about to write, in the order the file will hold them."""
    rows, left = translated_rows(p, to)
    out = []
    for r in sorted(rows):
        for n in sorted(rows[r], key=lambda n: n[0]):
            out.append((n[0], n[1], r, n[3], n[4], n[5], n[6]))
    return out, left


def translated_hash(p: Pattern, to: str = "") -> str:
    """1.21: the identity of the file this pattern makes when translated into `to` — what `read_deluge` will
    compute when the app reads that file back off the card. With no target, or the pattern's own standard, it is
    the pattern's own hash. This is what lets one pattern live on the card in two standards at once: the two
    files hold different rows, so they have different identities, and neither is mistaken for the other or for
    a file of Nigel's own. tests/patterns/test_standards.py proves it against the real round trip."""
    if p.kind not in ("kit", "drum") or not to or to == p.kit_layout:
        return p.hash
    notes, _left = translated_notes(p, to)
    return content_hash(p.kind, p.width, notes, p.root)


def fits(p: Pattern) -> tuple:
    """1.23: ([standards this pattern's voices all place in], {standard: [voices it would lose]}) — worked out
    from the registry as it stands, so it is always current. The `standards` field inside a .pmpat is Claude's
    own claim, checked when the pattern was saved; this is the answer, and it is what the app shows."""
    good, lost = [], {}
    if p.kind not in ("kit", "drum"):
        return [], {}
    used = voices_of(p)
    own = p.kit_layout
    for name in standards.names(STANDARDS):
        std = STANDARDS[name]
        gone = standards.unplaced(used, std)
        if gone:
            lost[name] = list(gone)
        else:
            good.append(name)
    return [n for n in good if n != own], lost


def kit_standards() -> list:
    """1.21: the standards a kit pattern can be written to the Deluge in — the ones that address Deluge kit rows.
    A standard that addresses another device's pads is not one of them."""
    return [n for n, std in STANDARDS.items() if standards.is_deluge_kit(std)]


# 1.48.1: voices that TRIGGER another machine rather than making a sound of their own. They are not part of
# a pattern's musical identity, and a Deluge clip does not carry them once the machine is gone.
TRIGGER_VOICES = ("trig",)
# The row name a pre-1.50 file uses for its trigger row, in DRUMS-1 and DRUMS-2 alike. Notes stored by
# NAME, so one constant covers both and no number has to be known.
RETIRED_ROW = "trig"


def drop_set_triggers(d: dict) -> dict:
    """A set dict with the TRIG notes out of its kit patterns, and retired standard names out of its claims.

    1.50.2. `bring_forward` does this for a `.pmpat`, whose notes sit at the top level; a `.pmset` keeps
    them per pattern, and only its KIT patterns address rows by name at all. Returns `d` itself when there
    is nothing to drop, so an ordinary set costs one pass and no copy.
    """
    pats = d.get("patterns")
    if not isinstance(pats, list):
        return d
    kits = {p.get("id") for p in (d.get("parts") or []) if p.get("kind") == "kit"}
    out, changed = None, False
    for i, pat in enumerate(pats):
        if pat.get("part") not in kits or not isinstance(pat.get("notes"), list):
            continue
        kept = [n for n in pat["notes"]
                if not (isinstance(n, (list, tuple)) and len(n) > 2 and str(n[2]).lower() == RETIRED_ROW)]
        if len(kept) == len(pat["notes"]):
            continue
        if out is None:
            out = dict(d)
            out["patterns"] = list(pats)
        out["patterns"][i] = dict(pat, notes=kept)
        changed = True
    return out if changed else d


def _is_kit(d: dict) -> bool:
    kind = d.get("kind") or ("kit" if (d.get("part") or "").lower() in ("drums", "perc") else "melodic")
    return kind in ("kit", "drum")


def _moved(notes: list, table: dict, merge: bool = False) -> list:
    """Kit notes whose rows are named in a retired layout, renamed into the written-in one. A row the table
    maps to "" is dropped; a name it has never heard of is left for the checker to name. With `merge` (a
    set, as `convert_d1_to_d2` always did) two notes that land on one row at one tick keep the louder; a
    single pattern file keeps both, as it always has."""
    best: dict = {}
    order: list = []
    for i, n in enumerate(notes):
        if not (isinstance(n, (list, tuple)) and len(n) > 2):
            order.append(("", i))
            best[("", i)] = n
            continue
        to = table.get(str(n[2]).lower())
        if to == "":
            continue                             # TRIG, DRUMS-2's Vocal: no place in the written-in standard
        n = list(n)
        if to is not None:
            n[2] = to
        k = (n[2], n[0]) if merge else ("", i)
        if k not in best:
            order.append(k)
            best[k] = n
        elif n[3] > best[k][3]:
            best[k] = n
    return [best[k] for k in order]


def bring_forward(d: dict) -> dict:
    """`d` brought up to date — the pattern dict a file in a retired layout holds (1.50, and 1.58).

    1.50 took TRIG off DRUMS-2 and retired DRUMS-1; 1.58 retired DRUMS-2 for DRUMS-3 (Nigel, 12 Dec 2026:
    *make sure that they are now DRUMS-3*). So a `.pmpat` written before it can carry a `layout` of
    `"DRUMS-1"` or `"DRUMS-2"`, **no layout at all — which means DRUMS-2** (`standards.UNSAID`), a `"trig"`
    or `"vocal"` note on a row DRUMS-3 has not got, or a `standards` claim naming a retired standard. It is
    brought across on the way IN rather than refused, which is what lets an Archive revision, a pattern
    restored from a library's trash, an old file under Imported or User, and a file from a PC that has not
    run the migration all still load.

    **A .pmpat stores each row by NAME**, and DRUMS-2's names are the vocabulary's own voices, so its notes
    keep their names and only Vocal and TRIG go — the rows move because the names now index DRUMS-3. It
    edits `notes`, `layout` and `standards` only, so every other field — including any this app has never
    heard of — survives, and `pattern_to_dict` can go on handing a loaded file's own dict straight back.
    """
    notes = d.get("notes")
    if not isinstance(notes, list):
        return d
    out, changed = dict(d), False
    if _is_kit(d):
        layout = d.get("layout") or standards.UNSAID
        if standards.retired(layout):
            notes = _moved(notes, OLD_TO_NOW.get(layout, {}))
            out["layout"], changed = standards.WRITTEN_IN, True
    kept = [n for n in notes
            if not (isinstance(n, (list, tuple)) and len(n) > 2 and str(n[2]).lower() == RETIRED_ROW)]
    claim = d.get("standards")
    live = ([x for x in claim if not standards.retired(str(x)) and x != out.get("layout")]
            if isinstance(claim, list) else None)
    if len(kept) != len(d["notes"]) or changed or (live is not None and live != claim):
        out["notes"] = kept
        if live is not None:
            out["standards"] = live
        return out
    return d


def trigger_rows(layout: str = "") -> set:
    """The row indices a trigger voice occupies in `layout`, **now or before 1.50**.

    No standard has a trigger row any more — DRUMS-2 lost TRIG from row 15 in 1.50 and DRUMS-1 was retired
    with TRIG on row 8 — so the live registry alone would answer "none" and leave 1.48.1's clip matching
    comparing a saved pattern's TRIG notes against a Deluge clip that has none. `standards.WAS_TRIGGER_ROW`
    is why this still answers for a file written before the migration ran.
    """
    name = layout or DEFAULT_LAYOUT
    voices = LAYOUTS.get(name, ((), ()))[0]
    out = {i for i, v in enumerate(voices) if v in TRIGGER_VOICES}
    was = standards.WAS_TRIGGER_ROW.get(standards.resolve(name))
    if was is not None:
        out.add(was)
    return out


def without_triggers(p: Pattern) -> Pattern:
    """`p` with its trigger-row notes dropped, for matching against a Deluge clip (1.48.1).

    **Only the NOTES go, never the row.** DRUMS-2 kept TRIG last (row 15) until 1.50 but DRUMS-1 has it at
    row 8 of 13, so removing the row itself would shift every voice above it and match nothing at all.
    Dropping the notes leaves every other index exactly where it was, which is why the rest of the pattern
    still lines up. A file brought in since 1.50 has no TRIG notes to drop, so this is for the ones that do.
    """
    if p.kind not in ("kit", "drum"):
        return p
    rows = trigger_rows(p.kit_layout)
    if not rows:
        return p
    kept = [n for n in p.notes if n[2] not in rows]
    if len(kept) == len(p.notes):
        return p
    out = replace(p, notes=kept)
    out._hash = ""
    return out


def song_hashes(p: Pattern) -> dict:
    """{hash: standard} for matching a pattern against a clip inside a Deluge SONG (1.48.1).

    Everything `all_translated_hashes` gives, **plus the same again with the trigger voices dropped**, so a
    pattern written when the Syntakt existed still matches the clip his Deluge plays now.

    This is why it is a separate function and `content_hash` was not touched. That hash is the identity the
    send history records and `deluge.match()` compares card files on, and a standard changing shape under it
    has already cost one release (1.33.4). Song matching is a different question - *is this clip this
    pattern?* - and gets its own index.

    Nigel's PT01 is the proof: both of its drum clips are a set pattern **exactly, in every field**, once
    that pattern's 16 TRIG notes are set aside - a row that triggered an instrument he no longer owns.
    Exact matching is kept; only the trigger row goes.
    """
    out = dict(all_translated_hashes(p))
    bare = without_triggers(p)
    if bare is not p:
        for h, std in all_translated_hashes(bare).items():
            out.setdefault(h, std)
    # 1.58: and in the retired DRUMS-2's rows, because every song saved before 1.57 holds its drum clips in
    # them. The library moved to DRUMS-3; the songs on the card did not, and the clip IS still that pattern.
    if p.kind in ("kit", "drum"):
        for name in standards.FROZEN:
            try:
                out.setdefault(translated_hash(p, name), name)
            except PatternFileError:
                continue
    return out


def note_positions(p: Pattern) -> frozenset:
    """Where a pattern's notes are - row, start, length - with the trigger rows left out. What "how close is
    this clip to that pattern" is measured on, so velocity and probability do not count."""
    bare = without_triggers(p)
    return frozenset((n[2], n[0], n[1]) for n in bare.notes)


def closeness(a: frozenset, b: frozenset) -> float:
    """How alike two note-position sets are, 0..1 (shared / between them)."""
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def translated_positions(p: Pattern, to: str = "") -> frozenset:
    """Where this pattern's notes sit ONCE TRANSLATED into `to` — row, start, length, triggers left out.
    What a clip read back off the Deluge has to be compared against, because the file it was loaded from
    was written in a standard and its rows are that standard's, not the pattern's own."""
    notes, _left = translated_notes(p, to)
    rows = trigger_rows(standards.resolve(to) or p.kit_layout)
    return frozenset((n[2], n[0], n[1]) for n in notes if n[2] not in rows)


def standard_of(p: Pattern, clip: Pattern) -> tuple:
    """Which standard a clip's rows are in, judged against this pattern. -> (name, score).

    A send writes the pattern TRANSLATED (`DEFAULT_SENDS` is DRUMS-3 since 1.57), so a clip loaded from that file comes
    back in the target's rows — MPC puts the kick on row 1 where DRUMS-3 has it on row 0, and every voice
    above it moves too. Reading such a clip back as if it were the pattern's own rows would scramble the
    voices silently, which is the one failure that would be worth more than the feature.

    So the standard is MEASURED, never assumed: the pattern is translated into each in turn and the one
    whose rows line up best with the clip wins. "" is the pattern's own standard and is tried first, so a
    file sent untranslated needs no guessing at all.
    """
    mine = note_positions(clip)
    if not mine or p.kind not in ("kit", "drum"):
        return "", closeness(mine, note_positions(p))
    best, score = "", closeness(mine, translated_positions(p, ""))
    for name in kit_standards() + list(standards.FROZEN):      # 1.58: a pre-1.57 clip is in DRUMS-2's rows
        if standards.resolve(name) == standards.resolve(p.kit_layout):
            continue
        try:
            s = closeness(mine, translated_positions(p, name))
        except PatternFileError:
            continue
        if s > score:
            best, score = name, s
    return best, round(score, 3)


def rows_back(notes, frm: str, own_layout: str = "") -> tuple:
    """Notes whose rows are `frm`'s put back into `own_layout`'s own rows. -> ([notes], {row: why not}).

    The inverse of `translated_rows`, and it cannot be perfect in one direction: two voices may SHARE one
    place (MPC's one Perc / FX note takes three voices), so a row that several voices map onto comes back as the
    first of them in `VOICE_ORDER` — the same rule `row_names` already uses to decide which voice names a
    shared row. A row the standard has no voice for is reported rather than guessed at.
    """
    own = STANDARDS.get(standards.resolve(own_layout)) or STANDARDS[standards.WRITTEN_IN]
    if not frm or standards.resolve(frm) == standards.resolve(own_layout or standards.WRITTEN_IN):
        return list(notes), {}
    tgt = readable_standard(frm)
    if tgt is None:
        raise PatternFileError(f"unknown standard '{frm}'")
    voice_at: dict = {}
    for v in standards.VOICE_ORDER:
        row = standards.row_for(tgt, v)
        if row is not None:
            voice_at.setdefault(row, v)
    names = standards.row_names(own)
    own_row = {}
    for i, n in enumerate(names):
        own_row.setdefault(standards.voice_of(own, n), i)
    out, left = [], {}
    for n in notes:
        voice = voice_at.get(n[2])
        at = own_row.get(voice) if voice else None
        if at is None:
            left.setdefault(n[2], f"{frm} row {n[2]} has no voice "
                                  + (f"'{voice}' in {own_layout or standards.WRITTEN_IN}" if voice
                                     else "at all"))
            continue
        out.append((n[0], n[1], at) + tuple(n[3:]))
    return out, left


def hash_in_old_rows(p: Pattern, layout: str = "DRUMS-2") -> str:
    """The hash this kit pattern had when it was written in a RETIRED layout's rows — "" when it has a voice
    that layout had no row for. (1.58)

    DRUMS-2 was the library's layout until 1.58, so every card file the app wrote untranslated before then,
    every MIDI import's ID and genre in the patterns database, and every Archive revision sent in its own
    rows is keyed on a hash over DRUMS-2's row indices. The notes are the same; only the index moved. This
    is what lets those be recognised as this pattern (`library.scan`'s `old_hashes`, `DB.rekey`) rather than
    read as something of Nigel's own. `content_hash` itself is untouched, which is the rule since 1.33.4.
    """
    if p.kind not in ("kit", "drum"):
        return ""
    names = {"DRUMS-2": standards.D2_ROWS}.get(layout)
    if not names:
        return ""
    own = STANDARDS.get(p.kit_layout) or STANDARDS[standards.WRITTEN_IN]
    mine = standards.row_names(own)
    out = []
    for n in p.notes:
        k = n[2]
        voice = standards.voice_of(own, mine[k]) if isinstance(k, int) and 0 <= k < len(mine) else ""
        if voice not in names:
            return ""
        out.append((n[0], n[1], names.index(voice)) + tuple(n[3:]))
    return content_hash(p.kind, p.width, out, p.root)


def all_translated_hashes(p: Pattern) -> dict:
    """1.21: {hash: standard} for every standard this pattern can be sent to the Deluge in, its own included.
    What the app matches a file on the card against, so a pattern sent in two standards is recognised as itself
    in both and neither file is taken for one of Nigel's own."""
    out = {}
    if p.kind not in ("kit", "drum"):
        return {p.hash: p.kit_layout}
    for name in kit_standards():
        try:
            out.setdefault(translated_hash(p, name), name)
        except PatternFileError:
            continue
    out.setdefault(p.hash, p.kit_layout)
    return out


def deluge_xml(p: Pattern, to: str = "") -> str:
    """The file the Deluge's Save Pattern would write for this pattern (format checked on 23 Nov 2026). With
    `to`, the kit rows are translated into that standard (1.20); a voice it can't express is left out, and
    `translated_rows` is the call to make when you need to know which."""
    rows, _left = translated_rows(p, to)
    kit = p.kind in ("kit", "drum")
    out = ['<pattern>\n\t<attributes\n\t\tpatternVersion="0.0.1"\n',
           f'\t\tscreenWidth="{p.width}"\n\t\tscaleType="{2 if kit else 1}"\n',
           f'\t\tyNoteOfBottomRow="{0 if kit else p.root}" />\n\t<noteRows>\n']
    for k in sorted(rows):
        ns = sorted(rows[k], key=lambda n: n[0])
        ydisp = k if kit else k - p.root
        ynote = 60 + ydisp if kit else k
        out.append(f'\t\t<noteRow\n\t\t\tnumNotes="{len(ns)}"\n\t\t\tyNote="{ynote}"\n\t\t\tyDisplay="{ydisp}"\n'
                   f'\t\t\tnoteDataWithSplitProb="0x{"".join(note_hex(n) for n in ns)}" />\n')
    out.append("\t</noteRows>\n</pattern>\n")
    return "".join(out)


class PatternFileError(ValueError):
    pass


def _notes_in(el, kit: bool, drum_index: bool = False) -> list:
    """The notes of every `noteRow` under `el`, as (pos, len, key, vel, prob, iter, fill).

    Shared by `read_deluge` (a saved pattern file) and `clips_in_song` (a clip inside a song), because the row
    format is the same in both. What differs is **which attribute names a kit row**: a pattern file writes
    `yDisplay`, and a clip inside a song writes `drumIndex` (checked on Nigel's PT01, 12 Dec 2026). Reading a
    clip's rows by `yDisplay` puts every note on row 0 (checked: both of PT01's kit clips collapse from
    eleven and seven rows to one), so the pattern is a flattened fiction that matches nothing in the
    library - `drum_index` is what makes a clip's identity real, not a detail."""
    out = []
    for r in el.iter("noteRow"):
        data_hex = (r.get("noteDataWithSplitProb") or r.get("noteDataWithLift") or r.get("noteData") or "")
        data_hex = data_hex[2:] if data_hex.lower().startswith("0x") else data_hex
        per = 28 if r.get("noteDataWithSplitProb") else 20 if r.get("noteDataWithLift") else 18
        try:
            yd = int(r.get("drumIndex", "0") if drum_index else r.get("yDisplay", "0"))
            yn = int(r.get("yNote", "0"))
        except ValueError as e:
            raise PatternFileError(f"bad row ({e})") from e
        if len(data_hex) % per:
            raise PatternFileError(f"row {yd}: note data is cut short")
        for i in range(0, len(data_hex), per):
            h = data_hex[i:i + per]
            # Right length, wrong characters: a corrupt row used to raise ValueError straight out of int(),
            # which nothing above caught. Since 1.47 this runs over a SONG's clips on the Read Deluge path,
            # where one bad row would take down the whole read, so it raises the error this module documents.
            try:
                pos, ln, vel = int(h[0:8], 16), int(h[8:16], 16), int(h[16:18], 16)
                prob, it, fill = 100, 0, 0
                if per == 28:
                    pr = int(h[20:22], 16) & 0x7F
                    prob = max(5, min(100, pr * 5))
                    it, fill = int(h[22:26], 16), int(h[26:28], 16)
            except ValueError as e:
                raise PatternFileError(f"row {yd}: note data isn't hex ({e})") from e
            out.append((pos, ln, yd if kit else yn, vel, prob, it, fill))
    return out


def read_deluge(data: bytes, name: str = "", kind_hint: str = "") -> Pattern:
    """Parse a Deluge pattern file (Community Firmware 1.3). kind_hint 'drum' for files under RHYTHMIC/DRUM."""
    try:
        root = ET.fromstring(data.decode("utf-8", "replace").lstrip("﻿"))
    except ET.ParseError as e:
        raise PatternFileError(f"not readable XML ({e})") from e
    if root.tag != "pattern":
        raise PatternFileError("not a pattern file")
    a = root.find("attributes")
    if a is None:
        raise PatternFileError("no attributes")
    try:
        width = int(a.get("screenWidth", "384"))
        scale = int(a.get("scaleType", "0"))
        bottom = int(a.get("yNoteOfBottomRow", "0"))
    except ValueError as e:
        raise PatternFileError(f"bad attributes ({e})") from e
    kit = scale == 2
    notes = _notes_in(root, kit)
    bars = max(1, -(-width // BAR))
    kind = "melodic" if not kit else ("drum" if kind_hint == "drum" else "kit")
    return Pattern(pid="", name=name, kind=kind, bars=bars, notes=notes, root=bottom if not kit else 0,
                   source="deluge", width=width)


@dataclass
class SongClip:
    """One clip inside a Deluge SONG file, for matching against the pattern library (1.47)."""
    index: int                   # its position among the song's clips
    section: int                 # the Deluge's song section
    pattern: "Pattern"
    kit_name: str = ""           # instrumentPresetName, e.g. the kit a drum clip plays
    midi_channel: int = 0        # 1-16 for a MIDI clip, 0 otherwise
    name: str = ""               # 1.70: clipName, which is how a transition's clips are known

    @property
    def transition(self) -> bool:
        return self.name.lower().startswith("transition")


def clips_in_song(data: bytes) -> list:
    """Every clip in a Deluge song that HAS notes, as SongClips (1.47, Nigel: *populate the pattern based on
    what is actually in the deluge*).

    A song's clips carry their notes inline. They have **no name and no reference to the pattern file they
    were loaded from** - every `clipName` in Nigel's PT01 is empty - so the only way back to the library is
    the notes themselves, through `content_hash`. That is why this returns Patterns: the caller hashes them
    and looks each one up.

    Three things a clip does differently from a saved pattern file, all checked on PT01 (12 Dec 2026):
      * **`length`, not `screenWidth`**, holds how long it is (1536 = four bars).
      * **A kit clip is known by `instrumentPresetFolder="KITS"`**, not by `scaleType`, which clips do not
        carry at all. Reading `scaleType` would call every kit clip melodic and hash it on `yNote`.
      * **Kit rows are numbered by `drumIndex`** (see `_notes_in`).

    Clips with no notes are left out rather than returned empty: four of PT01's seven are empty, and an empty
    clip has nothing to match and would hash the same as every other empty one."""
    try:
        body = re.sub(rb"<\?xml[^>]*\?>", b"", data)
        root = ET.fromstring(b"<deluge-file>" + body + b"</deluge-file>")
    except ET.ParseError as e:
        raise PatternFileError(f"not readable XML ({e})") from e
    out = []
    for i, c in enumerate(root.iter("instrumentClip")):
        kit = (c.get("instrumentPresetFolder") or "").upper() == "KITS" or c.find("kitParams") is not None
        try:
            width = int(c.get("length") or c.get("screenWidth") or BAR)
            bottom = int(c.get("yNoteOfBottomRow", "0"))
            section = int(c.get("section", "0"))
            ch = int(c.get("midiChannel", "-1"))
        except ValueError:
            continue
        notes = _notes_in(c, kit, drum_index=kit)
        if not notes:
            continue
        p = Pattern(pid="", name="", kind="kit" if kit else "melodic", bars=max(1, -(-width // BAR)),
                    notes=notes, root=0 if kit else bottom, source="deluge", width=width)
        out.append(SongClip(index=i, section=section, pattern=p,
                            kit_name=c.get("instrumentPresetName") or "",
                            midi_channel=ch + 1 if ch >= 0 else 0, name=(c.get("clipName") or "").strip()))
    return out


def convert_old_set(d: dict) -> dict:
    """A copy of a set dict in a retired layout (DRUMS-1, or DRUMS-2 since 1.58) with its kit notes moved to
    the written-in standard's rows. The kick click folds into the kick; TRIG and DRUMS-2's Vocal are dropped.
    Notes that land on the same row and tick keep the louder one."""
    import copy
    out = copy.deepcopy(d)
    layout = out.get("layout") or standards.OLD_DEFAULT
    if not standards.retired(layout):
        return out
    out["standards"] = [x for x in (out.get("standards") or []) if not standards.retired(str(x))] or None
    if out["standards"] is None:
        out.pop("standards")
    table = OLD_TO_NOW.get(layout, {})
    kits = {p["id"] for p in out["parts"] if p["kind"] == "kit"}
    names = rows(standards.WRITTEN_IN)
    for pat in out["patterns"]:
        if pat["part"] not in kits:
            continue
        moved = _moved(pat["notes"], table, merge=True)
        pat["notes"] = sorted(moved, key=lambda n: (n[0], names.index(n[2]) if n[2] in names else len(names)))
    out["layout"] = standards.WRITTEN_IN
    return out


# ------------------------------------------------------------------ single patterns (Studio Manager 1.1, spec 11.2)
PATTERN_FORMAT = "pattern-manager-pattern"
PATTERN_EXT = ".pmpat"


def normal_genre(genre: str) -> str:
    """1.12: a genre as the list names it now. A pattern written before the split says 'psychill'; it means
    'psy chill', and saying so once on the way in keeps every lookup after it simple."""
    code = _genres.code_for(genre or "")
    return _genres.GENRES.get(code, "").lower() if code else (genre or "")


def genre_folder(genre: str) -> str:
    """'psy chill' -> 'Psy/Chill' (1.12). A name the list doesn't know is used as it is, so nothing is lost."""
    code = _genres.code_for(genre or "")
    parts = _genres.folder_parts(code) if code else ()
    return os.path.join(*parts) if parts else (genre or "").title()


def pattern_code(genre: str, part: str) -> str:
    """('psy chill', 'bass') -> 'PCBS'; '' when either is unknown."""
    g, p = CODE_OF_GENRE.get((genre or "").lower(), ""), PARTS.get((part or "").lower(), "")
    return g + p if g and p else ""


def split_pattern_id(pid: str):
    """'PCBS014' -> ('psy chill', 'bass', 14); None when it isn't a library pattern ID."""
    mt = PATTERN_ID.match(pid or "")
    if not mt or mt.group(1) not in GENRE_OF_CODE:
        return None
    return GENRE_OF_CODE[mt.group(1)], PART_OF_CODE[mt.group(2)], int(mt.group(3))


def guess_part(name: str, folder: str = "", kind: str = "") -> str:
    """The part a pattern is, by its name first, then its folder, then the Deluge kind (spec 16.1)."""
    words = {"drums": ("drum", "drums", "kit", "beat", "groove", "kick"), "bass": ("bass", "sub", "bassline"),
             "chords": ("chord", "chords", "pad", "pads", "stab", "stabs", "keys"), "lead": ("lead", "melody", "hook"),
             "perc": ("perc", "percussion", "shaker", "hats", "hat", "toms"), "arp": ("arp", "arpeggio", "seq"),
             "fx": ("fx", "sfx", "riser", "sweep", "noise")}
    for text in (name, folder):
        ws = re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", text or "").lower())
        for part, keys in words.items():
            if any(w in keys for w in ws):
                return part
    return "drums" if kind == "kit" else "perc" if kind == "drum" else "lead" if kind == "melodic" else ""


def _root_row(d: dict, notes) -> int:
    """The melodic bottom row: root_midi when given, else the key's root just at or below the lowest note."""
    if isinstance(d.get("root_midi"), int):
        return d["root_midi"]
    keys = [n[2] for n in notes]
    lo = min(keys) if keys else 48
    pc = NOTE.get((d.get("key") or {}).get("root", ""), lo % 12)
    return lo - ((lo - pc) % 12)


def check_pattern(d: dict) -> tuple[list, list]:
    """The checker for one pattern (spec 11.9): the set checker's rules, per pattern. -> (errors, warnings)."""
    part = (d.get("part") or "").lower()
    if part not in PARTS:
        return [f"unknown part '{d.get('part')}'"], []
    # 1.58: a file in a retired layout - or a drum file naming none, which is DRUMS-2 by history - is checked
    # as it will be LOADED, brought across first, the same rule `pattern_from_dict` applies. What that drops
    # is said here rather than discovered later; the standards claim is kept as written so a retired name in
    # it is still reported by `check_standards`.
    before: list = []
    if _is_kit(d) and isinstance(d.get("notes"), list):
        was = d.get("layout") or standards.UNSAID
        if standards.retired(was):
            table = OLD_TO_NOW.get(was, {})
            lost: dict = {}
            for n in d["notes"]:
                name = str(n[2]).lower() if isinstance(n, (list, tuple)) and len(n) > 2 else ""
                if table.get(name) == "" and name != RETIRED_ROW:      # TRIG is said by `check` itself
                    lost[name] = lost.get(name, 0) + 1
            if d.get("layout"):
                before.append(f"{was} is retired: read as {standards.WRITTEN_IN}")
            before += [f"{k} {standards.VOICE_LABELS.get(v, v)} note{'' if k == 1 else 's'}, dropped — "
                       f"{standards.WRITTEN_IN} has no row for {'it' if k == 1 else 'them'}"
                       for v, k in lost.items()]
            trig = [n for n in d["notes"]
                    if isinstance(n, (list, tuple)) and len(n) > 2 and str(n[2]).lower() == RETIRED_ROW]
            claim = d.get("standards")
            moved = bring_forward(d)
            d = dict(moved, notes=list(moved["notes"]) + trig)          # so `check` still names the TRIG
            if isinstance(claim, list):
                d["standards"] = [x for x in claim if x != standards.WRITTEN_IN]
    kind = d.get("kind") or ("kit" if part in ("drums", "perc") else "melodic")
    p = {"id": part, "kind": "kit" if kind in ("kit", "drum") else "melodic",
         "range": d.get("range") or [0, 127], "voices": d.get("voices", 16)}
    key = d.get("key") or {}
    s = {"key": key if key.get("root") else {"root": "C", "scale": "chromatic"},
         "layout": d.get("layout") or standards.WRITTEN_IN,
         "parts": [p], "sections": [{"id": "x", "name": "x"}],
         "patterns": [{"part": part, "section": "x", "bars": d.get("bars", 0), "notes": d.get("notes", [])}]}
    errs, warns = check(s)
    errs = [e.replace(f"{part}/x: ", "") for e in errs if e != "the set has no fill anywhere"]
    warns = before + [w.replace(f"{part}/x: ", "") for w in warns]
    if not errs:
        e2, w2 = check_standards(d)
        errs += e2
        warns += w2
    return errs, warns


def check_standards(d: dict) -> tuple[list, list]:
    """1.20: the standards a kit pattern says it is good for. A standard that can't place its kick is an error —
    the pattern is not good for it, whatever it claims — and anything else it can't place is a warning that names
    the voices, so the loss is recorded when the pattern is saved rather than discovered at the Deluge."""
    kind = d.get("kind") or ("kit" if (d.get("part") or "").lower() in ("drums", "perc") else "melodic")
    if kind not in ("kit", "drum"):
        return ([], ["a melodic pattern has no drum standards"]) if d.get("standards") else ([], [])
    own_name = d.get("layout") or standards.WRITTEN_IN
    own = STANDARDS.get(standards.resolve(own_name))
    if own is None:
        return [f"unknown standard '{own_name}'"], []
    voices, errs, warns = [], [], []
    for n in d.get("notes") or []:
        k = n[2] if len(n) > 2 else None
        if isinstance(k, str):
            v = standards.voice_of(own, k)
            if v not in voices:
                voices.append(v)
    for name in d.get("standards") or []:
        if name == own_name:
            continue
        tgt = STANDARDS.get(standards.resolve(name))
        if tgt is None:
            # A RETIRED name is recognised, so it is a warning and the claim is simply dropped
            # (`bring_forward` prunes it). An UNKNOWN name is a typo and stays an error. Reading the two
            # the same way would have made every pre-1.50 pattern that claims GM1 refuse to load.
            why = standards.retired(name)
            if why:
                warns.append(why)
            else:
                errs.append(f"unknown standard '{name}' "
                            f"(this app knows {', '.join(standards.names(STANDARDS))})")
            continue
        left = standards.unplaced(voices, tgt)
        stops = standards.blocked(voices, tgt)
        if stops:
            errs.append(f"{name} has no place for the "
                        f"{', '.join(standards.VOICE_LABELS.get(v, v).lower() for v in stops)}: {left[stops[0]]}")
        elif left:
            warns.append(f"{name} leaves out "
                         f"{', '.join(standards.VOICE_LABELS.get(v, v).lower() for v in left)}")
    return errs, warns


def pattern_from_dict(d: dict, path: str = "", source: str = "claude") -> Pattern:
    if d.get("format") != PATTERN_FORMAT:
        raise SetError("not a pattern file")
    for k in ("id", "name", "part", "bars", "notes"):
        if k not in d:
            raise SetError(f"missing field '{k}'")
    d = bring_forward(d)
    errs, _w = check_pattern(d)
    if errs:
        raise SetError("; ".join(errs[:6]) + (f" (and {len(errs) - 6} more)" if len(errs) > 6 else ""))
    part = d["part"].lower()
    kind = d.get("kind") or ("kit" if part in ("drums", "perc") else "melodic")
    layout = (d.get("layout") or standards.WRITTEN_IN) if kind in ("kit", "drum") else ""
    notes = [to_tuple(n, "kit" if kind in ("kit", "drum") else "melodic", layout or standards.WRITTEN_IN)
             for n in d["notes"]]
    key = d.get("key") or {}
    bpm = d.get("bpm") or ()
    if isinstance(bpm, (int, float)):
        bpm = (bpm, bpm)
    return Pattern(pid=d["id"], name=d["name"], kind=kind, bars=int(d["bars"]), notes=notes,
                   root=_root_row(d, notes) if kind == "melodic" else 0, source=source, part=part,
                   genre=normal_genre((d.get("genre") or "").lower()), path=path, comment=d.get("comment", ""),
                   revision=int(d.get("revision", 1) or 1), layout=layout, key_root=key.get("root", ""),
                   suits=[x for x in (d.get("standards") or []) if x != layout],
                   scale=key.get("scale", ""), bpm=tuple(bpm), style=list(d.get("style") or []),
                   section=str(d.get("section") or ""),
                   song=d.get("song", "") or "", origin=d.get("from") or "", data=d)


def load_pattern(path: str, source: str = "claude") -> Pattern:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        raise SetError(f"can't be read: {e}") from e
    return pattern_from_dict(d, path, source)


def notes_to_dict(notes, kind: str, layout: str = "") -> list:
    """In-memory notes as a .pmpat writes them: a row NAME rather than an index, the iteration as its text
    and the fill as its word. Shared by `pattern_to_dict` and by anything that rewrites only the notes of a
    file it is otherwise leaving alone (1.56), so the two can never drift apart."""
    kit = kind in ("kit", "drum")
    names = rows(layout) if kit else []
    out = []
    for t, ln, k, vel, prob, it, fill in notes:
        key = names[k] if kit and isinstance(k, int) and k < len(names) else (k if not kit else names[-1])
        txt = iter_text(it) if it else ""
        out.append([t, ln, key, vel, prob, (it if txt.startswith("?") else txt) or None,
                    {1: "notfill", 2: "fill"}.get(fill)])
    return out


def pattern_to_dict(p: Pattern) -> dict:
    """A .pmpat for any pattern — one Claude wrote, or one read from the Deluge or a MIDI file."""
    if p.data and p.data.get("format") == PATTERN_FORMAT:
        return json.loads(json.dumps(p.data))
    kit = p.kind in ("kit", "drum")
    notes = notes_to_dict(p.notes, p.kind, p.kit_layout)
    d = {"format": PATTERN_FORMAT, "schema": 1, "id": p.pid, "name": p.name, "revision": p.revision or 1,
         "genre": p.genre, "part": p.part, "kind": p.kind, "bars": p.bars, "notes": notes}
    if kit:
        d["layout"] = p.kit_layout
        if p.suits:
            d["standards"] = list(p.suits)
    else:
        d["root_midi"] = p.root
        if p.key_root:
            d["key"] = {"root": p.key_root, "scale": p.scale}
    if p.bpm:
        d["bpm"] = list(p.bpm)
    if p.style:
        d["style"] = p.style
    if p.section:
        d["section"] = p.section
    return d
