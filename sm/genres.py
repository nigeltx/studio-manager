"""Genres, sub-genres and their codes, the Syntakt genre kits, and the instruments (spec 3.2, 3.6).

1.12 (Nigel, 1 Dec 2026: "The genres need to be split into genre and sub-genre... Psychill with PC becomes Psy
with P, and Chill with C"). A code is still two capital letters and every ID is unchanged in shape — what
changed is what the letters mean: the first is the genre, the second is the sub-genre within it. A sub-genre's
letter only has to be unique inside its own genre, which is why Techno can have both Melodic (M) and Minimal (N)
without either being a fudge.

Eighteen of the twenty codes already worked this way and kept their letters exactly. Two did not and neither was
in use, so 1.12 renames them; and plain Trance, which could not be split at all (T is Techno), folds into Psy ›
Trance, which is where it was going to end up anyway.
"""
from __future__ import annotations

import json
import os
import re

# genre letter -> genre name. A genre is one capital letter; its sub-genres are the second letter of a code.
DEFAULT_FAMILIES = {"P": "Psy", "T": "Techno", "I": "IDM", "E": "Electro"}
FAMILIES = dict(DEFAULT_FAMILIES)

# code -> sub-genre name, in the order they are shown. The genre's name comes from FAMILIES[code[0]].
DEFAULT_SUBS = {"PD": "Dub", "PA": "Ambient", "PC": "Chill", "PP": "Prog", "PG": "Goa", "PT": "Trance",
                "TD": "Detroit", "TN": "Minimal", "TB": "Dub", "TC": "Acid", "TR": "Hard", "TM": "Melodic",
                "TH": "Hypnotic", "TA": "Ambient",
                "IB": "Braindance", "IG": "Glitch", "IA": "Ambient", "IF": "Folktronica", "IM": "Melodic",
                "ED": "Dutch"}
SUBS = dict(DEFAULT_SUBS)

# 1.12's renames, applied once to a list written before the split. Neither code was in use.
RENAMED = {"PB": "PA",          # Psybient — the sub-genre is Ambient, and Ambient is A in every genre
           "TK": "TR"}          # Hard Techno — K is in no part of the name; R is, and TR fell free
FOLDED = {"TR_OLD": "PT"}       # plain Trance could not be split (T is Techno); it is Psy › Trance

# 1.3 (Nigel, 30 Nov 2026): the name a genre's kit pattern has on the Syntakt (PSYCHILL), 15 characters at most.
DEFAULT_SHORTS = {"PD": "PSYDUB", "PA": "PSYAMB", "PC": "PSYCHILL", "PP": "PSYPROG", "PG": "PSYGOA",
                  "PT": "PSYTRANCE", "TD": "TECDET", "TN": "TECMIN", "TB": "TECDUB", "TC": "TECACID",
                  "TR": "TECHARD", "TM": "TECMEL", "TH": "TECHYP", "TA": "TECAMB", "IB": "IDMBRAIN",
                  "IG": "IDMGLITCH", "IA": "IDMAMB", "IF": "IDMFOLK", "IM": "IDMMEL", "ED": "ELEDUTCH"}

# What the whole-genre names meant before the split, so older pattern and song files still resolve.
OLD_GENRE_NAMES = {"psydub": "PD", "psybient": "PA", "psychill": "PC", "psyprog": "PP", "psygoa": "PG",
                   "psytrance": "PT", "trance": "PT", "detroit techno": "TD", "minimal techno": "TN",
                   "dub techno": "TB", "acid techno": "TC", "hard techno": "TR", "melodic techno": "TM",
                   "hypnotic techno": "TH", "ambient techno": "TA", "idm braindance": "IB", "idm glitch": "IG",
                   "idm ambient": "IA", "idm folktronica": "IF", "idm melodic": "IM", "dutch electro": "ED",
                   "progressive psy": "PP", "goa trance": "PG", "goa": "PG", "full-on psytrance": "PT",
                   "full-on": "PT"}


def name_of(code: str) -> str:
    """'PC' -> 'Psy Chill': the whole genre in one line, which is what every list shows."""
    fam, sub = FAMILIES.get((code or "")[:1], ""), SUBS.get(code, "")
    return f"{fam} {sub}".strip() if (fam or sub) else ""


def label(code: str) -> str:
    """'PC' -> 'Psy › Chill', for a heading where the two parts should read apart."""
    fam, sub = FAMILIES.get((code or "")[:1], ""), SUBS.get(code, "")
    return f"{fam} \u203a {sub}" if fam and sub else name_of(code)


