"""Genre codes, the Syntakt genre kits, and the instruments (spec 3.2, 3.6). The same table as the Pattern Manager's
model.GENRES / SYNTAKT_KITS, so a song and its set always agree."""
from __future__ import annotations

GENRES = {"PD": "Psydub", "PB": "Psybient", "PC": "Psychill", "PP": "Psyprog", "PG": "Psygoa", "PT": "Psytrance",
          "TR": "Trance",
          # 1.1.2 (Nigel, 29 Nov 2026): the techno genres; plain "Techno" (TC) was dropped, TC is Acid Techno
          "TD": "Detroit Techno", "TN": "Minimal Techno", "TB": "Dub Techno", "TC": "Acid Techno",
          "TK": "Hard Techno", "TM": "Melodic Techno", "TH": "Hypnotic Techno", "TA": "Ambient Techno"}
# older series that keep their IDs (spec 3.2): PS01 Fractal Dawn was written before the codes
EXTRA_SERIES = {"PS": "Psytrance"}
SYNTAKT_KITS = {"A01": "Psydub", "A02": "Psybient", "A03": "Psychill", "A04": "Psyprog", "A05": "Psygoa",
                "A06": "Psytrance"}
GENRE_KIT = {"psydub": "A01", "psybient": "A02", "psychill": "A03", "psyprog": "A04", "psygoa": "A05",
             "psytrance": "A06", "progressive psy": "A04", "goa trance": "A05", "goa": "A05",
             "full-on psytrance": "A06", "full-on": "A06"}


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
