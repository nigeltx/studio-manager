"""The list of sample types: the built-in list, and your own in Samples\\_Studio Manager\\sample-types.json.

1.28 (Nigel, 4 Dec 2026: *It would be ideal if I could manage this list instead of constantly changing the
app*). The arrangement is the one genres.json and standards.json already use: DEFAULT_TYPES is only the
START, not the list. The first time the app reads a library it writes the built-in list to the file; from
then on **the file is the truth**, and Settings › Sample types… is what edits it. A built-in type added by a
later release is appended at its own place in the list, but nothing you have edited is ever written over.

A type is six things:

  name    what it is called, everywhere — the left pane, Set type…, the card folder, the database
  code    two capitals for its sample IDs (Kick → KK0046). Locked once an ID has used it: numbers are
          never reused, so a code that has been handed out cannot change hands.
  group   "Drums" or "Sounds" — which half of the left pane and of Set type… it sits in
  words   plain words and phrases that name it. No regular expressions: "sub kick" matches subkick,
          sub kick, Sub_Kick and sub-kicks. A trailing s is always allowed.
  short   short forms — bd, chh, sn. They work like words with one difference: **a spelled-out word beats a
          short form in the same file name.** That is what fixes the 310 samples in Nigel's library called
          HHC_Synth_Stab_Oneshot_012_D.wav, which were filed as closed hats because HHC is the pack's own
          prefix while the name says "Synth Stab" in plain words right beside it. CHH_01.wav is still a
          closed hat, because nothing else in that name is spelled out.
  no      words that mean it ISN'T one. "bass drum" is in Bass's `no` list, which is why a bass drum is a
          kick and not a bass.
  voice   the DRUMS-3 voice it fills, when it fills one (see sm/patterns/standards.py). A type tied to a
          voice can't be deleted — the standard would have a drum the library can't name.

**Order is everything.** The list is checked from the top and the first type whose words match wins, so a
narrow type has to sit above the broad one it was taken out of: Rumble above Kick, because every sub kick is
also a kick. The dialog says so, lets you move a type up and down, and warns when a type can never match
because something above it already claims all of its words.

Why a plain word list and not the regular expressions this file used to hold: the rules it replaces had
comments like "a BARE rumble is not claimed, because it is a texture word that turns up on claps and
drones". That rule is now visible — "rumble" is simply not in Rumble's words — instead of being a remark
inside a pattern only Claude could read.
"""
from __future__ import annotations

import hashlib
import json
import os
import re

FILE = "sample-types.json"
FORMAT = "studio-manager-sample-types"
SCHEMA = 1

RULES_VERSION = 5                # the built-in list's own version; 5: the list moved into a file (1.28)

UNKNOWN = "Unknown"
UNKNOWN_CODE = "UN"
DRUMS_GROUP = "Drums"
SOUNDS_GROUP = "Sounds"
GROUPS = [DRUMS_GROUP, SOUNDS_GROUP]

CODE_RX = re.compile(r"^[A-Z]{2}$")
NAME_RX = re.compile(r"^[A-Za-z][A-Za-z0-9 '\-]{0,23}$")

# Codes that are kept back and can never be given to a type: UN is Unknown's own, and the two-letter codes
# the Patches library hands out to patches are left alone so a code means one thing across the app.
RESERVED_CODES = {UNKNOWN_CODE}


FIELDS = ("name", "code", "group", "words", "short", "no", "label", "voice", "folder")
LISTS = ("words", "short", "no")


def _t(name, code, group, words, short=(), no=(), label="", voice="", folder=""):
    return {"name": name, "code": code, "group": group, "words": list(words), "short": list(short),
            "no": list(no), "label": label, "voice": voice, "folder": folder}


def copy_of(t: dict) -> dict:
    return dict(t, **{k: list(t.get(k) or []) for k in LISTS})


