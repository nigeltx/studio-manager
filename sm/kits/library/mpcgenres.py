"""Akai's genre word on a drum program, mapped onto Nigel's own genres (1.34).

Akai names a program `<genre>-<type>-<name>` with the pack's declared separator, so the genre is **stated**
rather than guessed — `mpcnorm.Pack.genre_of` reads it. But Akai's word names a *family* at best: 70 of
Nigel's 454 kits say only "Techno", and his scheme has eight Techno sub-genres. A kit ID is sub-genre + `MP`
+ number (`TMMP001`), so something has to choose the sub-genre, and that something is **Nigel, once per
word** — 29 decisions instead of 454 (Nigel, 9 Dec 2026: *there needs to be a mapping of MPC genres to the
app genres, and if some are missing or cannot be guessed then prompt the user*).

Same arrangement as `genres.json`, `standards.json` and `sample-types.json`: `DEFAULTS` is only the start,
and once `Kits\\_Studio Manager\\mpc-genres.json` exists **it** is the mapping.

Three states, and the difference between the last two matters:

* a word mapped to a code — kits with that word take that genre, so they get an ID and a name
* a word mapped to `NONE` (`""`) — **decided** to have no genre, so no ID and no rename, deliberately
* a word not in the table at all — **undecided**, and the dialog asks

So "I looked at Acoustic and it isn't one of my genres" is recorded, and is never asked about again, while a
word from a pack bought next month is asked about the first time it is seen. Nothing is ever assumed from the
absence of an entry.

**Words are matched loosely, so a near-duplicate is one decision**: `Lofi` and `LoFi` are the same word, and
so are `Afro House` and `AfroHouse`. The spelling Akai used is kept for display; `norm()` is the key.
"""
from __future__ import annotations

import json
import os
import re

from sm import marker

FILE = "mpc-genres.json"

NONE = ""                       # mapped, deliberately, to no genre

# Type words Akai puts where the genre goes when a pack has no genre at all (Classic Drum Machines names
# every kit `Kit-SFM 808 Classy 124`). These are not genres and are never offered as a decision.
TYPE_WORDS = ("kit", "kits", "prog", "program", "drum", "drums")

# The Rap family, offered when it is missing (Nigel, 9 Dec 2026: letter R, all nine sub-genres). 165 of his
# kits are in genres his own scheme has no family for, and H was already House. These codes LOCK the moment
# an ID uses one, which is why they were agreed before anything was minted.
RAP_FAMILY = ("R", "Rap")
RAP_SUBS = {"RB": "Boom Bap", "RT": "Trap", "RH": "Hip Hop", "RR": "RnB", "RD": "Drill",
            "RJ": "Jersey", "RP": "Phonk", "RN": "Neo Soul", "RY": "Hyphy"}

# Where a word goes before anyone has said otherwise. Only the words whose family is not in doubt are here;
# an era or a texture (Acoustic, 80s, Lofi) and every House variant are left OUT, so the dialog asks rather
# than filing 70 kits under a guess (Nigel: *show me each one to decide*).
#
# A bare "Techno" is the one real choice in this table: Melodic is the closest of his eight, and it is a
# default, not a finding — the dialog shows it and he can change it in one click.
DEFAULTS = {
    "techno": "TM",
    "progtechno": "TM",
    "prog techno": "TM",
    "house": "HT",
    "boombap": "RB",
    "trap": "RT",
    "hiphop": "RH",
    "rnb": "RR",
    "drill": "RD",
    "jersey": "RJ",
    "phonk": "RP",
    "neosoul": "RN",
    "hyphy": "RY",
}


def norm(word: str) -> str:
    """The key a word is matched on: lower case, and spaces and punctuation dropped.

    `Lofi` and `LoFi` are one decision, and so are `Afro House` and `AfroHouse`. Without this a pack that
    spells a word its own way would ask the same question again.
    """
    return re.sub(r"[^a-z0-9]+", "", (word or "").lower())


def is_type_word(word: str) -> bool:
    return norm(word) in {norm(w) for w in TYPE_WORDS}