def family_of(code: str) -> str:
    return FAMILIES.get((code or "")[:1], "")


def sub_of(code: str) -> str:
    return SUBS.get(code, "")


def folder_parts(code: str) -> tuple:
    """Where a genre's patterns live: ('Psy', 'Chill'). Empty when the code isn't one."""
    fam, sub = family_of(code), sub_of(code)
    return (fam, sub) if fam and sub else ()


def codes_in(letter: str) -> list:
    """Every code of one genre, in the list's order."""
    return [c for c in SUBS if c[:1] == (letter or "").upper()]


def families_in_use() -> list:
    """[(letter, name)] for the genres that have a sub-genre, in the list's order."""
    seen = []
    for c in SUBS:
        if c[:1] not in seen:
            seen.append(c[:1])
    return [(x, FAMILIES.get(x, x)) for x in seen]


def split_old(code: str, name: str) -> tuple:
    """A pre-1.12 entry — ('PC', 'Psychill') — as (genre name, sub-genre name).

    The whole name nearly always starts or ends with the genre's own name, which is how the split was found
    for a list the app had never seen: 'Psychill' and 'Psytrance' begin with Psy, 'Melodic Techno' ends with
    Techno, 'IDM Ambient' begins with IDM. Anything else keeps its whole name as the sub-genre."""
    fam = DEFAULT_FAMILIES.get((code or "")[:1], "")
    text = (name or "").strip()
    if not fam:
        return "", text
    low, f = text.lower(), fam.lower()
    if low.startswith(f):
        rest = text[len(fam):].strip(" -")
    elif low.endswith(f):
        rest = text[:-len(fam)].strip(" -")
    else:
        rest = text
    return fam, (rest[:1].upper() + rest[1:]) if rest else text


SHORTS = dict(DEFAULT_SHORTS)          # code -> the name its kit pattern has on the Syntakt
SHORT_RX = re.compile(r"^[A-Z0-9][A-Z0-9 \-]{0,14}$")      # what a Syntakt pattern name can hold, 15 characters
# The list in use: code -> the whole name, "Psy Chill". Kept for everything that only wants a name; the split
# itself lives in FAMILIES and SUBS, and apply() keeps all three in step.
GENRES = {c: f"{DEFAULT_FAMILIES[c[0]]} {n}" for c, n in DEFAULT_SUBS.items()}
DEFAULT_GENRES = dict(GENRES)
FILE = "genres.json"
CODE_RX = re.compile(r"^[A-Z]{2}$")
LETTER_RX = re.compile(r"^[A-Z]$")
LISTENERS = []                         # functions called after apply(), to refresh tables made from GENRES
# older series that keep their IDs (spec 3.2): PS01 Fractal Dawn was written before the codes
EXTRA_SERIES = {"PS": "Psy Trance"}
# The Syntakt's kit patterns, all in the project "Kits": bank A psy, B IDM, C techno (Nigel, 30 Nov 2026). 1.3: these
# two tables are only the start — set_kits() replaces them with the kits found in Studio\Patches\Syntakt\Kits.
SYNTAKT_KITS = {"A01": "Psy Dub", "A02": "Psy Ambient", "A03": "Psy Chill", "A04": "Psy Prog", "A05": "Psy Goa",
                "A06": "Psy Trance", "B01": "IDM Ambient"}
GENRE_KIT = {"psy dub": "A01", "psy ambient": "A02", "psy chill": "A03", "psy prog": "A04", "psy goa": "A05",
             "psy trance": "A06", "idm ambient": "B01"}
MOVED_KITS = {"A09": "B01"}            # 1.2.1 had IDM Ambient in A09; a card that still says A09 means B01


def set_kits(names: dict, by_genre: dict):
    """Use the kits found in the library: {slot: name} and {genre: slot}. The older genre names keep working."""
    if not names:
        return
    SYNTAKT_KITS.clear()
    SYNTAKT_KITS.update(dict(sorted(names.items())))
    GENRE_KIT.clear()
    GENRE_KIT.update(by_genre)
    for old, new in OLD_GENRE_NAMES.items():
        if new in by_genre:
            GENRE_KIT.setdefault(old, by_genre[new])
    for fn in LISTENERS:
        fn()


