"""Best-guess sample types (Kick, Snare, Closed hat …) from folder and file names.

How a guess is made, in plain steps:
1. The path is split into words: "HDHS_ClosedHat-03.wav" → "hdhs closed hat 03".
2. The file name is checked first. If it names a type, that is the answer.
3. Otherwise the folders are checked from the one holding the file upwards; the first folder that names
   a type gives the answer. So ".../Snares/Bright 01.wav" is a Snare.
4. A hat whose name doesn't say open or closed takes it from its folders ("Closed Hats/Hat 01.wav" is closed);
   only when no folder says either is it judged by length: short = closed, long = open (Studio Manager 1.1,
   spec 16: the name, then the folders, then other clues).
5. A sample is a loop when its name or folder says loop, or gives a tempo (120 bpm).

   1.28 looked at using the loop points in a WAV's own header as a third signal and threw the idea out: all
   54 files in Nigel's library that carry them are drum-machine one-shots — 808 Cowbell.wav, 0.39 seconds,
   with a loop region — because the points mark a SAMPLER'S SUSTAIN LOOP, not "this file is a bar of music".
   Two of them loop eleven milliseconds inside a 3.3-second file. Length alone is no better: 2,031 one-shots
   are over two seconds, and they are pads, drones and risers. The name is still the only honest signal, and
   Set type… is how a wrong one gets fixed.

**The list of types is not in this file.** It lives in `typereg.py` — the built-in list, and Nigel's own in
`Samples\\_Studio Manager\\sample-types.json`, edited in Settings › Sample types…. This file is only the
*procedure*: which text is looked at, in what order, and the three refinements below that are about a
particular kind of sound rather than about any one type's words.

The user's own choice (Set type…) is kept apart from the guess and always wins (see db.py).
"""
from __future__ import annotations

import re

from sm.samples.library import typereg

# Kept as module names so the rest of the app and the tests can go on importing them from here. They follow
# the list in use, which typereg.apply() replaces, so _refresh() is registered as one of its listeners.
UNKNOWN = typereg.UNKNOWN
DRUMS: list[str] = []
MUSIC: list[str] = []
ALL_TYPES: list[str] = []
LABELS: dict = {}


def _refresh():
    DRUMS[:] = typereg.drums()
    MUSIC[:] = typereg.sounds()
    ALL_TYPES[:] = DRUMS + MUSIC
    LABELS.clear()
    LABELS.update({t["name"]: t["label"] for t in typereg.TYPES if t.get("label")})


typereg.LISTENERS.append(_refresh)
typereg.compile_all()
_refresh()

# The three refinements that are about a kind of sound rather than a type's words. Each one no-ops when the
# types it names are not in the list, so deleting Hat in the dialog takes its open-or-closed guess with it.
HAT, CLOSED, OPEN, OTHER_DRUMS = "Hat", "Closed hat", "Open hat", "Other drums"
CLOSED_MAX_SECONDS = 0.35        # a hat shorter than this is taken as closed
OPEN_MIN_SECONDS = 0.6           # a hat longer than this is taken as open

_LOOP = re.compile(r"(?<![a-z])(loops?|looped|\d{2,3} ?bpm|bpm ?\d{2,3})(?![a-z])")
_ONESHOT = re.compile(r"(?<![a-z])(one ?shots?|oneshots?|single ?hits?|hits?)(?![a-z])")
_GENRES = re.compile(r"(?<![a-z])(drum (and |n )?bass|dnb|d n b|drum step|drumstep)(?![a-z])")  # genres, not types


def version():
    """What db.refresh_types stores and compares, so editing the list re-types the library."""
    return typereg.version()


def words(text: str) -> str:
    """'HDHS_ClosedHat-03.wav' → 'hdhs closed hat 03'."""
    text = re.sub(r"\.(wav|aiff?|flac|mp3|ogg)$", "", text, flags=re.I)
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)           # camelCase → camel Case
    text = re.sub(r"([A-Za-z])(\d)", r"\1 \2", text)            # Kick01 → Kick 01
    text = re.sub(r"(\d)([A-Za-z])", r"\1 \2", text)
    text = re.sub(r"[^A-Za-z0-9#]+", " ", text)
    return " ".join(text.lower().split())


def _types_in(text: str) -> list[str]:
    found = typereg.matches_in(_GENRES.sub(" ", text))
    if CLOSED in found or OPEN in found:
        found = [t for t in found if t != HAT]
    specific = [t for t in found if t != OTHER_DRUMS]
    if any(t in DRUMS for t in specific):
        found = specific                           # "Drums/Kicks/…" is a kick, not "other drums"
    return found


def guess(rel: str, seconds: float | None = None) -> tuple[list[str], bool, str]:
    """(types, is_loop, why) for a library path like 'Paid/Vendor/Pack/Kicks/Kick 01.wav'."""
    parts = rel.split("/")
    name, folders = parts[-1], parts[1:-1]          # the top folder (Factory/Free/Paid) says nothing about type
    name_w = words(name)
    types, why = _types_in(name_w), "file name"
    if not types:
        for f in reversed(folders):
            types = _types_in(words(f))
            if types:
                why = f"folder “{f}”"
                break
    if types == [HAT]:
        for f in reversed(folders):
            ft = _types_in(words(f))
            if CLOSED in ft or OPEN in ft:
                types = [CLOSED if CLOSED in ft else OPEN]
                why += f"; open or closed from the folder “{f}”"
                break
    if types == [HAT] and seconds:
        if seconds < CLOSED_MAX_SECONDS:
            types, why = [CLOSED], why + "; short, so taken as closed"
        elif seconds > OPEN_MIN_SECONDS:
            types, why = [OPEN], why + "; long, so taken as open"
    all_w = " ".join([words(f) for f in folders] + [name_w])
    if _ONESHOT.search(name_w):
        loop = False
    else:
        loop = bool(_LOOP.search(name_w) or _LOOP.search(all_w) and not _ONESHOT.search(all_w))
    return types or [UNKNOWN], loop, (why if types else "no type word in the name or folders")


def label(t: str) -> str:
    return LABELS.get(t, t)


def pack(types: list[str]) -> str:
    """Stored form: ',Kick,Snare,' so a query can look for ',Kick,'."""
    return "," + ",".join(types) + "," if types else ""


def unpack(s: str | None) -> list[str]:
    return [t for t in (s or "").split(",") if t]
