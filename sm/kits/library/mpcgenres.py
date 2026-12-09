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
from sm.kits.library import mpcnorm

FILE = "mpc-genres.json"

NONE = ""                       # mapped, deliberately, to no genre

# Type words Akai puts where the genre goes when a pack has no genre at all (Classic Drum Machines names
# every kit `Kit-SFM 808 Classy 124`). These are not genres and are never offered as a decision.
#
# 1.35: the list is `mpcnorm.TYPE_WORDS` plus this module's own. The two disagreed, so `Multi-F9 Neptune
# Kick` reached Nigel as a genre to decide — `Multi` is Akai's program TYPE, and `Pack.genre_of` had always
# known that. Two lists that answer the same question are one list.
TYPE_WORDS = tuple(sorted(set(mpcnorm.TYPE_WORDS) | {"kit", "kits", "prog", "program", "drum", "drums"}))

# The genres this mapping needs that an install may not have, offered together by the dialog
# (`{code: (genre, sub-genre)}`). **These codes LOCK the moment an ID uses one**, which is why every one was
# agreed with Nigel before anything was minted, on 9 December 2026:
#
#   * the Rap family (R) — 165 kits in hip-hop genres his scheme had no family for, and H was already House
#   * Techno Classic (TL) — where a bare "Techno" goes. C was already Acid, so Classic takes the L
#   * Year 80s (YE) and Year 90s (YN) — the era kits. He asked for `YR80`, but a genre code is two capital
#     letters and about a dozen regexes across every section read song, pattern and kit IDs on that shape;
#     `Y8` would keep the width but make `Y804` unparseable to all of them. YE and YN group the same kits
#     and leave ID handling alone.
NEEDED = {
    "RB": ("Rap", "Boom Bap"), "RT": ("Rap", "Trap"), "RH": ("Rap", "Hip Hop"), "RR": ("Rap", "RnB"),
    "RD": ("Rap", "Drill"), "RJ": ("Rap", "Jersey"), "RP": ("Rap", "Phonk"), "RN": ("Rap", "Neo Soul"),
    "RY": ("Rap", "Hyphy"),
    "TL": ("Techno", "Classic"),
    "YE": ("Year", "80s"), "YN": ("Year", "90s"),
    "KE": ("Kit", "Electronic"), "KA": ("Kit", "Acoustic"),
}

# A pack whose kits carry no genre word at all, and what they are (`{pack identifier: code}`). The fallback,
# used ONLY when the name has no word of its own - word first, then pack, then nothing, the same order the
# sample types guess in (name, then folders).
#
# 82 of Nigel's 454 are Sample From Mars' Classic Drum Machines, named by MACHINE rather than genre
# (`Kit-SFM 808 Classy 124`): 24 machines from 1966 to 1990, overwhelmingly 1978-1989. The eleven that also
# sit in MPC Factory Kits are the same files. Nigel, 9 Dec 2026: *name them Kit Electronic, and for the
# Acoustic side, Kit Acoustic.*
DEFAULT_PACKS = {
    "com.akaipro.mpc.expansion.classicdrummachines": "KE",
    "com.akaipro.mpc.expansion.mpcfactorykits": "KE",
}