# ---------------------------------------------------------------------------------------------------------
# The built-in list. **Its order is the matching order** — checked from the top, first match wins — and the
# left pane and Set type… show it in the same order, so there is one list to think about and not two. That
# is why it isn't quite kit order: Rumble sits above Kick because every sub kick is also a kick, and Double
# bass above Bass for the same reason. The dialog's warning catches an inversion; it caught this one.
# 1.27 gave a type to every DRUMS-2 voice; 1.28 adds Stab, Pluck and Chord, and splits the old one Instrument
# bucket into the instruments that actually fill a shelf in the library — Instrument stays as the catch-all
# for the long tail (bells, gongs, a lone ocarina), exactly as Hat, Cymbal and Tom are the catch-alls for a
# name that doesn't say which.
DEFAULT_TYPES = [
    # ---- drums (in DRUMS-2's row order, which is how 1.27 laid them out; the order is the matching order)
    _t("Rumble", "RU", DRUMS_GROUP,
       ["sub kick", "kick sub", "kick rumble", "rumble kick", "kick 2"], voice="kick2"),
    _t("Kick", "KK", DRUMS_GROUP, ["kick", "bass drum", "kickdrum"], short=["bd", "kik", "kck"],
       voice="kick"),
    _t("Rim", "RM", DRUMS_GROUP, ["rim", "rimshot", "side stick", "cross stick"], voice="rim"),
    _t("Snare", "SN", DRUMS_GROUP, ["snare"], short=["snr", "sd", "sn"], voice="snare"),
    _t("Clap", "CP", DRUMS_GROUP, ["clap", "snap", "finger snap"], short=["cp"], voice="clap"),
    _t("Closed hat", "HC", DRUMS_GROUP,
       ["closed hat", "closed hihat", "closed hi hat", "c hat", "hat c", "hat closed", "hihat closed",
        "hi hat closed", "cl hat", "closed hh", "hh closed"],
       short=["chh", "ch", "hhc", "hhcl"], voice="chat"),
    _t("Open hat", "HO", DRUMS_GROUP,
       ["open hat", "open hihat", "open hi hat", "o hat", "hat o", "hat open", "hihat open",
        "hi hat open", "op hat", "open hh", "hh open"],
       short=["ohh", "oh", "hho", "hhop"], voice="ohat"),
    _t("Hat", "HH", DRUMS_GROUP, ["hat", "hihat", "hi hat"], short=["hh"],
       label="Hats, open or closed?"),
    _t("Crash", "CR", DRUMS_GROUP, ["crash"], voice="crash"),
    _t("Ride", "RD", DRUMS_GROUP, ["ride", "ride cymbal"], voice="ride"),
    _t("Cymbal", "CY", DRUMS_GROUP, ["cymbal", "splash", "china"], short=["cym"],
       label="Cymbals, crash or ride?"),
    _t("Tom", "TM", DRUMS_GROUP, ["tom", "floor tom", "hi tom", "lo tom"], label="Toms, any pitch",
       voice="tomm"),
    _t("Shaker", "SH", DRUMS_GROUP, ["shaker", "maraca", "cabasa"], voice="shaker"),
    _t("Percussion", "PC", DRUMS_GROUP,
       ["perc", "percussion", "conga", "bongo", "tamb", "tambourine", "cowbell", "clave", "wood block",
        "block", "triangle", "guiro", "timbale", "djembe", "tabla", "cajon", "gong", "synare"],
       voice="perc"),
    _t("Other drums", "DR", DRUMS_GROUP,
       ["drum", "drumkit", "kit", "top", "break", "breakbeat", "groove", "beat"]),
    # ---- sounds
    # Double bass above Bass: it is a bass, so Bass would take every one of them otherwise.
    _t("Double bass", "DB", SOUNDS_GROUP, ["double bass", "contrabass", "upright bass"]),
    _t("Bass", "BS", SOUNDS_GROUP, ["bass", "bassline", "sub bass", "sub", "reese"], short=["808"],
       no=["bass drum", "bassdrum"]),
    # Stab above Chord above Pluck above Synth: all four were one Synth bucket before 1.28, and each is
    # narrower than the one below it. A stab is usually a chord, so Stab is asked first.
    _t("Stab", "ST", SOUNDS_GROUP, ["stab", "chord stab", "orch hit", "orchestral hit"]),
    _t("Chord", "CH", SOUNDS_GROUP, ["chord"]),
    _t("Pluck", "PL", SOUNDS_GROUP, ["pluck", "plucked", "plucky", "pizz", "pizzicato"]),
    _t("Synth", "SY", SOUNDS_GROUP,
       ["synth", "lead", "arp", "arpeggio", "seq", "sequence", "saw", "hoover"]),
    _t("Keys", "KY", SOUNDS_GROUP,
       ["piano", "keys", "rhodes", "organ", "e piano", "wurli", "wurlitzer", "clav"]),
    _t("Drone", "DN", SOUNDS_GROUP, ["drone", "droning", "drone pad"]),
    _t("Pad", "PD", SOUNDS_GROUP,
       ["pad", "atmo", "atmos", "atmosphere", "atmospheric", "ambience", "ambient", "ambiance", "texture",
        "soundscape", "grain", "granular", "granulation"]),
    _t("Vocal", "VX", SOUNDS_GROUP, ["vocal", "vox", "voice", "chant", "choir", "acapella", "vocal chop"]),
    _t("FX", "FX", SOUNDS_GROUP,
       ["fx", "sfx", "riser", "impact", "sweep", "whoosh", "noise", "uplifter", "downlifter", "reverse",
        "glitch", "foley", "transition"]),
    # ---- instruments, each its own type from 1.28; the counts are from Nigel's own library
    _t("Guitar", "GT", SOUNDS_GROUP, ["guitar", "gtr", "acoustic guitar", "electric guitar", "nylon"]),
    _t("Flute", "FL", SOUNDS_GROUP, ["flute", "pan flute", "pan pipe", "piccolo"]),
    _t("Sax", "SX", SOUNDS_GROUP, ["sax", "saxes", "saxophone"]),
    _t("Trumpet", "TP", SOUNDS_GROUP, ["trumpet", "cornet", "flugelhorn"]),
    _t("Trombone", "TB", SOUNDS_GROUP, ["trombone"]),
    _t("Tuba", "TU", SOUNDS_GROUP, ["tuba", "sousaphone"]),
    _t("Brass", "BR", SOUNDS_GROUP, ["brass", "brass section", "horn", "french horn", "horn section", "bugle"]),
    _t("Clarinet", "CL", SOUNDS_GROUP, ["clarinet"]),
    _t("Violin", "VN", SOUNDS_GROUP, ["violin", "fiddle"]),
    _t("Cello", "CO", SOUNDS_GROUP, ["cello", "viola"]),
    _t("Strings", "SR", SOUNDS_GROUP, ["strings", "string section", "orchestral strings"]),
    _t("Accordion", "AC", SOUNDS_GROUP, ["accordion", "melodeon", "concertina"]),
    _t("Sitar", "SI", SOUNDS_GROUP, ["sitar", "koto", "erhu", "oud"]),
    _t("Instrument", "IN", SOUNDS_GROUP,
       ["marimba", "kalimba", "harp", "bell", "mallet", "xylophone", "glockenspiel", "vibes", "vibraphone",
        "banjo", "ukulele", "uke", "mandolin", "dulcimer", "celesta", "harmonica", "whistle", "ocarina",
        "duduk", "shakuhachi", "bansuri", "ney", "recorder", "bassoon", "oboe", "hang drum", "steel drum",
        "handpan"],
       label="Instruments, the rest"),
]

