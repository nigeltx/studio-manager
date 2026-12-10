"""Drum mapping standards (1.20).

A pattern's drum rows are named voices — kick, chat, tomm — and a *standard* says where each of those voices
lives on a device. DRUMS-2 is the one the library is written in and what every kit is aligned to; GM1 is
General MIDI's drum map; MPC is what an Akai MPC answers once this app has normalized its kits.

1.26 removed **Syntakt Kits**, the twelve-track arrangement, along with the rest of the Syntakt side: its only
writer was Send demo, so what was left would have been a mapping that could be printed and nothing else. A pattern declares the standard it was written in and the others it is good
for, and the send translates on the way out (Nigel, 3 December 2026: *each pattern has one or more translation
standards*).

Three things this module is careful about, because they are the whole point:

* **A standard can be unable to express a voice**, and that is recorded with its reason rather than left to be
  guessed at — GM has nothing for a rumble, and no pad of an MPC factory kit is a vocal. The send names them
  and refuses outright when the missing voice is the kick.
* **Two voices can share one place.** DRUMS-1 has three Perc / FX rows and DRUMS-2 has one, so they fold. That
  is a place, not a gap, and the notes merge.
* **The vocabulary grows.** It is the union of every standard's voices, not DRUMS-2's sixteen: an MPC drum
  program holds 128 pads, so a standard may want voices no layout of Nigel's two machines has a row for.

Nothing here imports the model: the model builds its own tables from this.
"""
from __future__ import annotations

import json
import os

FORMAT = "studio-manager-standards"

# ---------------------------------------------------------------- the vocabulary
# The union of every standard's voices, in the order a card lists them. A voice is a drum sound, not a position.
VOICES: list = [
    ("kick", "Kick"),
    ("kick2", "Kick 2 (rumble)"),
    ("click", "Kick click"),
    ("snare", "Snare"),
    ("rim", "Rim"),
    ("clap", "Clap"),
    ("chat", "Closed hat"),
    ("ohat", "Open hat"),
    ("shaker", "Shaker"),
    ("perc", "Perc / FX"),
    ("perc2", "Perc / FX 2"),
    ("perc3", "Perc / FX 3"),
    ("tomh", "High tom"),
    ("tomm", "Mid tom"),
    ("toml", "Low tom"),
    ("crash", "Crash"),
    ("ride", "Ride"),
    ("vocal", "Vocal"),
    ("trig", "TRIG"),
]
VOICE_LABELS: dict = dict(VOICES)
VOICE_ORDER: list = [v for v, _ in VOICES]
CRITICAL = ("kick",)            # a voice whose loss stops a send rather than warning about it

# ---------------------------------------------------------------- how a standard addresses a device
# rows   — a position in a Deluge kit, counted from the bottom row
# notes  — a MIDI note number
# tracks — a track and a note, for a machine with one voice per track (the Syntakt)
# pads   — a pad, given as its bank letter and number (an MPC drum program)
KINDS = ("rows", "notes", "tracks", "pads")