# Where a word goes. Settled with Nigel on 9 December 2026 against his own list, word by word, with the kit
# counts in front of him — so unlike 1.34 these are his decisions rather than a starting guess, and `usable()`
# still drops any whose code this install has not got.
#
# Deliberately absent, so the dialog asks: **Acoustic** (32 kits — the word names the sound source, not a
# genre; 25 of them carry a second word like Funk or Pop that would need six more codes for 13 kits).
DEFAULTS = {
    "techno": "TL",             # bare Techno, 70 kits — Nigel: *put bare Techno under Techno Classic*
    "progtechno": "TP",         # he added Techno Progressive himself
    "prog techno": "TP",
    "house": "HT",
    "techhouse": "HT",
    "deephouse": "HD",
    "afrohouse": "HA",
    "basshouse": "HB",
    "classichouse": "HC",
    "futurehouse": "HF",
    "lofihouse": "HL",
    "garage": "HG",
    "boombap": "RB",
    "trap": "RT",
    "hiphop": "RH",
    "rnb": "RR",
    "drill": "RD",
    "jersey": "RJ",
    "phonk": "RP",
    "neosoul": "RN",
    "hyphy": "RY",
    "lofi": "RL",               # 77-82 bpm, lo-fi hip hop; he added Rap LoFi
    "disco": "DD",
    "latin": "LL",
    "funk": "FC",
    "80s": "YE",
    "90s": "YN",
    "acoustic": "KA",           # 32 kits, real kits sampled - Nigel: *for the Acoustic side, Kit Acoustic*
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


def read_packs(kits_root: str) -> dict:
    """`{pack identifier: code}` as the file has it. Same three states as a word."""
    try:
        with open(path(kits_root), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {str(k): (v.strip().upper() if isinstance(v, str) and v.strip() else NONE)
            for k, v in (data.get("packs") or {}).items() if isinstance(v, str)}


def packs_table_for(kits_root: str, subs: dict | None = None) -> dict:
    """The pack fallback in force: the defaults, with the file winning."""
    got = dict(DEFAULT_PACKS)
    got.update(read_packs(kits_root))
    return got if subs is None else usable(got, subs)


def save(kits_root: str, table: dict, seen: dict | None = None, packs: dict | None = None) -> str:
    """Write the mapping. `seen` is `{norm(word): the spelling Akai used}`, kept only so the file reads well.

    Temp file then rename, like every other list the app owns. There is no merge: unlike the normalization
    record this is a short list of decisions Nigel made, not bookkeeping a second PC could add to
    independently, so the last save wins and says so.

    `packs` is the pack fallback (`{pack identifier: code}`). Passing None keeps whatever is already on
    disk; pass `{}` to clear it deliberately.
    """
    os.makedirs(os.path.dirname(path(kits_root)), exist_ok=True)
    spelled = dict(seen or {})
    out = {}
    for key in sorted(table):
        out[spelled.get(key, key)] = table[key]
    p = path(kits_root)
    tmp = p + ".tmp"
    # `packs=None` means "this caller has nothing to say about packs", not "forget them". Dropping the
    # section would silently lose the mapping for the 82 kits that have no genre word of their own - the
    # one group that cannot be recovered from a kit's name.
    body = {"format": "studio-manager-mpc-genres", "genres": out,
            "packs": dict(packs) if packs is not None else read_packs(kits_root)}
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(body, fh, indent=1, sort_keys=True)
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


def code_for_kit(name: str, pack_id: str, words: dict, packs: dict, sep: str = "-") -> str | None:
    """The genre for one kit: its word if it has one, else its pack, else undecided.

    Word first and pack only as a fallback, so a pack holding both `Techno-Kit-…` and `Kit-SFM 808 …`
    (MPC Factory Kits does) gives the first its own genre and the second the pack's.
    """
    word = word_of(name, sep)
    if word:
        return code_for(word, words)
    key = pack_id or ""
    return packs[key] if key in packs else None


def code_for(word: str, table: dict) -> str | None:
    """The genre code for a word, `NONE` when it is mapped to no genre, or None when it is undecided."""
    if not word:
        return NONE                                 # no word at all is not a question to ask
    key = norm(word)
    return table[key] if key in table else None


def survey(programs: dict, seps: dict | None = None) -> tuple[dict, dict, int]:
    """Count the genre words across a record's programs.

    `programs` is `mpcrecord.Record.entries`; `seps` is `{pack identifier: separator}` from each pack's
    `Expansion.xml`, defaulting to `-`. Returns `(counts by norm(word), the spelling Akai used, the kits
    with no genre word at all counted BY PACK)`.

    1.35: the wordless used to be a single number. 82 of Nigel's are Sample From Mars kits named by machine,
    and the pack is the only thing left to go on, so they are counted per pack and the dialog offers each
    pack a genre of its own.
    """
    counts: dict = {}
    spelled: dict = {}
    none: dict = {}
    for key, entry in (programs or {}).items():
        pid = key.rpartition("/")[0]
        sep = (seps or {}).get(pid) or "-"
        word = word_of(entry.get("name") or key.rpartition("/")[2], sep)
        if not word:
            none[pid] = none.get(pid, 0) + 1          # by pack, because the pack is the only thing left
            continue
        k = norm(word)
        counts[k] = counts.get(k, 0) + 1
        spelled.setdefault(k, word)
    return counts, spelled, none


def undecided(counts: dict, table: dict) -> list:
    """The words with no decision yet, most kits first — what the dialog has to ask about."""
    return sorted((k for k in counts if k not in table), key=lambda k: (-counts[k], k))


def missing_genres(subs: dict) -> dict:
    """Which of `NEEDED` are not in `subs` (`genres.SUBS`), as `{code: (genre, sub-genre)}`.

    Empty once they are all there, which is what hides the dialog's button.
    """
    return {c: pair for c, pair in NEEDED.items() if c not in subs}