# The list in use. apply() replaces it; everything else in the app reads it through the helpers below.
TYPES: list[dict] = [copy_of(t) for t in DEFAULT_TYPES]
LISTENERS = []                   # functions called after apply(), to refresh tables built from TYPES
_COMPILED: list[tuple] = []      # [(name, words rx, short rx, veto rx)] in list order, any rx may be None


# --------------------------------------------------------------------------------------------- words → match
PLURAL = "(?:e?s)?"              # kick→kicks, bass→basses, sax→saxes; a stray "kickes" matches nothing real


def phrase_rx(word: str) -> str:
    """'sub kick' → 'sub ?kick(?:e?s)?'. Spaces become an optional space, and a plural is always allowed.

    The plural has to cover -es as well as -s, or "bass" misses a folder called Basses — which is exactly
    what it did, and tests/samples/test_import.py caught it. A word is matched whole: 'ch' never matches
    inside 'chord', because the caller anchors it. Anything that isn't a letter or a digit is a space, so
    sub-kick, sub_kick and Sub Kick are one word to this."""
    parts = [p for p in re.split(r"[^a-z0-9#]+", (word or "").lower()) if p]
    if not parts:
        return ""
    return " ?".join(re.escape(p) for p in parts) + PLURAL


def _group_rx(words) -> re.Pattern | None:
    pats = [p for p in (phrase_rx(w) for w in words or []) if p]
    if not pats:
        return None
    # longest first, so 'sub kick' is tried before 'sub' when both are in one list
    pats.sort(key=len, reverse=True)
    return re.compile(rf"(?<![a-z0-9])(?:{'|'.join(pats)})(?![a-z])")


