"""Drum mapping standards (1.20).

A pattern's drum rows are named voices — kick, chat, tomm — and a *standard* says where each of those voices
lives on a device. DRUMS-3 is the one the library is written in and what every kit is converted to (1.58);
MPC is what an Akai MPC answered from 1.33 to 1.56, when this app normalized its kits by note map. DRUMS-1,
DRUMS-2 and GM1 are retired, and still recognised so an old file is brought across rather than refused.

A pattern declares the standard it was written in and the others it is good for, and the send translates on
the way out (Nigel, 3 December 2026: *each pattern has one or more translation standards*). The standards for
machines Nigel no longer owns went in 1.26 (Syntakt Kits) and 1.46 (TR-8S); HISTORY.md says what they held.

Three things this module is careful about, because they are the whole point:

* **A standard can be unable to express a voice**, and that is recorded with its reason rather than left to be
  guessed at — GM has nothing for a rumble, and no pad of an MPC factory kit is a vocal. The send names them
  and refuses outright when the missing voice is the kick.
* **Two voices can share one place.** MPC has one Perc / FX note and DRUMS-3 has four, so they fold. That
  is a place, not a gap, and the notes merge.
* **The vocabulary grows.** It is the union of every standard's voices, not DRUMS-3's seventeen: an MPC drum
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
    ("perc4", "Perc / FX 4"),
    ("tomh", "High tom"),
    ("tomm", "Mid tom"),
    ("toml", "Low tom"),
    ("crash", "Crash"),
    ("ride", "Ride"),
    ("vocal", "Vocal"),
]
# 1.50: TRIG left the vocabulary with the row. `VOICES` is the union of what the standards place, and no
# live standard places it any more, so keeping it only put a dead row on the mapping card — on the one
# screen Nigel reads mappings from, labelled with the thing he asked to remove. `VOICE_LABELS.get` falls
# back to the raw name, which is what `standards.D1_VOICES` needs when it brings a DRUMS-1 file across.
RETIRED_VOICES: dict = {"trig": "TRIG"}
VOICE_LABELS: dict = dict(VOICES, **RETIRED_VOICES)
VOICE_ORDER: list = [v for v, _ in VOICES]
CRITICAL = ("kick",)            # a voice whose loss stops a send rather than warning about it

# ---------------------------------------------------------------- how a standard addresses a device
# rows   — a position in a Deluge kit, counted from the bottom row
# notes  — a MIDI note number
# pads   — a pad, given as its bank letter and number (an MPC drum program)
# 1.46 dropped **tracks** (a track and a note, for a machine with one voice per track). The Syntakt was its
# only device and Send demo its only writer; both went in 1.26, so for three releases a tracks standard could
# be created and then do nothing at all. Re-add it with its writer, not before.
KINDS = ("rows", "notes", "pads")

BUILT_IN: dict = {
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
        "about": "What an MPC kit normalized from 1.33 to 1.56 answers: each voice on a note, whatever pad its "
                 "sound sits on. Thirteen are General MIDI's own note; the rumble takes 35 and perc takes 56. "
                 "Kits converted since 1.57 answer DRUMS-3 instead, with the sounds moved onto bank A.",
        "places": {"kick": 36, "kick2": 35, "snare": 38, "rim": 37, "clap": 39,
                   "chat": 42, "ohat": 46, "shaker": 70, "perc": 56,
                   "tomh": 50, "tomm": 47, "toml": 43, "crash": 49, "ride": 51},
        # Only what the normalizer actually places is claimed. A voice below is one no kit was normalized for,
        # so promising a note for it would be a promise about a pad that nothing was put on.
        "cant": {"click": "not placed; the normalizer has no sample type for a kick click",
                 "perc2": "not placed; one perc note is written, on 56",
                 "perc3": "not placed; one perc note is written, on 56",
                 "vocal": "not placed; no kit was normalized with a vocal pad",
                 "trig": "TRIG went with the Syntakt in 1.26"},
    },
    "DRUMS-3": {
        # 1.57 (Nigel, 12 Dec 2026: *migrate to the drums-3 standard*). Every voice on the MPC's bank A:
        # row = pad = note - 35, so the kick is pad A01 and note 36 and a Deluge kit's bottom row, and the
        # sixteenth voice is pad A16, note 51. The MPC kits are converted by MOVING their sounds onto these
        # pads (`kits/library/mpcmove.py`), so the numbers here are Akai's own chromatic default and the
        # pads, the notes and the Deluge rows are one and the same thing. Settled by ear on his MPC.
        # 1.58 (Nigel, 12 Dec 2026: *make sure that they are now DRUMS-3*): the library is WRITTEN in it too,
        # so a .pmpat's kit rows are this standard's rows - row = note - 36, `row_names` below - and a send in
        # DRUMS-3 is the pattern's own rows, untranslated.
        "kind": "notes", "device": "Akai MPC bank A, kit converted to DRUMS-3", "positions": 128, "base": 36,
        "written_in": True,
        "about": "Sixteen voices on pads A01-A16 (notes 36-51, chromatic from C1): kick, snare, closed hat, "
                 "open hat, rim, clap, ride, crash, shaker, three toms low to high, Perc/FX 1-4. A kit's second "
                 "sounds mirror onto bank B and its extras follow them; a rumble plays the second kick on B01 "
                 "(note 52), which is left empty on a kit that has none.",
        "places": {"kick": 36, "snare": 37, "chat": 38, "ohat": 39, "rim": 40, "clap": 41, "ride": 42,
                   "crash": 43, "shaker": 44, "toml": 45, "tomm": 46, "tomh": 47, "perc": 48, "perc2": 49,
                   "perc3": 50, "perc4": 51,
                   # 1.57.1, Nigel: *rumble on second kick* - pad B01, the bank-B mirror of the kick
                   "kick2": 52},
        "cant": {"vocal": "DRUMS-3 has no vocal row (vocals go on their own MPC program)",
                 "click": "DRUMS-3 has no kick click - a click belongs in the kick sample",
                 "trig": "TRIG went with the Syntakt in 1.26"},
    },
    "Syntakt": {
        # 1.64 (Nigel, 16 Dec 2026: *I'm using the syntakt as a substitute for the mpc at the moment. I indeed
        # need the mapping kept in the app*). The Syntakt has twelve tracks - 1-8 digital, 9-11 analog drum,
        # 12 the analog cymbal track - and notes 0-11 trigger tracks 1-12 at their set pitch on any track
        # channel or the Auto Channel. So this is NOT a Deluge kit standard: no base, and nothing is ever sent
        # in it. DRUMS-3 patterns are sent as they are and the Deluge's Syntakt kit (`kits/library/drumkits.py`,
        # Kits > Deluge drum kits...) has DRUMS-3's seventeen rows, each sending the note below. Folding sixteen
        # voices onto twelve tracks happens in the KIT, which is why a pattern needs no second file.
        # The places are his, row by row, after swapping the rim onto analog 11 and the toms onto digital 3.
        # Shared tracks sound alike and cannot layer: ride and crash never need to sound together (his words).
        "kind": "notes", "device": "Elektron Syntakt, played by the Deluge's Syntakt kit", "positions": 12,
        "track_notes": True, "deluge_kit": "Syntakt", "channel": 10,
        "about": "Twelve tracks, note = track - 1, on MIDI channel 10. Kick, snare and rim on analog tracks 9-11, "
                 "ride and crash sharing the analog cymbal track 12; hats, clap, shaker, the three toms, Perc/FX "
                 "and the rumble on digital tracks 1-8. DRUMS-3 patterns play on it unchanged through the "
                 "Deluge's Syntakt kit; voices that share a track sound alike and cannot layer.",
        "places": {"chat": 0, "ohat": 1, "toml": 2, "tomm": 2, "tomh": 2, "clap": 3, "shaker": 4,
                   "perc": 5, "perc3": 5, "perc2": 6, "perc4": 6, "kick2": 7, "kick": 8, "snare": 9,
                   "rim": 10, "ride": 11, "crash": 11},
        "cant": {"vocal": "the Syntakt has no vocal track",
                 "click": "the Syntakt kit has no kick click - a click belongs in the kick",
                 "trig": "TRIG went with the Syntakt in 1.26"},
    },
    "Tonverk": {
        # 1.74 (Nigel, 1 Jan 2027: *This will be my new drum machine ... make it a drum target*). A Tonverk drum
        # kit is a Subtracks instrument: eight sounds on ONE track, played by eight fixed notes (`subtracks`,
        # manual OS 1.5.2 section 8.4). DRUMS-3 has sixteen voices, so a kit is TWO tracks, on channels 10 and
        # 11 (his answer: *you can use channels 10 and 11*). Both tracks answer the SAME eight notes and only
        # the channel tells them apart, so a place here is the SOUND counted over both tracks, 0-15, and never
        # a note: `sends` turns it into the track, the sound and the note. Proven on his Tonverk the same day
        # (the Tonverk Bench Test: all sixteen in order, velocity, both tracks at once).
        # Like the Syntakt it has no base and nothing is ever sent in it; the Deluge's TONVERK kit does it.
        "kind": "notes", "device": "Elektron Tonverk, played by the Deluge's Tonverk kit", "positions": 16,
        "subtracks": [60, 62, 64, 65, 67, 69, 71, 72], "deluge_kit": "Tonverk", "channel": 10,
        "about": "Two tracks of eight sounds, on MIDI channels 10 and 11. Track 1: kick, snare, hats, rim, clap, "
                 "ride, crash. Track 2: shaker, three toms low to high, Perc/FX 1-4. The rumble shares "
                 "Perc/FX 4. DRUMS-3 patterns play on it unchanged through the Deluge's Tonverk kit.",
        "places": {"kick": 0, "snare": 1, "chat": 2, "ohat": 3, "rim": 4, "clap": 5, "ride": 6, "crash": 7,
                   "shaker": 8, "toml": 9, "tomm": 10, "tomh": 11, "perc": 12, "perc2": 13, "perc3": 14,
                   "perc4": 15, "kick2": 15},
        "cant": {"vocal": "the Tonverk kit has no vocal sound (vocals go on a track of their own)",
                 "click": "the Tonverk kit has no kick click - a click belongs in the kick sample",
                 "trig": "TRIG went with the Syntakt in 1.26"},
    },
}
WRITTEN_IN = "DRUMS-3"         # what the library is written in (1.58; DRUMS-2 from 1.1 to 1.57)
UNSAID = "DRUMS-2"              # what a kit .pmpat that names no layout was written in: every one is pre-1.58
OLD_DEFAULT = "DRUMS-1"         # what a SET with no layout at all is read as

# Names a standard used to go by. Like `marker.OLD` and `trash.OLD`, this **stays for ever**: the name is
# written into a `.pmpat`'s `standards` claim, into a saved `send_standards` setting, and into the file name a
# send gives a translation on the card, so dropping an old name would make the app fail to recognise its own
# past work. `resolve()` is the only way to read one - never compare a name by hand.
#   1.33.2  MPC DRUMS-2 -> MPC, and MPC Factory -> MPC. MPC Factory placed six voices by guessing at what
#           Akai's factory kits agree on; the normalization made every kit answer the full map, so a pattern
#           that was good for the guess is good for the real thing.
OLD_NAMES = {"MPC DRUMS-2": "MPC", "MPC Factory": "MPC"}

# ---------------------------------------------------------------- retired in 1.50, and still recognised
# Nigel, 12 Dec 2026: *remove the TRIG row, I'm never going to use it*, *why are we keeping drums-1?* and
# *get rid of gm, i'm never going to use it*. Both left the registry, so neither is on the mapping card and
# neither can be sent. **The names stay for ever**, the same rule as `marker.OLD` and `trash.OLD`: a name is
# written into a `.pmpat`'s `standards` claim, into a saved `send_standards`, and into the file name a send
# gave a translation on the card. A retired name is recognised and REPORTED, never half-read.
RETIRED = {
    "DRUMS-1": "DRUMS-1 was retired in 1.50. A pattern in it is brought across to DRUMS-3.",
    # 1.58, Nigel 12 Dec 2026: *make sure that they are now DRUMS-3*. The kits moved in 1.57; this moved the
    # library, so nothing is written in DRUMS-2 any more and nothing can be sent in it.
    "DRUMS-2": "DRUMS-2 was retired in 1.58. A pattern in it is brought across to DRUMS-3 (its Vocal and TRIG "
               "notes are dropped).",
    "GM1": "GM1 was retired in 1.50. Its note map is still what a MIDI file's drum notes are read as.",
}

# DRUMS-1's thirteen rows, bottom row first, **with TRIG still on row 8**. That is the whole reason DRUMS-1
# was retired rather than having TRIG taken out of it: TRIG at row 8 of 13 is load-bearing in the files that
# declare DRUMS-1, because removing the row would shift Perc / FX 1-3 and the kick click down one. A DRUMS-1
# that cannot read a DRUMS-1 file is worse than no DRUMS-1 at all. Read by exactly one thing,
# `model.OLD_TO_NOW`, which brings a stray old file across.
D1_ROWS = ["kick", "snare", "clap", "chat", "ohat", "tom", "ride", "shaker", "trig", "fx1", "fx2", "fx3",
           "click"]
# DRUMS-1's own row names -> this vocabulary's voices. Its files call the mid tom "tom" and the three
# Perc / FX rows "fx1".."fx3"; those names stay readable for ever, because every pattern written before 1.1
# uses them.
D1_VOICES = {"kick": "kick", "snare": "snare", "clap": "clap", "chat": "chat", "ohat": "ohat", "tom": "tomm",
             "ride": "ride", "shaker": "shaker", "trig": "trig", "fx1": "perc", "fx2": "perc2",
             "fx3": "perc3", "click": "click"}

# DRUMS-2's fifteen rows as 1.50-1.57 wrote them, bottom row first, frozen for the same reason as D1_ROWS.
# Its row names ARE the vocabulary's voices, so it needs no voice table; `trig` is kept because a pre-1.50
# file still carries it. Every .pmpat written before 1.58 is in these rows.
D2_ROWS = ["kick", "kick2", "snare", "rim", "clap", "chat", "ohat", "shaker", "perc", "tomh", "tomm", "toml",
           "crash", "ride", "vocal"]
D2_VOICES = {n: n for n in D2_ROWS + ["trig"]}
# 1.58: DRUMS-2 as a standard that can still be READ, though never written or sent. Every Deluge song made
# before 1.57 holds its drum clips in these rows, and Read Deluge and the take-back have to recognise them
# as the patterns they came from - so the clip matching and `rows_back` can measure against it. It is not in
# the registry: nothing lists it, ticks it or sends it (`model.readable_standard`).
FROZEN = {"DRUMS-2": {"kind": "rows", "device": "Deluge kit, DRUMS-2 (retired in 1.58)", "positions": 15,
                      "row_names": list(D2_ROWS), "places": {v: i for i, v in enumerate(D2_ROWS)},
                      "cant": {}}}

# A retired rows standard -> (its own row name -> the vocabulary's voice). What `model.OLD_TO_NOW` is built
# from, and the only place either retired layout is still described.
OLD_ROWS = {"DRUMS-1": D1_VOICES, "DRUMS-2": D2_VOICES}

# General MIDI Level 1's drum map as a note -> voice table: notes 35 to 81 on channel 10, plus the GS
# extensions this vocabulary can take in. **This is not a device Nigel chose** - it is what the drum notes in
# ANY MIDI file mean, so the MIDI import needs it whatever is in the registry. `midifile.py` is its only
# reader, and it read it off the GM1 standard until 1.50; a `.get("GM1", {})` default meant retiring GM1
# would have left the map EMPTY and every imported drum file landing nowhere, in silence.
GM_ACCEPTS = {35: "kick", 36: "kick", 37: "rim", 38: "snare", 39: "clap", 40: "snare", 41: "toml",
              42: "chat", 43: "toml", 44: "chat", 45: "tomm", 46: "ohat", 47: "tomm", 48: "tomh",
              49: "crash", 50: "tomh", 51: "ride", 52: "crash", 53: "ride", 54: "perc2", 55: "crash",
              56: "perc3", 57: "crash", 59: "ride", 69: "shaker", 70: "shaker", 75: "perc", 76: "perc",
              77: "perc", 82: "shaker"}


# Where a trigger row USED to be, by standard. DRUMS-2 lost TRIG from row 15 in 1.50 and DRUMS-1 is retired
# with TRIG on row 8, so neither standard can be asked where its trigger row is any more - but the files are
# full of them. Nigel's library alone held 219 TRIG notes in seventeen patterns, and anything sent to the card
# before 1.50, kept in an Archive revision, restored from a library's trash, or written by a second PC that
# has not migrated yet still carries them. 1.48.1's clip matching works by setting those notes aside
# (`model.without_triggers`), so without this table `trigger_rows` would come back empty and his whole drum
# library would read as "not in the library" again - which is the bug 1.48.1 existed to fix.
WAS_TRIGGER_ROW = {"DRUMS-2": 15, "DRUMS-1": 8}


def retired(name: str) -> str:
    """Why `name` is no longer a standard, or "" if it is one (or was never heard of)."""
    return RETIRED.get(resolve(name), "")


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
        if name in RETIRED:
            # 1.58: an edited DRUMS-2 saved before it was retired would otherwise come back into the registry
            # from his own file, and the library would have two standards claiming to be the written-in one.
            continue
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
    """The other voices that land on the same place — MPC's one Perc / FX note takes all three of DRUMS-1's."""
    at = place(std, voice)
    if at is None:
        return []
    return [v for v, p in (std.get("places") or {}).items() if p == at and v != voice]


NOTE_LETTERS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def note_name(n: int) -> str:
    """A MIDI note as the Deluge names it: middle C (60) is C3, so note 0 is C-2. The MPC names it the same
    way; the Syntakt's own screen calls note 0 C0, which is why the card gives the number as well."""
    return f"{NOTE_LETTERS[n % 12]}{n // 12 - 2}"