def word_of(name: str, sep: str = "-") -> str:
    """Akai's genre word from a program's file name, or "" when it has none.

    `HipHop-Kit-F9 Belmont Kit 98.xtd` -> `HipHop`; `Kit-SFM 808 Classy 124.xtd` -> "" (a type word, not a
    genre); a name with no separator at all -> "". The `.Drum` / `.Keygroup` part of an MPC 3 name is not
    the extension, so it is stripped first.
    """
    stem = os.path.splitext(name or "")[0]
    stem = re.sub(r"\.(Drum|Keygroup|Plugin)$", "", stem, flags=re.I)
    if not sep or sep not in stem:
        return ""
    head, _, rest = stem.partition(sep)
    head = head.strip()
    if not rest.strip() or not head or is_type_word(head):
        return ""
    return head


def path(kits_root: str) -> str:
    return os.path.join(kits_root, marker.NAME, FILE)


def read(kits_root: str) -> dict:
    """`{norm(word): code}` as the file has it, or `{}` when there is no usable file.

    A value of `""` is a real decision (no genre) and is kept; a word simply absent is undecided.
    """
    try:
        with open(path(kits_root), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    got = {}
    for word, code in (data.get("genres") or {}).items():
        if isinstance(code, str):
            got[norm(word)] = code.strip().upper() if code.strip() else NONE
    return got


def save(kits_root: str, table: dict, seen: dict | None = None) -> str:
    """Write the mapping. `seen` is `{norm(word): the spelling Akai used}`, kept only so the file reads well.

    Temp file then rename, like every other list the app owns. There is no merge: unlike the normalization
    record this is a short list of decisions Nigel made, not bookkeeping a second PC could add to
    independently, so the last save wins and says so.
    """
    os.makedirs(os.path.dirname(path(kits_root)), exist_ok=True)
    spelled = dict(seen or {})
    out = {}
    for key in sorted(table):
        out[spelled.get(key, key)] = table[key]
    p = path(kits_root)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"format": "studio-manager-mpc-genres", "genres": out}, fh, indent=1, sort_keys=True)
    os.replace(tmp, p)
    return p


def usable(table: dict, subs: dict) -> dict:
    """`table` with any entry dropped whose genre code is not in `subs` (`genres.SUBS`).

    A default may name a genre that this install has not got: `HT` (House › Tech) is in Nigel's own
    `genres.json` and in no built-in list, and the nine Rap codes do not exist until he adds them. Filing a
    kit into a genre the app cannot show would be worse than asking, so such an entry reads as **undecided**
    and the dialog asks — which is also what happens, correctly, if a genre is ever removed from the list.

    A decision of `NONE` names no genre, so it is always kept.
    """
    return {w: c for w, c in table.items() if not c or c in subs}


def table_for(kits_root: str, subs: dict | None = None) -> dict:
    """The mapping in force: the defaults, with the file winning wherever it has an entry.

    `subs` is the genre list to check against (`genres.SUBS`); pass None to skip the check.
    """
    got = dict(DEFAULTS)
    got.update(read(kits_root))
    return got if subs is None else usable(got, subs)


def code_for(word: str, table: dict) -> str | None:
    """The genre code for a word, `NONE` when it is mapped to no genre, or None when it is undecided."""
    if not word:
        return NONE                                 # no word at all is not a question to ask
    key = norm(word)
    return table[key] if key in table else None


def survey(programs: dict, seps: dict | None = None) -> tuple[dict, dict, int]:
    """Count the genre words across a record's programs.

    `programs` is `mpcrecord.Record.entries`; `seps` is `{pack identifier: separator}` from each pack's
    `Expansion.xml`, defaulting to `-`. Returns `(counts by norm(word), the spelling Akai used, how many
    kits carry no genre word at all)`.
    """
    counts: dict = {}
    spelled: dict = {}
    none = 0
    for key, entry in (programs or {}).items():
        pid = key.rpartition("/")[0]
        sep = (seps or {}).get(pid) or "-"
        word = word_of(entry.get("name") or key.rpartition("/")[2], sep)
        if not word:
            none += 1
            continue
        k = norm(word)
        counts[k] = counts.get(k, 0) + 1
        spelled.setdefault(k, word)
    return counts, spelled, none


def undecided(counts: dict, table: dict) -> list:
    """The words with no decision yet, most kits first — what the dialog has to ask about."""
    return sorted((k for k in counts if k not in table), key=lambda k: (-counts[k], k))


def rap_missing(subs: dict) -> dict:
    """Which of the Rap sub-genres are not in `subs` (`genres.SUBS`). Empty once the family is there."""
    return {c: n for c, n in RAP_SUBS.items() if c not in subs}