def compile_all():
    """Rebuild the match patterns from TYPES. Called by apply(); order is kept exactly."""
    _COMPILED.clear()
    for t in TYPES:
        words, short = _group_rx(t.get("words")), _group_rx(t.get("short"))
        if words is None and short is None:
            continue
        _COMPILED.append((t["name"], words, short, _group_rx(t.get("no"))))


def matches_in(text: str) -> list[str]:
    """Every type named in this text, in the list's order, so the first one is the winner.

    A spelled-out word beats a short form: when any type is named in full, the types that only matched a
    short form are dropped. HHC_Synth_Stab is a stab, not a closed hat; CHH_01 is still a closed hat."""
    full, abbrev = [], []
    for name, words, short, veto in _COMPILED:
        if veto is not None and veto.search(text):
            continue
        if words is not None and words.search(text):
            full.append(name)
        elif short is not None and short.search(text):
            abbrev.append(name)
    if full:
        return [n for n, *_ in _COMPILED if n in full]
    return [n for n, *_ in _COMPILED if n in abbrev]


# ------------------------------------------------------------------------------------------------- the list
def names() -> list[str]:
    return [t["name"] for t in TYPES]


def drums() -> list[str]:
    return [t["name"] for t in TYPES if t["group"] == DRUMS_GROUP]


def sounds() -> list[str]:
    return [t["name"] for t in TYPES if t["group"] != DRUMS_GROUP]


def by_name(name: str) -> dict | None:
    for t in TYPES:
        if t["name"] == name:
            return t
    return None


def label(name: str) -> str:
    t = by_name(name)
    return (t or {}).get("label") or name


def codes() -> dict:
    """{type name: two-letter code}, with Unknown's own."""
    out = {t["name"]: t["code"] for t in TYPES}
    out[UNKNOWN] = UNKNOWN_CODE
    return out


def voices() -> dict:
    """{DRUMS-3 voice: type name} for the types tied to a voice."""
    return {t["voice"]: t["name"] for t in TYPES if t.get("voice")}


def folder_of(name: str) -> str:
    """The card folder under SAMPLES: 'DRUMS/KICK', 'SYNTH', 'DOUBLE BASS'. Set per type, else made up
    from the name so a type added in the dialog needs no thought about where its files go."""
    if name == UNKNOWN:
        return "UNKNOWN"
    t = by_name(name)
    if not t:
        return "UNKNOWN"
    if t.get("folder"):
        return t["folder"]
    bare = re.sub(r"[^A-Z0-9 ]", "", name.upper()).strip() or "OTHER"
    return f"DRUMS/{bare}" if t["group"] == DRUMS_GROUP else bare


def folders() -> dict:
    out = {t["name"]: folder_of(t["name"]) for t in TYPES}
    out[UNKNOWN] = "UNKNOWN"
    return out