def read(path: str):
    """genres.json -> {code: (genre name, sub-genre name)} in its order, or None when there is no usable file.

    A file written before 1.12 is a flat list of whole genres; it is split here rather than on disk, so the
    file is only rewritten when something is actually saved."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, AttributeError, TypeError):
        return None
    fams = {}
    for fam in data.get("families") or []:
        letter, name = str(fam.get("letter", "")).strip().upper(), str(fam.get("name", "")).strip()
        if LETTER_RX.match(letter) and name:
            fams[letter] = name
    out = {}
    for g in data.get("genres") or []:
        code = str(g.get("code", "")).strip().upper()
        if not CODE_RX.match(code) or code in out:
            continue
        sub = str(g.get("sub") or "").strip()
        if sub:                                            # 1.12 and later: already split
            out[code] = (fams.get(code[0]) or DEFAULT_FAMILIES.get(code[0], code[0]), sub)
            continue
        name = str(g.get("name", "")).strip()              # before 1.12: one whole name
        if not name:
            continue
        code, fam, sub = migrate_code(code, name)
        if code and code not in out:
            out[code] = (fam, sub)
    return out or None


def migrate_code(code: str, name: str) -> tuple:
    """A pre-1.12 entry as (code, genre, sub-genre), with 1.12's two renames and Trance folded in.

    Neither renamed code was in use anywhere, and plain Trance could not be split at all, so nothing that
    exists on Drive or on the Deluge has to change."""
    low = (name or "").strip().lower()
    code = code.upper()
    if low == "trance" and code == "TR":                   # T is Techno; Trance is Psy > Trance
        return "PT", DEFAULT_FAMILIES["P"], "Trance"
    code = RENAMED.get(code, code)
    fam, sub = split_old(code, name)
    if code == "PA" and sub.lower() in ("bient", "psybient", ""):
        sub = "Ambient"                                    # Psybient's sub-genre is Ambient, as in IA and TA
    if code == "TR" and sub.lower() in ("", "techno", "hard techno"):
        sub = "Hard"
    return code, fam, sub


def read_shorts(path: str) -> dict:
    """The short names in genres.json -> {code: short}, under the code the genre has now."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        out = {}
        for g in data.get("genres") or []:
            code = str(g.get("code", "")).strip().upper()
            short = str(g.get("short") or "").strip().upper()
            if not short:
                continue
            if not g.get("sub"):                           # before 1.12: the code may have changed
                now = migrate_code(code, str(g.get("name", "")))[0]
                if now != code:
                    continue                               # renamed or folded: the new code keeps its own name,
                code = now                                 # so Psy › Trance stays PSYTRANCE, not TRANCE
            out.setdefault(code, short)                    # first wins, for the same reason
        return out
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        return {}


def default_short(code: str, name: str) -> str:
    """A short name for a genre that has none: the built-in one, else its name in capitals without spaces."""
    return DEFAULT_SHORTS.get(code) or re.sub(r"[^A-Z0-9]", "", (name or "").upper())[:15] or code