BUILT_IN: dict = {
    "DRUMS-2": {
        "kind": "rows", "device": "Deluge kit", "positions": 16, "written_in": True,
        "about": "The library's own layout (28 Nov 2026, widened to sixteen rows 3 Dec 2026): the eight "
                 "most-played voices on the Deluge's first screen, a vocal row at 15 and TRIG on 16. "
                 "Sixteen rows is also exactly one MPC bank, so a pad and a row line up.",
        # the names this standard's own files use for its rows, bottom row first
        "row_names": ["kick", "kick2", "snare", "rim", "clap", "chat", "ohat", "shaker", "perc", "tomh", "tomm",
                      "toml", "crash", "ride", "vocal", "trig"],
        "places": {"kick": 0, "kick2": 1, "snare": 2, "rim": 3, "clap": 4, "chat": 5, "ohat": 6, "shaker": 7,
                   "perc": 8, "perc2": 8, "perc3": 8, "tomh": 9, "tomm": 10, "toml": 11, "crash": 12, "ride": 13,
                   "vocal": 14, "trig": 15},
        "cant": {"click": "DRUMS-2 has no kick click row — a click belongs in the kick sample"},
    },
    "DRUMS-1": {
        "kind": "rows", "device": "Deluge kit", "positions": 13,
        "about": "The first layout. Patterns without a standard are read as this one.",
        # DRUMS-1's files call the mid tom "tom" and the three Perc / FX rows "fx1".."fx3"; those names stay
        # readable for ever, because every pattern written before 1.1 uses them
        "row_names": ["kick", "snare", "clap", "chat", "ohat", "tom", "ride", "shaker", "trig", "fx1", "fx2",
                      "fx3", "click"],
        "row_labels": ["Kick", "Snare", "Clap", "Closed hat", "Open hat", "Tom / zap", "Ride", "Shaker", "TRIG",
                       "Perc / FX 1", "Perc / FX 2", "Perc / FX 3", "Kick click"],
        "places": {"kick": 0, "snare": 1, "clap": 2, "chat": 3, "ohat": 4, "tomm": 5, "ride": 6, "shaker": 7,
                   "trig": 8, "perc": 9, "perc2": 10, "perc3": 11, "click": 12},
        "cant": {"kick2": "DRUMS-1 has no rumble row", "rim": "DRUMS-1 has no rim row",
                 "tomh": "DRUMS-1 has one tom row, and it is the mid tom",
                 "toml": "DRUMS-1 has one tom row, and it is the mid tom",
                 "crash": "DRUMS-1 has a ride but no crash",
                 "vocal": "DRUMS-1 has no vocal row - it predates one"},
    },
    "GM1": {
        "kind": "notes", "device": "a General MIDI kit", "positions": 47,
        # A GM kit built on the Deluge has its rows in GM's own order, so the bottom row is the first note of
        # the map. Change this if yours starts elsewhere — it decides which row each note lands on.
        "base": 35,
        "about": "General MIDI Level 1's drum map: 47 sounds, notes 35 to 81, on channel 10. The one established "
                 "standard in drum mapping, and what a pad controller's usual 4x4 arrangement is built on.",
        "places": {"kick": 36, "snare": 38, "rim": 37, "clap": 39, "chat": 42, "ohat": 46, "shaker": 70,
                   "perc": 75, "perc2": 54, "perc3": 56, "tomh": 50, "tomm": 47, "toml": 43, "crash": 49,
                   "ride": 51},
        "cant": {"kick2": "GM has no sustained sub — its two bass drums are alternates, not a kick and a rumble. "
                          "On a GM machine a rumble is a bass part, not a kit row",
                 "click": "GM has no kick click",
                 "vocal": "GM's 47 sounds are all percussion; none of them is a voice",
                 "trig": "TRIG is not a drum voice"},
        # notes GM1 (and the GS extensions) use that this vocabulary can take in, for reading a MIDI file
        "accepts": {35: "kick", 36: "kick", 37: "rim", 38: "snare", 39: "clap", 40: "snare", 41: "toml",
                    42: "chat", 43: "toml", 44: "chat", 45: "tomm", 46: "ohat", 47: "tomm", 48: "tomh",
                    49: "crash", 50: "tomh", 51: "ride", 52: "crash", 53: "ride", 54: "perc2", 55: "crash",
                    56: "perc3", 57: "crash", 59: "ride", 69: "shaker", 70: "shaker", 75: "perc", 76: "perc",
                    77: "perc", 82: "shaker"},
    },
    "MPC": {
        "kind": "notes", "device": "Akai MPC, kit normalized by this app", "positions": 128,
        # 1.33, named "MPC DRUMS-2" until 1.33.2. What the MPC answers once its kits have been normalized
        # (Section 29): every drum program on the card and on the internal drive had its pad-to-note map
        # rewritten so that each voice sounds on the note below, whatever pad the sound happens to sit on.
        # So this is not a guess about Akai's layout - it is a contract the app itself enforced, and
        # `kits/library/mpcnorm.py` writes exactly these numbers. It replaced `MPC Factory`, which guessed at
        # the six pads Akai's factory kits agree on and left twelve voices unplaced; once every kit answers
        # these notes there is nothing left for a guess to do, so 1.33.2 removed it. The name is plain "MPC"
        # for the same reason (Nigel, 9 Dec 2026: *MPC Drums-2 can then just become MPC, because drums 2 is
        # the standard*) - there is only one thing the MPC answers now, so it needs no qualifier.
        #
        # Thirteen of the fourteen are General MIDI's own note for that voice, so a GM1 pattern plays a
        # normalized kit correctly too. Two differ, and both deliberately:
        #   kick2 -> 35. GM1 places no rumble at all (its 35 is a second bass drum). A sub kick on its own pad
        #           is ordinary on an MPC, so it gets 35, which is the note next to the kick and free in GM1.
        #   perc  -> 56. GM1 puts perc on 75 and its third perc on 56. One number had to be picked and written
        #           into 441 kits; 56 is the one that was written, so 56 is what this standard says. Changing it
        #           would mean rewriting every kit, not editing this line.
        "base": 35,
        "about": "The DRUMS-2 voices as MIDI notes on an MPC whose kits this app has normalized. Thirteen are "
                 "General MIDI's own note, so a GM1 pattern plays a normalized kit too; the rumble takes 35, "
                 "which GM1 leaves free, and perc takes 56. The Deluge sequences and the MPC makes the sound, "
                 "so these numbers are the contract between the two instruments.",
        "places": {"kick": 36, "kick2": 35, "snare": 38, "rim": 37, "clap": 39,
                   "chat": 42, "ohat": 46, "shaker": 70, "perc": 56,
                   "tomh": 50, "tomm": 47, "toml": 43, "crash": 49, "ride": 51},
        # Only what the normalizer actually places is claimed. A voice below is one no kit was normalized for,
        # so promising a note for it would be a promise about a pad that nothing was put on.
        "cant": {"click": "not placed; the normalizer has no sample type for a kick click",
                 "perc2": "not placed; one perc note is written, on 56",
                 "perc3": "not placed; one perc note is written, on 56",
                 "vocal": "not placed; no kit was normalized with a vocal pad",
                 "trig": "TRIG is not a drum voice"},
    },
    "TR-8S": {
        "kind": "notes", "device": "Roland TR-8S", "positions": 11,
        # 1.44, the day the machine arrived (Nigel, 10 Dec 2026). **Nothing is changed on the instrument**
        # (*i don't want to change anything on the tr-8s if i can avoid it*), so every note below is Roland's
        # own factory number and this standard is purely a description of a stock TR-8S.
        #
        # **Roland ship it speaking General MIDI.** The MIDI Implementation Chart (TR-8S_MIDIImpleChart_
        # eng02_W.pdf, v1.10) gives BD 36, SD 38, RS 37, HC 39, CH 42, OH 46, LT 43, MT 47, HT 50, CC 49,
        # RC 51 on channel 10, and every one is the note GM1 uses for the same DRUMS-2 voice. So none of the
        # eleven numbers here is a decision; the only decisions were which voices to put on which track.
        #
        # **Eleven tracks against sixteen voices**, so five are given up. Nigel chose which (10 Dec: *i will
        # use tom 1 for tom, tom 2 for shaker, and tom 3 for fx*, and MT for the tom - DRUMS-1's precedent for
        # a single tom row, and the note the MPC uses for one). LT and HT therefore carry a shaker and an FX
        # sample while keeping their factory notes, which is the one place this standard **departs from GM1's
        # meaning rather than its numbers**: 43 and 50 are GM's low and high toms, and here they are the
        # shaker and the FX. Which of the two tracks takes which sample is his to swap - the standard records
        # the note, not the track.
        #
        # **The cost, recorded so nobody re-derives it**: leaving the machine stock means this is NOT a subset
        # of `MPC`, which answers shaker on 70 and perc on 56. Nine voices land on the same Deluge kit row for
        # both machines and two do not, so **the TR-8S wants a Deluge kit of its own** - shaker on row 9 and
        # the FX on row 16, where the MPC's kit has them on 36 and 22. Re-pointing LT and HT at
        # UTILITY:MIDI:Inst Note to 70 and 56 would collapse the two into one kit; that was offered and
        # declined, and it is the only thing standing between them.
        "base": 35,
        "about": "A stock Roland TR-8S, nothing changed on the instrument. All eleven notes are Roland's "
                 "factory numbers, which are General MIDI's own; the difference is that the two tom tracks "
                 "not used for the tom carry a shaker and an FX sample, so 43 and 50 mean those here rather "
                 "than the low and high toms. Channel 10 unless you have moved it.",
        "places": {"kick": 36, "snare": 38, "rim": 37, "clap": 39, "chat": 42, "ohat": 46,
                   "tomm": 47, "shaker": 43, "perc": 50, "crash": 49, "ride": 51},
        "cant": {"kick2": "the TR-8S has eleven tracks and no spare for a sustained sub; on this machine a "
                          "rumble is a bass part, as it is on a GM kit",
                 "click": "no kick click track - a click belongs in the BD sample",
                 "tomh": "the HT track carries the FX sample, so MT is the tom",
                 "toml": "the LT track carries the shaker, so MT is the tom",
                 "perc2": "one FX track, on 50",
                 "perc3": "one FX track, on 50",
                 "vocal": "none of the eleven tracks is a voice",
                 "trig": "TRIG is not a drum voice, and the TR-8S's TRIGGER OUT is off by default"},
        # For reading a MIDI file recorded off the machine, in THIS standard's terms: 43 and 50 are the
        # shaker and the FX here, whatever GM1 calls them. **Roland's ALT notes are deliberately absent** -
        # the chart gives every instrument a second number (BD 35, SD 40, LT 41, MT 45, HT 48, RS 56, HC 54,
        # CH 44, OH 58, CC 61, RC 63) and nothing on a stock machine sends them unless ALT is switched on.
        "accepts": {36: "kick", 38: "snare", 37: "rim", 39: "clap", 42: "chat", 46: "ohat",
                    47: "tomm", 43: "shaker", 50: "perc", 49: "crash", 51: "ride"},
    },
}
WRITTEN_IN = "DRUMS-2"          # what a pattern is written in when it doesn't say
OLD_DEFAULT = "DRUMS-1"         # what a pattern with no standard at all is read as