def version() -> str:
    """What refresh_types compares against: the built-in version plus a fingerprint of the list in use.

    Edit the list and this changes, so every sample's type is worked out again at the next scan — the same
    thing bumping RULES_VERSION used to do by hand, now that the list is yours to change."""
    blob = json.dumps([[t["name"], t["code"], t["group"], t["words"], t["short"], t["no"]] for t in TYPES],
                      sort_keys=False, ensure_ascii=False)
    return f"{RULES_VERSION}:{hashlib.sha1(blob.encode('utf-8')).hexdigest()[:12]}"


# ------------------------------------------------------------------------------------------- file and apply
def path_in(library_root: str) -> str:
    from sm import marker
    return os.path.join(library_root, marker.NAME, FILE)


def clean(t: dict) -> dict | None:
    """One entry from the file, tidied, or None when it isn't usable."""
    name = str(t.get("name") or "").strip()
    code = str(t.get("code") or "").strip().upper()
    if not NAME_RX.match(name) or not CODE_RX.match(code):
        return None
    group = DRUMS_GROUP if str(t.get("group") or "").strip().lower().startswith("drum") else SOUNDS_GROUP
    lists = {k: [str(w).strip() for w in (t.get(k) or []) if str(w).strip()] for k in LISTS}
    return _t(name, code, group, lists["words"], lists["short"], lists["no"],
              str(t.get("label") or "").strip(), str(t.get("voice") or "").strip(),
              str(t.get("folder") or "").strip())


def read(path: str) -> list[dict] | None:
    """sample-types.json → the list in its order, or None when there is no usable file."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, AttributeError, TypeError):
        return None
    if isinstance(data, dict) and data.get("format") not in (None, FORMAT):
        return None
    out, seen = [], set()
    for raw in (data.get("types") if isinstance(data, dict) else data) or []:
        t = clean(raw) if isinstance(raw, dict) else None
        if t and t["name"].lower() not in seen:
            seen.add(t["name"].lower())
            out.append(t)
    return out or None


def add_missing_builtins(table: list[dict]) -> list[dict]:
    """A built-in type a later release adds, dropped into the list at its own place.

    Only a name the list has never heard of is added; a type you have renamed, reworded or deleted stays
    the way you left it. This is how a new release reaches an edited file without writing over the edit."""
    have = {t["name"].lower() for t in table}
    have_codes = {t["code"] for t in table}
    out = list(table)
    for k, d in enumerate(DEFAULT_TYPES):
        if d["name"].lower() in have or d["code"] in have_codes:
            continue
        have.add(d["name"].lower())
        have_codes.add(d["code"])
        # put it after the built-in that comes before it and is still in the list, so order is kept
        at = len(out)
        for earlier in reversed(DEFAULT_TYPES[:k]):
            where = next((i for i, t in enumerate(out) if t["name"].lower() == earlier["name"].lower()), None)
            if where is not None:
                at = where + 1
                break
        out.insert(at, copy_of(d))
    return out


def save(path: str, table: list[dict]):
    """Write the list (temp file, then rename), newest format, one entry a line-group so it reads plainly."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = {"format": FORMAT, "schema": SCHEMA, "builtin": RULES_VERSION,
            "note": "The app's sample types. Order matters: the first type whose words match a sample's "
                    "name wins, so a narrow type must sit above the broad one it came out of. "
                    "Edit this in the app: Settings › Sample types…",
            "types": [{k: t.get(k) if k not in LISTS else list(t.get(k) or []) for k in FIELDS}
                      for t in table]}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def apply(table: list[dict] | None):
    """Make this the list in use, everywhere in the app."""
    rows = [t for t in (clean(x) for x in (table or [])) if t] or [copy_of(t) for t in DEFAULT_TYPES]
    TYPES.clear()
    TYPES.extend(rows)
    compile_all()
    for fn in LISTENERS:
        fn()


