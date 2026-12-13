"""DRUMS-3: the standard, and the three conversions the test stage needs.

Decided with Nigel on 12 Dec 2026 (claude.ai Music Studio project, claude/drums-3-migration-brief.md).
DRUMS-3 puts every voice on bank A: row = pad = note - 35, so the kick is pad A01 / note 36 and the
sixteenth voice is pad A16 / note 51. Extras a kit carries go on 52, 53, ... in the kit's own pad order.

This is the batch job that runs OUTSIDE the app. It reuses the app's own reading, classifying and surgical
writing (`sm.kits.library.mpcnorm`), so a DRUMS-3 kit gets exactly the checks a normalized kit gets: the
map must read back as planned, must be a bijection over 0-127, and nothing outside the map may change.

Nothing here writes over an existing file. Every writer takes a destination.
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from sm.kits.library import mpcnorm            # noqa: E402
from sm.patterns import model, standards       # noqa: E402

NAME = "DRUMS-3"
BASE = 36                       # note of pad A01 and of Deluge kit row 0 (the bottom row)
FIRST_EXTRA = 52                # pad B01's note on a chromatic map

# (voice, label, the DRUMS-2 voice it comes from). Order IS the layout: index i is pad A(i+1), note 36+i.
LAYOUT = [
    ("kick", "Kick", "kick"),
    ("snare", "Snare", "snare"),
    ("chat", "Closed hat", "chat"),
    ("ohat", "Open hat", "ohat"),
    ("rim", "Rim", "rim"),
    ("clap", "Clap", "clap"),
    ("ride", "Ride", "ride"),
    ("crash", "Crash", "crash"),
    ("shaker", "Shaker", "shaker"),
    ("toml", "Tom 1 (low)", "toml"),
    ("tomm", "Tom 2 (mid)", "tomm"),
    ("tomh", "Tom 3 (high)", "tomh"),
    ("perc", "Perc/FX 1", "perc"),
    ("perc2", "Perc/FX 2", ""),
    ("perc3", "Perc/FX 3", ""),
    ("perc4", "Perc/FX 4", ""),
]
VOICES = [v for v, _l, _f in LAYOUT]
NOTES = {v: BASE + i for i, v in enumerate(VOICES)}
LABELS = {v: label for v, label, _f in LAYOUT}
DROPPED = {"kick2": "Kick 2 / rumble is not in DRUMS-3",
           "vocal": "Vocal is not in DRUMS-3",
           "click": "DRUMS-3 has no kick click",
           "trig": "TRIG left with the Syntakt"}

STANDARD = {
    "kind": "notes", "device": "Akai MPC bank A, kit converted to DRUMS-3", "positions": 128,
    "base": BASE, "written_in": False,
    "about": "Sixteen voices on pads A01-A16 (notes 36-51, chromatic from C1); a kit's extras from 52.",
    "places": dict(NOTES),
    "cant": dict(DROPPED),
}


def register() -> None:
    """Put DRUMS-3 into the app's registry for this process only (nothing is saved)."""
    if "perc4" not in standards.VOICE_LABELS:
        standards.VOICES.append(("perc4", "Perc / FX 4"))
        standards.VOICE_LABELS["perc4"] = "Perc / FX 4"
        standards.VOICE_ORDER.append("perc4")
    standards.BUILT_IN[NAME] = STANDARD
    model.STANDARDS[NAME] = STANDARD
    model.rebuild_from_standards()


