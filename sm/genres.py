"""Genre codes, the Syntakt genre kits, and the instruments (spec 3.2, 3.6). The same table as the Pattern Manager's
model.GENRES / SYNTAKT_KITS, so a song and its set always agree."""
from __future__ import annotations

import json
import os
import re

# The genres as shipped. 1.1.3 (Nigel, 29 Nov 2026): the list is kept in Songs\_Studio Manager\genres.json and edited in
# Settings › Genres; this table is only the start when there is no file yet.
DEFAULT_GENRES = {"PD": "Psydub", "PB": "Psybient", "PC": "Psychill", "PP": "Psyprog", "PG": "Psygoa", "PT": "Psytrance",
                  "TR": "Trance",
                  # 1.1.1.3 (Nigel, 29 Nov 2026): the techno genres; plain "Techno" was dropped, TC is Acid Techno
                  "TD": "Detroit Techno", "TN": "Minimal Techno", "TB": "Dub Techno", "TC": "Acid Techno",
                  "TK": "Hard Techno", "TM": "Melodic Techno", "TH": "Hypnotic Techno", "TA": "Ambient Techno",
                  "IA": "IDM Ambient"}         # 1.2.1; 1.3: plays on Syntakt kit B01
# 1.3 (Nigel, 30 Nov 2026): each genre also has a short name, the name its kit pattern has on the Syntakt (PSYBIENT)
DEFAULT_SHORTS = {"PD": "PSYDUB", "PB": "PSYBIENT", "PC": "PSYCHILL", "PP": "PSYPROG", "PG": "PSYGOA",
                  "PT": "PSYTRANCE", "TR": "TRANCE", "TD": "TECDET", "TN": "TECMIN", "TB": "TECDUB", "TC": "TECACID",
                  "TK": "TECHARD", "TM": "TECMEL", "TH": "TECHYP", "TA": "TECAMB", "IA": "IDMAMB"}
SHORTS = dict(DEFAULT_SHORTS)          # code -> short name, for the genres in use
SHORT_RX = re.compile(r"^[A-Z0-9][A-Z0-9 \-]{0,14}$")      # what a Syntakt pattern name can hold, 15 characters
GENRES = dict(DEFAULT_GENRES)          # the list in use: code -> name, in the user's order (changed only by apply())
FILE = "genres.json"
CODE_RX = re.compile(r"^[A-Z]{2}$")
LISTENERS = []                         # functions called after apply(), to refresh tables made from GENRES
# older series that keep their IDs (spec 3.2): PS01 Fractal Dawn was written before the codes
EXTRA_SERIES = {"PS": "Psytrance"}
# The Syntakt's kit patterns, all in the project "Kits": bank A psy, B IDM, C techno (Nigel, 30 Nov 2026). 1.3: these
# two tables are only the start — set_kits() replaces them with the kits found in Studio\Patches\Syntakt\Kits.
SYNTAKT_KITS = {"A01": "Psydub", "A02": "Psybient", "A03": "Psychill", "A04": "Psyprog", "A05": "Psygoa",
                "A06": "Psytrance", "B01": "IDM Ambient"}
OLD_GENRE_NAMES = {"progressive psy": "psyprog", "goa trance": "psygoa", "goa": "psygoa",
                   "full-on psytrance": "psytrance", "full-on": "psytrance"}
GENRE_KIT = {"psydub": "A01", "psybient": "A02", "psychill": "A03", "psyprog": "A04", "psygoa": "A05",
             "psytrance": "A06", "progressive psy": "A04", "goa trance": "A05", "goa": "A05",
             "full-on psytrance": "A06", "full-on": "A06", "idm ambient": "B01"}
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
    """The list in genres.json -> {code: name} in its order, or None when there is no file or it can't be read."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        out = {}
        for g in data.get("genres") or []:
            code, name = str(g.get("code", "")).strip(), str(g.get("name", "")).strip()
            if CODE_RX.match(code) and name and code not in out:
                out[code] = name
        return out or None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def read_shorts(path: str) -> dict:
    """The short names in genres.json -> {code: short} (only those the file gives)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return {str(g.get("code", "")).strip(): str(g["short"]).strip().upper()
                for g in data.get("genres") or [] if str(g.get("short") or "").strip()}
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        return {}