def load(library_root: str) -> bool:
    """Read the library's own list, writing the built-in one the first time. True when a file was read.

    Called before anything reads sample types — MainWindow.rescan and the scan both go through it."""
    path = path_in(library_root or "")
    table = read(path)
    if table is None:
        apply(None)
        try:
            save(path, TYPES)
        except OSError:
            pass                       # a read-only or missing library folder is not worth stopping for
        return False
    full = add_missing_builtins(table)
    apply(full)
    if len(full) != len(table):
        try:
            save(path, TYPES)
        except OSError:
            pass
    return True


# ------------------------------------------------------------------------------------------------- checking
def check(table: list[dict], locked_codes: dict | None = None, old: list[dict] | None = None) -> list[str]:
    """What is wrong with an edited list (empty = fine).

    locked_codes: {code: what uses it} — a code sample IDs have handed out. Numbers are never reused, so a
    locked code must stay on the type that has it."""
    out, seen_names, seen_codes = [], {}, {}
    locked = dict(locked_codes or {})
    before = {t["code"]: t["name"] for t in (old or [])}
    for t in table:
        name, code = t.get("name", ""), t.get("code", "")
        if not NAME_RX.match(str(name)):
            out.append(f"“{name}” isn't a name: a letter first, then letters, digits, spaces, - or '.")
            continue
        if not CODE_RX.match(str(code)):
            out.append(f"{name}: “{code}” isn't an abbreviation — two capital letters, like KK.")
        elif code in RESERVED_CODES:
            out.append(f"{name}: {code} is kept for {UNKNOWN}; pick another abbreviation.")
        key = str(name).strip().lower()
        if key in seen_names:
            out.append(f"Two types are called {name}.")
        seen_names.setdefault(key, name)
        if code in seen_codes:
            out.append(f"{seen_codes[code]} and {name} both use {code}; an abbreviation belongs to one type.")
        seen_codes.setdefault(code, name)
    for code, what in locked.items():
        was, now = before.get(code), seen_codes.get(code)
        if was and not now:
            out.append(f"{was} ({code}) can't lose its abbreviation: {what} already use it, and a number "
                       f"is never given out twice.")
        elif was and now and now.strip().lower() != was.strip().lower():
            out.append(f"{code} can't move from {was} to {now}: {what} already use it.")
    tied = {t.get("voice"): t.get("name") for t in table if t.get("voice")}
    for t in (old or []):
        if t.get("voice") and t["voice"] not in tied:
            out.append(f"{t['name']} can't go: it is the {t['voice']} in the DRUMS-3 standard, and a "
                       f"pattern written there would have a drum the library can't name.")
    return out


def shadowed(table: list[dict]) -> list[tuple]:
    """[(name, the type above it that already claims all its words)] — a type that can never match.

    This is the Rumble-above-Kick rule made visible: every sub kick is also a kick, so Rumble under Kick
    would never see one. Advisory, not an error — see warnings()."""
    out = []
    rows = [t for t in (clean(x) for x in table) if t]
    for i, t in enumerate(rows):
        mine = [w for w in list(t.get("words") or []) + list(t.get("short") or []) if phrase_rx(w)]
        if not mine:
            continue
        for earlier in rows[:i]:
            rx = _group_rx(list(earlier.get("words") or []) + list(earlier.get("short") or []))
            veto = _group_rx(earlier.get("no"))
            if rx is None:
                continue
            if all(rx.search(w.lower()) and not (veto is not None and veto.search(w.lower())) for w in mine):
                out.append((t["name"], earlier["name"]))
                break
    return out


def warnings(table: list[dict]) -> list[str]:
    """Things worth saying about an edited list that are not mistakes, so they never block a save."""
    out = []
    for name, over in shadowed(table):
        out.append(f"{name} sits below {over}, which already claims every one of its words, so nothing "
                   f"will ever be filed as {name}. Move it above {over}.")
    for t in table:
        if not (t.get("words") or t.get("short")):
            out.append(f"{t.get('name')} has no words, so nothing lands in it on its own — you would set "
                       f"it by hand with Set type….")
    return out