# ------------------------------------------------------------------ MPC kits
def plan_notes(by_voice: dict[str, int], pads: dict[int, str]) -> tuple[list[int], list[str], list[int]]:
    """(128 new notes indexed by pad-1, voices parked silent, extra pads in the order they were numbered).

    1. each DRUMS-3 voice the kit has: its pad answers 36 + its position
    2. every other pad that holds a sample (a rumble, a vocal, a second snare...): 52, 53, ... in pad order
    3. a voice the kit has not got: its note parked on the highest empty pad, so its row is silent
    4. everything left: the unused numbers, in order, so the map stays a bijection
    """
    want: dict[int, int] = {}
    for voice, pad in by_voice.items():
        if voice in NOTES:
            want[pad] = NOTES[voice]
    extras = [p for p in sorted(pads) if pads[p] and p not in want]
    room = list(range(FIRST_EXTRA, 128)) + list(range(BASE - 1, -1, -1))   # above 51 first, then below 36
    if len(extras) > len(room):
        raise ValueError("more extra pads than free notes")
    for pad, note in zip(extras, room):
        want[pad] = note
    missing = [v for v in VOICES if v not in by_voice]
    empty = [p for p in range(128, 0, -1) if p not in pads and p not in want]
    if len(empty) < len(missing):
        raise ValueError("not enough empty pads to park the missing voices")
    for voice, pad in zip(missing, empty):
        want[pad] = NOTES[voice]
    spare = sorted(set(range(128)) - set(want.values()))
    out = [want[p] if p in want else spare.pop(0) for p in range(1, 129)]
    if sorted(out) != list(range(128)):
        raise ValueError("the new note map is not a bijection over 0-127")
    return out, missing, extras


class KitPlan(mpcnorm.Plan):
    """mpcnorm.Plan with the DRUMS-3 map. `write` (and all its checks) is inherited unchanged."""

    def __init__(self, path: str, pack: str = "", pack_id: str = "", genre: str = ""):
        self.extras: list[int] = []
        super().__init__(path, pack, pack_id, genre)
        if self.problem or not self.pads:
            return
        try:
            self.notes, self.missing, self.extras = plan_notes(self.by_voice, self.pads)
        except ValueError as e:
            self.problem = str(e)
            self.notes = []

    def report(self) -> list[str]:
        """One line per pad worth reading: where each voice and extra now answers."""
        if self.problem:
            return [f"  REFUSED: {self.problem}"]
        lines = []
        for v in VOICES:
            pad = self.by_voice.get(v)
            if pad:
                lines.append(f"  {NOTES[v]:3d}  {LABELS[v]:<13} pad {pad_name(pad)}  {self.pads.get(pad, '')}")
            else:
                lines.append(f"  {NOTES[v]:3d}  {LABELS[v]:<13} (silent - kit has none)")
        for pad in self.extras:
            lines.append(f"  {self.notes[pad - 1]:3d}  extra         pad {pad_name(pad)}  {self.pads[pad]}")
        return lines