def default_short(code: str, name: str) -> str:
    """A short name for a genre that has none: the built-in one, else the name in capitals without spaces."""
    return DEFAULT_SHORTS.get(code) or re.sub(r"[^A-Z0-9]", "", (name or "").upper())[:15] or code


def save(path: str, table: dict, shorts: dict | None = None):
    """Write the list to genres.json (temp file, then rename)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sh = SHORTS if shorts is None else shorts
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"genres": [{"code": c, "name": n, "short": sh.get(c) or default_short(c, n)}
                              for c, n in table.items()]}, f, indent=1)
    os.replace(tmp, path)


def apply(table: dict, shorts: dict | None = None):
    """Make this the list in use, everywhere in the app. shorts: {code: short}; a genre without one gets a default."""
    given = dict(SHORTS if shorts is None else shorts)
    GENRES.clear()
    GENRES.update(table)
    SHORTS.clear()
    SHORTS.update({c: given.get(c) or default_short(c, n) for c, n in table.items()})
    for fn in LISTENERS:
        fn()


def short_for(genre: str) -> str:
    """'psybient' -> 'PSYBIENT': the genre's short name, or '' when it isn't a genre in the list."""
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
    """What is wrong with an edited list (empty = fine). in_use: {code: what uses it}; old: the list before the edit.
    A genre that a song or pattern ID uses keeps its code and its name, and can't be removed."""
    out, names = [], {}
    for code, name in table.items():
        if not CODE_RX.match(code):
            out.append(f"'{code}' isn't an abbreviation: two capital letters, like TM.")
        elif code in EXTRA_SERIES:
            out.append(f"{code} is kept for older songs ({EXTRA_SERIES[code]}); pick another abbreviation.")
        if not name.strip():
            out.append(f"{code} has no name.")
        elif name.strip().lower() in names:
            out.append(f"{names[name.strip().lower()]} and {code} have the same name, {name}.")
        names.setdefault(name.strip().lower(), code)
    for code, what in in_use.items():
        if code not in old:
            continue
        if code not in table:
            out.append(f"{old[code]} ({code}) can't be removed: {what} use it.")
        elif table[code] != old[code]:
            out.append(f"{old[code]} ({code}) can't be renamed: {what} use it.")
    return out


def code_for(genre: str) -> str:
    g = (genre or "").strip().lower()
    for c, name in GENRES.items():
        if name.lower() == g:
            return c
    return {"progressive psy": "PP", "goa trance": "PG", "goa": "PG", "full-on psytrance": "PT",
            "full-on": "PT"}.get(g, "")


def genre_for(code: str) -> str:
    return GENRES.get(code) or EXTRA_SERIES.get(code, "")


def kit_for(genre: str) -> str:
    return GENRE_KIT.get((genre or "").strip().lower(), "")


def kit_label(kit: str) -> str:
    return f"{kit} {SYNTAKT_KITS[kit]}" if kit in SYNTAKT_KITS else (kit or "")


# The instruments a sound line can be on (spec Table 3.4). Channel = the MIDI channel the Deluge plays it on.
SYNTHS = {"sub37": {"label": "Sub 37", "channel": 15, "clip": "SUB 37", "copies": True},
          "take5": {"label": "Take 5", "channel": 16, "clip": "TAKE 5", "copies": True},
          "deluge": {"label": "Deluge", "channel": None, "clip": "", "copies": False},
          "syntakt": {"label": "Syntakt", "channel": None, "clip": "", "copies": False}}


def synth_label(key: str) -> str:
    return SYNTHS.get(key, {}).get("label", key)