# Names a standard used to go by. Like `marker.OLD` and `trash.OLD`, this **stays for ever**: the name is
# written into a `.pmpat`'s `standards` claim, into a saved `send_standards` setting, and into the file name a
# send gives a translation on the card, so dropping an old name would make the app fail to recognise its own
# past work. `resolve()` is the only way to read one - never compare a name by hand.
#   1.33.2  MPC DRUMS-2 -> MPC, and MPC Factory -> MPC. MPC Factory placed six voices by guessing at what
#           Akai's factory kits agree on; the normalization made every kit answer the full map, so a pattern
#           that was good for the guess is good for the real thing.
OLD_NAMES = {"MPC DRUMS-2": "MPC", "MPC Factory": "MPC"}


def resolve(name: str) -> str:
    """The name a standard goes by now. Unknown names come back unchanged, so a typo still reads as a typo."""
    return OLD_NAMES.get(name, name)


def _file(root: str) -> str:
    from sm import marker
    return os.path.join(root, "Patterns", marker.NAME, "standards.json")


def _ints(std: dict) -> dict:
    """JSON has no integer keys, so a standard that came through a file (or a copy) has "35" where it wants 35.
    `accepts` is the only such table, and the MIDI import reads it."""
    acc = std.get("accepts")
    if acc:
        std["accepts"] = {int(k): v for k, v in acc.items()}
    return std