def pad_name(pad: int) -> str:
    """1 -> A01, 17 -> B01."""
    return "ABCDEFGH"[(pad - 1) // 16] + f"{(pad - 1) % 16 + 1:02d}"


# ------------------------------------------------------------------ the Deluge's MPC kit
_MIDI_ROW = re.compile(r"\t\t<midiOutput\b.*?</midiOutput>\n", re.S)
_SOURCES = re.compile(r"(<soundSources>\n)(.*?)(\t</soundSources>)", re.S)


def deluge_kit(xml: str, channel: int = 9) -> str:
    """The Deluge kit with its rows replaced by the sixteen DRUMS-3 MIDI rows, bottom row = kick = 36.

    Built from a MIDI row the kit already has, so every setting the firmware wrote is kept; only the row's
    name, channel and note change. `channel` counts from 0 (9 is MIDI channel 10, the MPC).
    """
    rows = _MIDI_ROW.findall(xml)
    if not rows:
        raise ValueError("the kit has no MIDI row to copy")
    proto = rows[0]
    out = []
    for v in VOICES:
        row = re.sub(r'name="[^"]*"', f'name="{LABELS[v]}"', proto, count=1)
        row = re.sub(r'channel="\d+"', f'channel="{channel}"', row, count=1)
        row = re.sub(r'note="\d+"', f'note="{NOTES[v]}"', row, count=1)
        out.append(row)
    m = _SOURCES.search(xml)
    if not m:
        raise ValueError("no <soundSources>")
    new = xml[:m.start(2)] + "".join(out) + xml[m.end(2):]
    new = re.sub(r"<selectedDrumIndex>\d+</selectedDrumIndex>", "<selectedDrumIndex>0</selectedDrumIndex>", new)
    return new


# ------------------------------------------------------------------ patterns
def pattern_xml(path: str) -> tuple[str, dict]:
    """(the Deluge pattern file for a .pmpat in DRUMS-3, {voice: why it was dropped})."""
    register()
    p = model.load_pattern(path)
    rows, left = model.translated_rows(p, NAME)
    return model.deluge_xml(p, NAME), left


# ------------------------------------------------------------------ moving the pads themselves (12 Dec 2026)
# Nigel's listening test showed the note-map approach is not DRUMS-3: tapping pad A01-A16 must PLAY kick, snare,
# closed hat ... in order ("row = pad = note - 35"). So the sounds move onto the pads and the map becomes Akai's
# chromatic default (pad n answers note 35 + n). Four things travel with a pad, all found in his own kits:
#   drum.instruments[i]          the sound and everything about it (layers, envelopes, mute group, pad FX)
#   drum.padGroup.value{i}       the pad group
#   programPads.pads.value{i}    the pad's colour
#   customQLinks[].targetData[].instrumentIndex   a per-pad Q-Link names its pad by index (257 = whole program)
# Mute and simultaneous-play TARGETS also name pads; none of his kits use them, so a kit that does is refused
# rather than guessed at. The old XML .xpm format is refused too until it has been looked at.

def chromatic() -> list[int]:
    """Akai's default map: pad 1 answers 36, chromatic up, wrapping so it stays a bijection over 0-127."""
    return [(i + 36) % 128 for i in range(128)]


def _skip_string(t: str, i: int) -> int:
    i += 1
    while t[i] != '"':
        i += 2 if t[i] == "\\" else 1
    return i + 1


def _end_of_value(t: str, i: int) -> int:
    """Index just past the JSON value starting at t[i] (an object, array, string or scalar)."""
    if t[i] == '"':
        return _skip_string(t, i)
    if t[i] in "[{":
        depth = 0
        while True:
            c = t[i]
            if c == '"':
                i = _skip_string(t, i)
                continue
            if c in "[{":
                depth += 1
            elif c in "]}":
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
    j = i
    while t[j] not in ",]}":
        j += 1
    return j


def _array_elements(t: str, open_at: int) -> tuple[int, int, list[tuple[int, int]]]:
    """(start, end, [(s, e) of each element]) for the array whose '[' is at open_at."""
    assert t[open_at] == "["
    out, i = [], open_at + 1
    while True:
        while t[i] in " \t\r\n,":
            i += 1
        if t[i] == "]":
            return open_at, i + 1, out
        e = _end_of_value(t, i)
        out.append((i, e))
        i = e


def _unique(rx: str, t: str) -> re.Match:
    found = list(re.finditer(rx, t, re.S))
    if len(found) != 1:
        raise mpcnorm.Unreadable(f"expected one {rx[:30]!r}, found {len(found)}")
    return found[0]


def _permute_values(block: str, new_from_old: list[int]) -> str:
    """A {"value0": x, ...} block (no nested objects) with value{new} taking value{old}."""
    vals = {int(m.group(1)): m.group(2) for m in re.finditer(r'"value(\d+)"\s*:\s*([^,}\s]+)', block)}
    if sorted(vals) != list(range(128)):
        raise mpcnorm.Unreadable("a per-pad block does not hold 128 values")
    return re.sub(r'"value(\d+)"(\s*:\s*)([^,}\s]+)',
                  lambda m: f'"value{m.group(1)}"{m.group(2)}{vals[new_from_old[int(m.group(1))]]}', block)


_J_TARGETS = re.compile(r'"(?:muteTargets|simultPlayTargets)"\s*:\s*\{[^{}]*\}')
_X_TARGET = re.compile(r"(<(?:MuteTarget|SimultTarget)\d>)(\d+)(</)")


def _retarget(v: int, old_to_new: dict) -> int:
    """A mute / simultaneous-play target names a pad, 1-based, with 0 meaning none (12 Dec 2026, checked on
    F9 Oxide 909: the closed hat on pad 5 targets 6, 7, 8 - its three other hats). It follows its pad."""
    return old_to_new[v - 1] + 1 if 0 < v <= 128 else v


def target_pads(body: str, is_xml: bool) -> set:
    """Pads (1-based) whose instrument has any mute or simultaneous-play target - including EMPTY pads, which
    Akai use as stop pads (a pad with no sound whose only job is to cut loops off)."""
    out = set()
    if is_xml:
        for m in _X_INSTR.finditer(body):
            if any(int(v) for _a, v, _b in _X_TARGET.findall(m.group(3))):
                out.add(int(m.group(2)))
        return out
    m = _unique(r'"instruments"\s*:\s*\[', body)
    _s, _e, els = _array_elements(body, m.end() - 1)
    for i, (a, b) in enumerate(els):
        if any(int(v) for blk in _J_TARGETS.findall(body[a:b]) for v in re.findall(r":\s*(\d+)", blk)):
            out.add(i + 1)
    return out


def move_pads(body: str, new_from_old: list[int]) -> str:
    """The JSON body with pad (index) new taking everything pad old had. new_from_old[new] = old, 0-based."""
    if sorted(new_from_old) != list(range(128)):
        raise ValueError("the pad move is not a permutation of 128 pads")
    old_to_new = {o: n for n, o in enumerate(new_from_old)}
    m = _unique(r'"instruments"\s*:\s*\[', body)
    s, e, els = _array_elements(body, m.end() - 1)
    if len(els) != 128:
        raise mpcnorm.Unreadable(f"{len(els)} instruments, expected 128")
    parts = [body[a:b] for a, b in els]
    sep = body[els[0][1]:els[1][0]]                      # keep Akai's own separator
    body = body[:els[0][0]] + sep.join(parts[o] for o in new_from_old) + body[els[-1][1]:]
    for key in ("padGroup", "pads"):
        m = _unique(r'"%s"\s*:\s*\{[^{}]*\}' % key, body)
        body = body[:m.start()] + _permute_values(m.group(0), new_from_old) + body[m.end():]
    body = _J_TARGETS.sub(lambda m: re.sub(r'(:\s*)(\d+)', lambda v: v.group(1) + str(_retarget(int(v.group(2)),
                                                                                             old_to_new)),
                                           m.group(0)), body)
    body = re.sub(r'("instrumentIndex"\s*:\s*)(\d+)',
                  lambda m: m.group(1) + (str(old_to_new[int(m.group(2))]) if int(m.group(2)) < 128 else m.group(2)),
                  body)
    return mpcnorm.patch(body, chromatic(), False)


def _expected(doc: dict, new_from_old: list[int]) -> dict:
    """What move_pads must produce, done on the parsed program — the proof the text surgery is checked against."""
    import copy
    d = copy.deepcopy(doc)
    old_to_new = {o: n for n, o in enumerate(new_from_old)}
    prog = mpcnorm._program_obj(d["data"])
    ins = prog["drum"]["instruments"]
    prog["drum"]["instruments"] = [ins[o] for o in new_from_old]
    for ins in prog["drum"]["instruments"]:
        for key in ("muteTargets", "simultPlayTargets"):
            for k, v in ins.get(key, {}).items():
                ins[key][k] = _retarget(v, old_to_new)
    for owner in (prog["drum"]["padGroup"], prog["programPads"]["pads"]):
        old = dict(owner)
        for n, o in enumerate(new_from_old):
            owner[f"value{n}"] = old[f"value{o}"]
    for q in prog.get("customQLinks", []):
        for t in q.get("targetData", []):
            if t.get("instrumentIndex", 999) < 128:
                t["instrumentIndex"] = old_to_new[t["instrumentIndex"]]
    for i, n in enumerate(chromatic()):
        prog["padNoteMap"]["noteForPad"][f"value{i}"] = n
    return d


def bank_b(extras: list[int], pads: dict[int, str]) -> tuple[dict[str, int], list[int]]:
    """({voice: pad} for bank B, [pads left over]) — Nigel, 12 Dec 2026: *when there is a second kick, snare,
    open hh, closed hh, etc. map them in group b in the same positions as group a*. So B01 is the second kick,
    B02 the second snare ... B13-B16 more Perc/FX, each taken in the kit's own pad order. What still has no
    place (a third snare, a loop, a chop) follows straight after the last mirrored pad, in pad order."""
    by_type = mpcnorm._voice_of_type()
    second: dict[str, int] = {}
    left: list[int] = []

    def take(voice: str, pad: int) -> bool:
        if voice in VOICES and voice not in second:
            second[voice] = pad
            return True
        return False

    for pad in extras:
        name = pads[pad]
        low = name.lower()
        v = mpcnorm._guess_voice(akai_type_word(name), by_type)
        if v in ("kick", "kick2"):
            ok = take("kick", pad)
        elif v in ("chat", "ohat", mpcnorm.BUCKET_HAT):
            if v == "chat" or mpcnorm._SAYS_CLOSED.search(low):
                ok = take("chat", pad)
            elif v == "ohat" or mpcnorm._SAYS_OPEN.search(low):
                ok = take("ohat", pad)
            else:
                ok = take("chat", pad) or take("ohat", pad)
        elif v == mpcnorm.BUCKET_CYMBAL:
            ok = take("ride", pad)
        elif v in ("tomh", "tomm", "toml"):
            said = [t for t, rx in mpcnorm._PITCH if rx.search(low)]
            ok = any(take(t, pad) for t in (said or ["toml", "tomm", "tomh"]))
        elif v == "snare" and _RS.search(name):
            ok = take("rim", pad) or take("snare", pad)
        elif v in ("perc", "perc2", "perc3") or (not v and _is_perc_or_fx(name)):
            ok = any(take(t, pad) for t in PERC_FX)
        else:
            ok = take(v, pad) if v else False
        if not ok:
            left.append(pad)
    if len(left) > 128 - 32:
        raise ValueError("more sounds than pads")
    return second, left


_RS = re.compile(r"(?<![a-z0-9])rs(?![a-z0-9])", re.I)
PERC_FX = ("perc", "perc2", "perc3", "perc4")


def _is_perc_or_fx(sample: str) -> bool:
    """A percussion sound or a one-shot FX - what the Perc/FX pads are for."""
    from sm.samples.library import types as stypes
    found, _loop, _why = stypes.guess("x/" + sample + ".wav")
    return mpcnorm._guess_voice(sample, mpcnorm._voice_of_type()) == "perc" or "FX" in found


def akai_type_word(name: str) -> str:
    """Akai names a sample `<genre>-<type>-<name>`: `HipHop-Kik-Groove1 SM` is a kick. When the whole name
    reads as no drum voice - "Groove" and "Break" are spelled-out words that beat the short form "Kik" in
    Nigel's type list - the type field alone is asked instead (Nigel, 12 Dec 2026: *yes, try to use the
    kits*). Returns the name to classify by."""
    by_type = mpcnorm._voice_of_type()
    if mpcnorm._guess_voice(name, by_type):
        return name
    parts = name.split("-")
    if len(parts) >= 3 and mpcnorm._guess_voice(parts[1], by_type):
        return parts[1]
    return name


def classify3(pads: dict[int, str]) -> tuple[dict[str, int], list[str]]:
    """The app's classifier, plus two DRUMS-3 rules (Nigel, 12 Dec 2026):

    - *treat rs as a rimshot*: a kit with no rim takes the lowest pad whose name has RS as a word
      (BFD's "Acoustic-Snare-VT DM RS 08"), unless that pad already plays another voice.
    - *fill the perc/fx 2-4 using the same sequence when possible*: after Perc/FX 1, the kit's other
      percussion and FX one-shots fill Perc/FX 2, 3 and 4 in the kit's own pad order.
    """
    by_voice, why = mpcnorm.classify({p: akai_type_word(n) for p, n in pads.items()})
    used = set(by_voice.values())
    if "rim" not in by_voice:
        for pad in sorted(pads):
            if pad not in used and _RS.search(pads[pad]):
                by_voice["rim"] = pad
                used.add(pad)
                why.append("RS taken as the rimshot")
                break
    free = [v for v in PERC_FX if v not in by_voice]
    for pad in sorted(pads):
        if not free:
            break
        if pad not in used and pads[pad] and _is_perc_or_fx(pads[pad]):
            by_voice[free.pop(0)] = pad
            used.add(pad)
    return by_voice, why


class MovePlan:
    """DRUMS-3 by moving the sounds: pad A01..A16 = the sixteen voices, extras from B01, chromatic map."""

    def __init__(self, path: str):
        self.path, self.name = path, os.path.basename(path)
        self.problem, self.pads, self.by_voice = "", {}, {}
        self.extras: list[int] = []
        self.missing: list[str] = []
        self.new_from_old: list[int] = []
        try:
            head, body, is_xml = mpcnorm._read_text(path)
        except (mpcnorm.Unreadable, OSError) as e:
            self.problem = str(e)
            return
        import json
        self.is_xml = is_xml
        if not is_xml:
            try:
                prog = mpcnorm._program_obj(json.loads(body)["data"])
            except (ValueError, KeyError) as e:
                self.problem = f"unexpected program shape ({e})"
                return
            prog = prog  # shape checked; targets are carried, not refused (12 Dec 2026)
        self.pads = {p: s for p, s in mpcnorm.pads_of(path).items() if s}
        self.by_voice, self.why = classify3(self.pads)
        if "kick" not in self.by_voice:
            self.problem = "no kick"
            return
        slots: list = [None] * 128                       # slots[new pad index] = old pad number (1-based)
        for i, v in enumerate(VOICES):
            if v in self.by_voice:
                slots[i] = self.by_voice[v]
            else:
                self.missing.append(v)
        used = {p for p in slots if p}
        self.extras = [p for p in sorted(self.pads) if p not in used]
        if len(self.extras) > 128 - 16:
            self.problem = "more extra sounds than pads"
            return
        # an empty pad that mutes others is a stop pad: it goes with the leftovers so it still works
        self.stop_pads = sorted(p for p in target_pads(body, is_xml) if p not in self.pads)
        try:
            self.second, self.leftover = bank_b(self.extras, self.pads)
            self.leftover = self.leftover + self.stop_pads
        except ValueError as e:
            self.problem = str(e)
            return
        for v, p in self.second.items():
            slots[16 + VOICES.index(v)] = p
        # Nigel, 12 Dec 2026: *just put anything else immediately following on pad b* - the pad after the
        # last mirrored one, carrying on into bank C only when bank B is full
        start = 16 + (max(VOICES.index(v) for v in self.second) + 1 if self.second else 0)
        self.leftover_at = []
        at = start
        for p in self.leftover:
            while slots[at] is not None:
                at += 1
            slots[at] = p
            self.leftover_at.append(at)
            at += 1
        placed = used | set(self.extras) | set(self.leftover)
        spare = iter(p for p in range(1, 129) if p not in placed)
        self.new_from_old = [(slots[i] or next(spare)) - 1 for i in range(128)]
        self._head, self._body = head, body
        self._doc = None if is_xml else json.loads(body)

    @property
    def ok(self) -> bool:
        return not self.problem

    def write(self, dest: str) -> str:
        """Write the moved program to `dest` (never over the source), after proving the text surgery."""
        import json
        if not self.ok:
            raise ValueError(f"{self.name}: {self.problem}")
        if self.is_xml:
            out = move_pads_xml(self._body, self.new_from_old)
            try:
                prove_xml(self._body, out, self.new_from_old)
            except ValueError as e:
                raise ValueError(f"{self.name}: {e} — not written") from e
        else:
            out = move_pads(self._body, self.new_from_old)
            if json.loads(out) != _expected(self._doc, self.new_from_old):
                raise ValueError(f"{self.name}: the moved program does not match what was planned — not written")
        if os.path.abspath(dest) == os.path.abspath(self.path):
            raise ValueError("refusing to write over the source")
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        mpcnorm._write_text(dest, self._head, out, self.is_xml)
        return dest

    def report(self) -> list[str]:
        if self.problem:
            return [f"  REFUSED: {self.problem}"]
        lines = []
        for i, v in enumerate(VOICES):
            old = self.by_voice.get(v)
            lines.append(f"  {pad_name(i + 1)}  {BASE + i:3d}  {LABELS[v]:<13} "
                         + (f"{self.pads[old]}  (was {pad_name(old)})" if old else "(silent - kit has none)"))
        for i, v in enumerate(VOICES):
            p = self.second.get(v)
            if p:
                lines.append(f"  {pad_name(17 + i)}  {FIRST_EXTRA + i:3d}  2nd {LABELS[v]:<9} {self.pads[p]}  (was {pad_name(p)})")
        for at, p in zip(self.leftover_at, self.leftover):
            what = self.pads.get(p) or "(stop pad - no sound, mutes other pads)"
            lines.append(f"  {pad_name(at + 1)}  {BASE + at:3d}  extra         {what}  (was {pad_name(p)})")
        return lines


# ------------------------------------------------------------------ the older XML program (MPC-V, F9 Neptune)
# Same four per-pad things, spelt differently (12 Dec 2026, from his F9 Neptune kits):
#   <Instruments><Instrument number="1..128">       the sound
#   <PadGroupMap><PadGroup number="n"><Group>       the pad group
#   <ProgramPads-v2.10>{ ... "pads": {"value0".. }  the pad colours, as XML-escaped JSON
#   <QLinkAssignments> ... <Pad>0-based</Pad>       per-pad Q-Links
# plus <PadNoteMap>, which becomes chromatic. MuteTarget/SimultTarget name pads too; a kit using them is refused.
_X_INSTR = re.compile(r'(<Instrument number=")(\d+)(">.*?</Instrument>)', re.S)


def move_pads_xml(body: str, new_from_old: list[int]) -> str:
    if sorted(new_from_old) != list(range(128)):
        raise ValueError("the pad move is not a permutation of 128 pads")
    old_to_new = {o: n for n, o in enumerate(new_from_old)}
    block = _unique(r"<Instruments>.*?</Instruments>", body)
    found = _X_INSTR.findall(block.group(0))
    if [int(n) for _a, n, _b in found] != list(range(1, 129)):
        raise mpcnorm.Unreadable("<Instruments> does not hold instruments 1-128 in order")
    by_old = {int(n): rest for _a, n, rest in found}
    spans = [m.span() for m in _X_INSTR.finditer(block.group(0))]
    inner, out, prev = block.group(0), [], 0
    for new, (a, b) in enumerate(spans):
        out.append(inner[prev:a])
        moved = _X_TARGET.sub(lambda m: m.group(1) + str(_retarget(int(m.group(2)), old_to_new)) + m.group(3),
                              by_old[new_from_old[new] + 1])
        out.append(f'<Instrument number="{new + 1}' + moved)
        prev = b
    out.append(inner[prev:])
    body = body[:block.start()] + "".join(out) + body[block.end():]

    pg = _unique(r"<PadGroupMap>.*?</PadGroupMap>", body)
    groups = {int(n): g for n, g in re.findall(r'<PadGroup number="(\d+)">\s*<Group>(-?\d+)</Group>', pg.group(0))}
    if sorted(groups) != list(range(1, 129)):
        raise mpcnorm.Unreadable("<PadGroupMap> does not hold pads 1-128")
    new_pg = re.sub(r'(<PadGroup number="(\d+)">\s*<Group>)(-?\d+)(</Group>)',
                    lambda m: m.group(1) + groups[new_from_old[int(m.group(2)) - 1] + 1] + m.group(4), pg.group(0))
    body = body[:pg.start()] + new_pg + body[pg.end():]

    pads = _unique(r"&quot;pads&quot;:\s*\{[^{}]*\}", body)
    vals = {int(i): v for i, v in re.findall(r"&quot;value(\d+)&quot;:\s*(-?\d+)", pads.group(0))}
    if sorted(vals) != list(range(128)):
        raise mpcnorm.Unreadable("the pad colours do not hold 128 values")
    new_pads = re.sub(r"(&quot;value(\d+)&quot;:\s*)(-?\d+)",
                      lambda m: m.group(1) + vals[new_from_old[int(m.group(2))]], pads.group(0))
    body = body[:pads.start()] + new_pads + body[pads.end():]

    ql = re.search(r"<QLinkAssignments>.*?</QLinkAssignments>", body, re.S)
    if ql:
        new_ql = re.sub(r"(<Pad>)(\d+)(</Pad>)",
                        lambda m: m.group(1) + (str(old_to_new[int(m.group(2))]) if int(m.group(2)) < 128
                                                 else m.group(2)) + m.group(3), ql.group(0))
        body = body[:ql.start()] + new_ql + body[ql.end():]
    return mpcnorm.patch(body, chromatic(), True)


def _xml_facts(body: str) -> dict:
    """Everything a pad move may touch, read with a real XML parser - the other side of the proof."""
    import json
    import html
    import xml.etree.ElementTree as ET
    root = ET.fromstring(body.encode("utf-8"))
    prog = root.find("Program")
    instr = {int(i.get("number")): ET.tostring(i, encoding="unicode").split(">", 1)[1]
             for i in prog.find("Instruments")}
    notes = {int(p.get("number")): int(p.findtext("Note")) for p in prog.find("PadNoteMap")}
    groups = {int(p.get("number")): p.findtext("Group") for p in prog.find("PadGroupMap")}
    pp = prog.find("ProgramPads-v2.10")
    colours = json.loads(html.unescape(pp.text))["ProgramPads-v2.10"]["pads"] if pp is not None else {}
    qpads = [int(q.findtext("Pad")) for q in prog.iter("QLink") if q.findtext("Pad") is not None]
    return {"instr": instr, "notes": notes, "groups": groups, "colours": colours, "qpads": qpads}


def _blank_xml(body: str) -> str:
    for rx in (r"<Instruments>.*?</Instruments>", r"<PadNoteMap>.*?</PadNoteMap>", r"<PadGroupMap>.*?</PadGroupMap>",
               r"&quot;pads&quot;:\s*\{[^{}]*\}", r"<QLinkAssignments>.*?</QLinkAssignments>"):
        body = re.sub(rx, "", body, flags=re.S)
    return body


def prove_xml(before: str, after: str, new_from_old: list[int]) -> None:
    """Raise unless `after` is exactly `before` with the pads moved: nothing else in the file may differ."""
    if _blank_xml(before) != _blank_xml(after):
        raise ValueError("something outside the per-pad sections changed")
    a, b = _xml_facts(before), _xml_facts(after)
    old_to_new = {o: n for n, o in enumerate(new_from_old)}
    import xml.etree.ElementTree as ET
    targets_b = {int(i.get("number")): [int(t.text) for t in i if re.match(r"(Mute|Simult)Target\d$", t.tag)]
                 for i in ET.fromstring(after.encode("utf-8")).find("Program").find("Instruments")}
    targets_a = {int(i.get("number")): [int(t.text) for t in i if re.match(r"(Mute|Simult)Target\d$", t.tag)]
                 for i in ET.fromstring(before.encode("utf-8")).find("Program").find("Instruments")}
    for n, o in enumerate(new_from_old):
        if targets_b[n + 1] != [_retarget(v, old_to_new) for v in targets_a[o + 1]]:
            raise ValueError(f"pad {n + 1}'s mute targets did not follow their pads")
    strip = lambda t: re.sub(r"<((?:Mute|Simult)Target\d)>\d+</\1>", "", t)
    for n, o in enumerate(new_from_old):
        if strip(b["instr"][n + 1]) != strip(a["instr"][o + 1]):
            raise ValueError(f"pad {n + 1} did not receive pad {o + 1}'s sound intact")
        if b["groups"][n + 1] != a["groups"][o + 1]:
            raise ValueError("a pad group did not travel with its sound")
        if a["colours"] and b["colours"][f"value{n}"] != a["colours"][f"value{o}"]:
            raise ValueError("a pad colour did not travel with its sound")
    if [b["notes"][p] for p in range(1, 129)] != chromatic():
        raise ValueError("the note map is not chromatic")
    if b["qpads"] != [old_to_new[p] if p < 128 else p for p in a["qpads"]]:
        raise ValueError("a Q-Link did not follow its sound")