def save(path: str, table: dict, shorts: dict | None = None):
    """Write the list to genres.json: the genres, then every sub-genre with its code (temp file, then rename)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sh = SHORTS if shorts is None else shorts
    fams, order = {}, []
    for code, pair in table.items():
        fam = pair[0] if isinstance(pair, (tuple, list)) else family_of(code)
        if code[:1] not in fams:
            order.append(code[:1])
        fams[code[:1]] = fam
    data = {"version": 2,
            "families": [{"letter": x, "name": fams[x]} for x in order],
            "genres": [{"code": c, "family": c[:1],
                        "sub": (p[1] if isinstance(p, (tuple, list)) else sub_of(c)),
                        "name": whole(c, p), "short": sh.get(c) or default_short(c, whole(c, p))}
                       for c, p in table.items()]}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def whole(code: str, pair) -> str:
    """('Psy', 'Chill') -> 'Psy Chill'. The name is written out as well as the two parts, so a file from 1.12
    still says something to an older copy of the app, and to a person reading it."""
    if isinstance(pair, (tuple, list)):
        return " ".join(x for x in pair if x).strip()
    return str(pair or name_of(code))


def apply(table: dict, shorts: dict | None = None):
    """Make this the list in use, everywhere in the app.

    table: {code: (genre, sub-genre)} — a plain {code: name} from before 1.12 is split on the way in."""
    given = dict(SHORTS if shorts is None else shorts)
    pairs = {}
    for code, p in table.items():
        pairs[code] = tuple(p) if isinstance(p, (tuple, list)) else split_old(code, p)
    FAMILIES.clear()
    FAMILIES.update({c[:1]: fam for c, (fam, _sub) in pairs.items() if fam})
    SUBS.clear()
    SUBS.update({c: sub for c, (_fam, sub) in pairs.items()})
    GENRES.clear()
    GENRES.update({c: name_of(c) for c in pairs})
    SHORTS.clear()
    SHORTS.update({c: given.get(c) or default_short(c, GENRES[c]) for c in pairs})
    for fn in LISTENERS:
        fn()


def short_for(genre: str) -> str:
    """'psy chill' -> 'PSYCHILL': the genre's short name, or '' when it isn't one in the list."""
    c = code_for(genre)
    return SHORTS.get(c, "") if c else ""


def check_shorts(table: dict, shorts: dict) -> list:
    out, seen = [], {}
    for code in table:
        s = (shorts.get(code) or "").strip()
        if not s:
            continue
        if not SHORT_RX.match(s):
            out.append(f"{code}: the short name '{s}' must be capitals, digits, spaces or hyphens, 15 at most.")
        elif s in seen:
            out.append(f"{seen[s]} and {code} have the same short name, {s}.")
        seen.setdefault(s, code)
    return out


def check(table: dict, in_use: dict, old: dict) -> list:
    """What is wrong with an edited list (empty = fine). table: {code: (genre, sub-genre)}.
    in_use: {code: what uses it}; old: the list before the edit. A genre a song or pattern ID uses keeps its
    code and its names, and can't be removed."""
    out, fams, seen = [], {}, {}
    for code, pair in table.items():
        fam, sub = (pair if isinstance(pair, (tuple, list)) else split_old(code, pair))
        if not CODE_RX.match(code):
            out.append(f"'{code}' isn't an abbreviation: two capital letters, like TM.")
            continue
        if code in EXTRA_SERIES:
            out.append(f"{code} is kept for older songs ({EXTRA_SERIES[code]}); pick another abbreviation.")
        if not (fam or "").strip():
            out.append(f"{code} has no genre.")
        if not (sub or "").strip():
            out.append(f"{code} has no sub-genre.")
        here = fams.setdefault(code[:1], (fam or "").strip())
        if here and (fam or "").strip() and here.lower() != fam.strip().lower():
            out.append(f"{code[:1]} is {here} and {fam.strip()} at once: one letter is one genre.")
        key = (code[:1], (sub or "").strip().lower())
        if key in seen:
            out.append(f"{seen[key]} and {code} are both {fam} › {sub}.")
        seen.setdefault(key, code)
    whole_names = {}
    for code in table:
        n = whole(code, table[code]).lower()
        if n and n in whole_names:
            out.append(f"{whole_names[n]} and {code} have the same name.")
        whole_names.setdefault(n, code)
    for code, what in in_use.items():
        if code not in old:
            continue
        if code not in table:
            out.append(f"{whole(code, old[code])} ({code}) can't be removed: {what} use it.")
        elif whole(code, table[code]).lower() != whole(code, old[code]).lower():
            out.append(f"{whole(code, old[code])} ({code}) can't be renamed: {what} use it.")
    return out


def code_for(genre: str) -> str:
    """'Psy Chill', 'psy chill', 'Psy › Chill' or an older whole name like 'psychill' -> 'PC'."""
    g = (genre or "").strip().lower().replace("\u203a", " ")
    g = " ".join(g.split())
    if not g:
        return ""
    for c in SUBS:
        if GENRES.get(c, "").lower() == g:
            return c
    return OLD_GENRE_NAMES.get(g, "")


def genre_for(code: str) -> str:
    return GENRES.get(code) or EXTRA_SERIES.get(code, "")


def kit_for(genre: str) -> str:
    """The genre's Syntakt kit. An older whole name ('psychill') finds it through its code, so a song card or
    a pattern written before 1.12 still names the right kit."""
    g = (genre or "").strip().lower()
    if g in GENRE_KIT:
        return GENRE_KIT[g]
    code = code_for(genre)
    return GENRE_KIT.get(GENRES.get(code, "").lower(), "") if code else ""


def kit_label(kit: str) -> str:
    return f"{kit} {SYNTAKT_KITS[kit]}" if kit in SYNTAKT_KITS else (kit or "")


# The instruments a sound line can be on (spec Table 3.4). Channel = the MIDI channel the Deluge plays it on.
SYNTHS = {"sub37": {"label": "Sub 37", "channel": 15, "clip": "SUB 37", "copies": True},
          "take5": {"label": "Take 5", "channel": 16, "clip": "TAKE 5", "copies": True},
          "deluge": {"label": "Deluge", "channel": None, "clip": "", "copies": False},
          "syntakt": {"label": "Syntakt", "channel": None, "clip": "", "copies": False}}


def synth_label(key: str) -> str:
    return SYNTHS.get(key, {}).get("label", key)