def sends(std: dict, at: int) -> tuple:
    """(track from 0, sound from 1 or 0, note) for a place in this standard. Only a standard with `subtracks`
    spreads its places over tracks (1.74, the Tonverk); for every other one the place IS the note, on track 0."""
    notes = std.get("subtracks")
    if not notes:
        return 0, 0, at
    track, i = divmod(int(at), len(notes))
    return track, i + 1, notes[i]


def tracks(std: dict) -> int:
    """How many tracks, so MIDI channels, this standard's places need."""
    notes = std.get("subtracks")
    return -(-int(std.get("positions") or len(notes)) // len(notes)) if notes else 1


def text(std: dict, voice: str) -> str:
    """The cell on the mapping card: where this voice lands, said the way the device says it."""
    at = place(std, voice)
    if at is None:
        return ""
    kind = std.get("kind")
    if kind == "rows":
        return f"row {at + 1}"
    if kind == "notes" and std.get("track_notes"):
        return f"track {at + 1} · note {at} ({note_name(at)})"
    if kind == "notes" and std.get("subtracks"):
        track, sound, note = sends(std, at)
        return f"track {track + 1} sound {sound} · note {note}"
    if kind == "notes":
        return f"note {at}"
    if kind == "pads":
        return f"pad {at}"
    return str(at)


def row_names(std: dict) -> list:
    """For a Deluge kit standard, the names its own files use, bottom row first. These are what a .pmpat
    holds, and they are not always the vocabulary's name for the voice: DRUMS-1 writes "tom" and "fx1".

    1.58: a NOTES standard with a `base` is a Deluge kit too (`row_for`), so it has rows: DRUMS-3's are its
    notes less 36, kick to Perc/FX 4 and then the rumble on row 16. That is what lets the library be written
    in it while the kits read the very same table as MIDI notes."""
    if std.get("row_names"):
        return list(std["row_names"])
    places = std.get("places") or {}
    best: dict = {}
    for v in VOICE_ORDER:                      # VOICE_ORDER decides which voice names a shared row
        at = places.get(v) if std.get("kind") == "rows" else row_for(std, v)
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
    distance from the standard's bottom note. A pads standard is not a Deluge kit at all."""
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
    import re
    nums = [int(x) for x in re.findall(r"\d+", said or "")]
    if not nums:
        return None
    kind = std.get("kind")
    if kind == "notes" and std.get("track_notes"):
        # 1.64: the cell says "track 9 · note 8 (G#-2)", so the first number is the TRACK, and a note name
        # carries a digit of its own. "note 8" wins, then "track 9" (note 8), then a bare number is a note.
        hit = re.search(r"note\s*(\d+)", said, re.I)
        if hit:
            return int(hit.group(1))
        hit = re.search(r"track\s*(\d+)", said, re.I)
        if hit:
            return max(0, int(hit.group(1)) - 1)
        return nums[0]
    if kind == "notes" and std.get("subtracks"):
        # 1.74: "track 2 sound 3 · note 64". A note alone names two sounds, so it is read only with its track; a
        # bare number is the sound counted over both tracks, 1-16. Anything else has no place, never a guess.
        per = std["subtracks"]
        got = {w: re.search(w + r"\s*(\d+)", said, re.I) for w in ("track", "sound", "note")}
        n = {w: int(h.group(1)) for w, h in got.items() if h}
        if "sound" in n and "track" in n:
            at = (n["track"] - 1) * len(per) + n["sound"] - 1 if 1 <= n["sound"] <= len(per) else -1
        elif "note" in n and "track" in n:
            at = (n["track"] - 1) * len(per) + per.index(n["note"]) if n["note"] in per else -1
        else:
            at = n.get("sound", -1 if n else nums[0]) - 1
        return at if 0 <= at < len(per) * tracks(std) else None
    if kind == "rows":
        return max(0, nums[0] - 1)                      # the card counts rows from 1, as the Deluge does
    if kind == "notes":
        return nums[0]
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
