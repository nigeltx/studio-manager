"""Request patterns (spec 11.4, Table 11.4): the form's answers written out as one message to paste into the Music
Studio chat, so requests are consistent and nothing is forgotten. The app sends nothing anywhere."""
from __future__ import annotations

import json
import os

from sm import genres as _genres
from sm.patterns import model as m
from sm.patterns.model import GENRE_KIT, PART_TITLES, kit_label

GENRES = list(_genres.GENRES.values())        # in the list's order (Settings › Genres); remade when it changes


def _refresh_genres():
    GENRES[:] = list(_genres.GENRES.values())


_genres.LISTENERS.append(_refresh_genres)
PARTS = list(PART_TITLES.values())             # Drums, Bass, Chords, Lead, Perc, Arp, FX
PLAYS_ON = {"Drums": "the SYNTAKT kit, DRUMS-2 rows", "Perc": "the SYNTAKT kit, DRUMS-2 rows",
            "Bass": "the SUB 37", "Chords": "the TAKE 5", "Lead": "the Deluge LEAD synth or the Take 5",
            "Arp": "the Take 5 or the Deluge", "FX": "the Deluge"}


def build(f: dict) -> str:
    """f: genre, part, count, key, scale, bars, bpm, style, ids (list), revise (pattern ID), revise_what, extra."""
    lines = []
    if f.get("revise"):
        lines.append(f"Studio Manager — revise {f['revise']}.")
        if f.get("revise_what"):
            lines.append(f"What to change: {f['revise_what'].strip()}")
        lines.append("Keep its ID; the older revision goes to the folder's Archive.")
    else:
        g = f.get("genre") or "Psy Chill"
        part = f.get("part") or "Drums"
        n = int(f.get("count") or 1)
        lines.append(f"Studio Manager — {n} new {g.lower()} {part.lower()} pattern{'s' if n != 1 else ''}, each on "
                     "its own, for any song.")
        if f.get("ids"):
            ids = f["ids"]
            lines.append(f"Use ID {ids[0]}." if len(ids) == 1 else f"Use IDs {ids[0]} to {ids[-1]}.")
        if f.get("key"):
            key = f"{f['key']} {f.get('scale') or '(your choice of scale)'}"
        elif f.get("scale"):
            key = f"your choice of key, {f['scale']}"
        else:
            key = "your choice of key"
        if part not in ("Drums", "Perc"):
            lines.append(f"Key: {key}.")
        lines.append(f"Length: {f.get('bars') or '4 bars'}.")
        lines.append(f"Tempo: {f['bpm']} BPM." if f.get("bpm") else "Tempo: a range that suits the genre.")
        if f.get("style"):
            lines.append(f"Style: {f['style'].strip()}.")
        lines.append(f"Plays on {PLAYS_ON.get(part, part)}.")
        kit = GENRE_KIT.get(g.lower(), "")
        if part in ("Drums", "Perc") and kit:
            lines.append(f"Drums play on the Deluge's SYNTAKT kit with {kit_label(kit)} selected on the Syntakt.")
        elif part in ("Drums", "Perc"):
            lines.append(f"{g} has no Syntakt kit yet: also make its genre kit (kit.json and guide PDF) in the "
                         "genre's bank of the Syntakt project Kits, so the patterns can be heard there as a demo.")
        # 1.20: say which standards each pattern has to suit, so they arrive declaring them (Nigel, 3 Dec 2026)
        if part in ("Drums", "Perc"):
            want = [x for x in (f.get("standards") or []) if x]
            if want:
                lines.append(f'Write them in DRUMS-2 rows and set "standards": {json.dumps(want)} in each file, '
                             "so each one is checked against those too. Leave a standard out of that list for any "
                             "pattern it can't take — the checker names the voices it would lose.")
    if f.get("extra"):
        lines.append(f["extra"].strip())
    g = f.get("genre") or "Psy Chill"
    folder = ("Studio › Patterns › AI › Claude › " + m.genre_folder(g).replace(os.sep, " › ")
              + f" › {f.get('part') or 'Drums'}")
    lines.append("Please read the feedback.json in that genre and part first, check each pattern, and save each one "
                 f"as its own .pmpat file in {folder}.")
    return "\n".join(lines)


def genre_names() -> list[str]:
    return list(GENRES)