def load(root: str = "") -> dict:
    """The built-in standards, with Nigel's own merged over them. His file is the one that counts for a name
    they both hold, so a built-in can be corrected without a release."""
    out = {k: _ints(json.loads(json.dumps(v))) for k, v in BUILT_IN.items()}
    if not root:
        return out
    try:
        with open(_file(root), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return out
    for name, std in (d.get("standards") or {}).items():
        if isinstance(std, dict) and std.get("kind") in KINDS:
            std["mine"] = True
            out[name] = _ints(std)
    return out


def save(root: str, mine: dict) -> None:
    """Write back only the standards that are Nigel's — a built-in he hasn't touched stays in the app."""
    p = _file(root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    body = {name: {k: v for k, v in std.items() if k != "mine"} for name, std in mine.items()}
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"format": FORMAT, "schema": 1, "standards": body}, f, indent=2)
    os.replace(tmp, p)


def names(all_std: dict) -> list:
    """Written-in standards first, then the rest by name, so a card's columns start where the library is."""
    return sorted(all_std, key=lambda n: (not all_std[n].get("written_in"), n))


def place(std: dict, voice: str):
    """Where this voice sits in this standard, in the standard's own terms, or None if it can't be placed."""
    return (std.get("places") or {}).get(voice)


def why_not(std: dict, voice: str) -> str:
    """Why a voice has no place. A reason that was written down beats one worked out at the time."""
    if place(std, voice) is not None:
        return ""
    said = (std.get("cant") or {}).get(voice)
    if said:
        return said
    if voice not in VOICE_LABELS:
        return f"'{voice}' is not a voice"
    return f"{std.get('device') or 'this device'} has no place for the {VOICE_LABELS[voice].lower()}"


def shared(std: dict, voice: str) -> list:
    """The other voices that land on the same place — DRUMS-1's three Perc / FX rows fold into DRUMS-2's one."""
    at = place(std, voice)
    if at is None:
        return []
    return [v for v, p in (std.get("places") or {}).items() if p == at and v != voice]


