"""Search and smart lists (spec 6.6, 11.6).

  velvet roll            words: all must appear in the ID, name, genre, part, style, notes or tags
  genre:psy, genre:chill  genre or sub-genre            part:bass          part (drums, bass, chords, lead, perc, arp, fx)
  key:D  bpm:100         key, and a tempo the pattern suits (or a range, bpm:95-105)
  bars:4                 the pattern's length      style:rolling      a style word
  song:PG01              patterns a song uses       rating:>=4         stars (also =3, <=2, >0)
  source:user            claude, imported, user, song
  tag:dark               a tag you gave
  ondeluge notondeluge outofdate unrated imported insong innosong songcopy needsid   states
"""
from __future__ import annotations

import re
import time

STATES = ("ondeluge", "notondeluge", "outofdate", "unrated", "imported", "recent", "insong", "innosong", "songcopy",
          "needsid")
BUILTIN = [("Unrated", "unrated"), ("Not on the Deluge", "notondeluge"), ("Out of date on the Deluge", "outofdate"),
           ("Imported this week", "recent")]


def parse(q: str) -> dict:
    out = {"words": [], "filters": [], "states": []}
    for tok in re.findall(r'\S+:"[^"]*"|\S+', q or ""):
        low = tok.lower()
        if low in STATES:
            out["states"].append(low)
        elif ":" in tok and not tok.startswith(":"):
            k, v = tok.split(":", 1)
            out["filters"].append((k.lower(), v.strip('"')))
        else:
            out["words"].append(low)
    return out


def _num_test(expr: str, value: float) -> bool:
    mt = re.fullmatch(r"(>=|<=|>|<|=)?\s*(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?", expr.strip())
    if not mt:
        return False
    op, a, b = mt.group(1) or "=", float(mt.group(2)), mt.group(3)
    if b is not None:
        return a <= value <= float(b)
    return {">=": value >= a, "<=": value <= a, ">": value > a, "<": value < a, "=": value == a}[op]


def _bpm_fits(expr: str, bpm: tuple) -> bool:
    if not bpm:
        return False
    lo, hi = bpm[0], bpm[-1]
    mt = re.fullmatch(r"(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?", expr.strip())
    if not mt:
        return False
    a = float(mt.group(1))
    b = float(mt.group(2)) if mt.group(2) else a
    return a <= hi and b >= lo


def matches(p, ctx: dict, q: dict) -> bool:
    """ctx: meta (dict), state ('current' | 'old' | None), songs (set of song IDs using it), mtime."""
    meta = ctx.get("meta", {})
    songs = ctx.get("songs") or set()
    tags = set(meta.get("tags", []))
    hay = " ".join([p.label, p.name, p.part, p.genre, " ".join(p.style), meta.get("notes", ""), " ".join(tags),
                    p.origin]).lower()
    if any(w not in hay for w in q["words"]):
        return False
    for k, v in q["filters"]:
        v = v.lower()
        if k == "genre" and not _matches_genre(p.genre, v):
            return False
        if k == "part" and not (p.part or "").lower().startswith(v) and not (v.startswith("drum") and p.kind != "melodic"
                                                                              and not p.part):
            return False
        if k == "key" and not (p.key_root or "").lower() == v.rstrip("m"):
            return False
        if k == "bpm" and not _bpm_fits(v, p.bpm):
            return False
        if k == "bars" and not _num_test(v, float(p.bars)):
            return False
        if k == "style" and not any(s.lower().startswith(v) for s in p.style):
            return False
        if k == "song" and v.upper() not in songs and p.song.upper() != v.upper():
            return False
        if k == "rating" and not _num_test(v, float(meta.get("rating", 0))):
            return False
        if k == "source" and p.source != v:
            return False
        if k == "tag" and v not in tags:
            return False
    st = ctx.get("state")
    for w in q["states"]:
        if w == "ondeluge" and st != "current":
            return False
        if w == "notondeluge" and (st or p.source not in ("claude", "song")):
            return False
        if w == "outofdate" and st != "old":
            return False
        if w == "unrated" and meta.get("rating"):
            return False
        if w == "imported" and p.source != "imported":
            return False
        if w == "recent" and not (p.source == "imported" and ctx.get("mtime", 0) > time.time() - 7 * 86400):
            return False
        if w == "insong" and not songs:
            return False
        if w == "innosong" and (songs or p.source == "song"):
            return False
        if w == "songcopy" and p.source != "song":
            return False
        if w == "needsid" and p.pid:
            return False
    return True


def run(lib, db, deluge_states: dict, query: str, mtimes: dict | None = None, songs_of=None) -> list:
    """songs_of(pattern ID) -> set of song IDs that list it (Studio Manager's song cards), or None."""
    q = parse(query)
    meta = db.all_meta()
    out = []
    for p in lib.patterns():
        ctx = {"meta": meta.get(p.pid, {}), "state": deluge_states.get(p.pid), "mtime": (mtimes or {}).get(p.path, 0),
               "songs": (songs_of(p.pid) if songs_of and p.pid else set())}
        if matches(p, ctx, q):
            out.append(p)
    return out


def _matches_genre(genre: str, want: str) -> bool:
    """1.12: a genre is two words now — Psy Chill — so genre:psy, genre:chill and genre:"psy chill" all find it."""
    g = (genre or "").lower()
    if g.startswith(want):
        return True
    return any(word.startswith(want) for word in g.split())