def text(std: dict, voice: str) -> str:
    """The cell on the mapping card: where this voice lands, said the way the device says it."""
    at = place(std, voice)
    if at is None:
        return ""
    kind = std.get("kind")
    if kind == "rows":
        return f"row {at + 1}"
    if kind == "notes":
        return f"note {at}"
    if kind == "tracks":
        trk, note = at
        return f"track {trk}" + (f" · note {note}" if note != 60 else "")
    if kind == "pads":
        return f"pad {at}"
    return str(at)


def row_names(std: dict) -> list:
    """For a rows standard, the names its own files use, bottom row first. These are what a .pmpat holds, and
    they are not always the vocabulary's name for the voice: DRUMS-1 writes "tom" and "fx1"."""
    if std.get("row_names"):
        return list(std["row_names"])
    places = std.get("places") or {}
    best: dict = {}
    for v in VOICE_ORDER:                      # VOICE_ORDER decides which voice names a shared row
        at = places.get(v)
        if isinstance(at, int) and at not in best:
            best[at] = v
    return [best.get(i, "") for i in range(max(best) + 1 if best else 0)]


def row_labels(std: dict) -> list:
    """The labels a card or the step view shows for a rows standard, in row order."""
    if std.get("row_labels"):
        return list(std["row_labels"])
    return [VOICE_LABELS.get(voice_of(std, n), n.title()) for n in row_names(std)]


def voice_of(std: dict, row_name: str) -> str:
    """The vocabulary's voice for one of this standard's own row names — "fx2" in DRUMS-1 is perc2."""
    if row_name in (std.get("places") or {}):
        return row_name
    rn = row_names(std)
    if row_name in rn:
        at = rn.index(row_name)
        for v in VOICE_ORDER:
            if (std.get("places") or {}).get(v) == at:
                return v
    return row_name


def translate(voice: str, to_std: dict):
    """A voice's place in the target standard, or None. Patterns keep voices, not positions, so this is the
    whole of the translation — the index a kit pattern carries is only an index into its own standard."""
    return place(to_std, voice)


def unplaced(voices, to_std: dict) -> dict:
    """{voice: why} for every voice of this pattern the target can't express."""
    return {v: why_not(to_std, v) for v in voices if place(to_std, v) is None}


def blocked(voices, to_std: dict) -> list:
    """The unplaceable voices that must stop a send rather than warn: losing a third tom is a choice, losing
    the kick is a broken pattern."""
    return [v for v in CRITICAL if v in set(voices) and place(to_std, v) is None]


def suits(voices, to_std: dict) -> bool:
    return not unplaced(voices, to_std)


def row_for(std: dict, voice: str):
    """The Deluge kit row this voice lands on in this standard, or None when it has no place in it. A notes
    standard can be a Deluge kit too — a GM kit has its rows in GM's order — so its note becomes a row by its
    distance from the standard's bottom note. A tracks or pads standard is not a Deluge kit at all."""
    at = place(std, voice)
    if at is None:
        return None
    kind = std.get("kind")
    if kind == "rows":
        return at
    if kind == "notes" and std.get("base") is not None:
        row = at - int(std["base"])
        return row if row >= 0 else None
    return None


def is_deluge_kit(std: dict) -> bool:
    return std.get("kind") == "rows" or (std.get("kind") == "notes" and std.get("base") is not None)


def parse(std: dict, said: str):
    """A cell typed on the mapping card -> a place, or None for "it has no place here". Read in the standard's
    own terms and forgiving about the words: "row 3", "3", "track 8 · note 55", "8/55" all land."""
    nums = [int(x) for x in __import__("re").findall(r"\d+", said or "")]
    if not nums:
        return None
    kind = std.get("kind")
    if kind == "rows":
        return max(0, nums[0] - 1)                      # the card counts rows from 1, as the Deluge does
    if kind == "notes":
        return nums[0]
    if kind == "tracks":
        return [nums[0], nums[1] if len(nums) > 1 else 60]
    if kind == "pads":
        return nums[0]
    return nums[0]


def set_place(std: dict, voice: str, at, why: str = "") -> None:
    """Put a voice somewhere in this standard, or take it out and say why. Editing a built-in makes it Nigel's:
    his standards.json is what counts for a name they both hold, so a correction survives the next release."""
    std.setdefault("places", {})
    std.setdefault("cant", {})
    if at is None:
        std["places"].pop(voice, None)
        std["cant"][voice] = why or why_not(std, voice)
    else:
        std["places"][voice] = at
        std["cant"].pop(voice, None)
    std["mine"] = True
