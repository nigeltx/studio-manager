"""The song card's Patterns list (1.70.1): one line for each clip on the Deluge, under its track's name and letter in
the grid, with the sections it plays in and the pattern it came from.

Nigel, 19 Dec 2026: *not all clips/sections have requested patterns*. A clip he made on the Deluge is the song's
own and nothing is missing, so it says "Made on the Deluge", not "not in the library"; and it stays only in the song
(his choice: there is no Save to library)."""
from __future__ import annotations

from dataclasses import dataclass, field

from sm import grid as G
from sm import song as S
from sm.patterns.model import guess_part

MADE = "Made on the Deluge"
SURE = 0.85        # the take-back's: at or above this a clip is a changed pattern, below it a different one


@dataclass
class Row:
    at: int                 # the line's place in card.patterns()
    clip: str               # "Bass A"
    plays: str              # "Intro, Chorus"
    bars: str
    pattern: str
    tip: str = ""
    pid: str = ""           # the pattern to open, when there is one
    track: dict | None = None
    sections: list = field(default_factory=list)      # the named sections it plays in


def names(g: dict | None) -> dict:
    """{track/clip: (track, "Bass A", order)}. The letter is the grid's; a track with one clip needs none."""
    out, lets = {}, G.letters(g) if g else {}
    for i, t in enumerate(g["tracks"] if g else []):
        mine = [k for k in lets if k.rsplit("/", 1)[0] == t["key"] and not k.endswith("/silent")]
        for j, k in enumerate(mine):
            out[k] = (t, G.track_label(t) + (f" {lets[k]}" if len(mine) > 1 else ""), (i, j))
    return out


def plays_in(g: dict, key: str) -> list:
    """The names of the sections a clip plays in, each once; the transitions it plays in when it is in no section."""
    cols = [s for s in g["sections"] if key in s["print"]]
    cols = [s for s in cols if s["kind"] == "section"] or cols
    return list(dict.fromkeys(G.label(g, s) for s in cols))


def rows(card, studio) -> list[Row]:
    g = G.of(card)
    known, out, seen = names(g), [], set()
    for at, x in enumerate(card.patterns()):
        pid, clip = x.get("id", ""), x.get("clip") or {}
        p = studio.pattern(pid) if pid else None
        pattern, tip = (p.label if p else f"{pid}  (not in the library)") if pid else MADE, ""
        near = x.get("near") or {}
        q = studio.pattern(near.get("id", "")) if near and not pid else None
        if q is not None and (near["score"] >= SURE or (S.is_copy_id(q.pid) and q.pid.startswith(card.sid))):
            pattern, pid = f"{q.label}, changed on the Deluge", q.pid
            tip = f"{near['score']:.0%} the same as the pattern"
        elif q is not None:
            tip = f"Closest to {q.label} ({near['score']:.0%})"
        if clip.get("how") == "same notes":
            pattern += " · same notes"
            tip = "The same notes, played with other velocities"
        bars = str(clip.get("bars") or (p.bars if p else "") or "")
        if not clip or x.get("not_in_song"):
            out.append(((2, at), Row(at, "—", "Not in the song", bars, pattern, tip, pid)))
            continue
        key = clip.get("play", "")
        if key and (key, pid) in seen:
            continue                                        # the same clip twice on one track is one part
        seen.add((key, pid))
        if key in known:
            t, name, order = known[key]
            cols = [s for s in g["sections"] if key in s["print"] and s["kind"] == "section" and s["name"]]
            out.append(((0, *order), Row(at, name, ", ".join(plays_in(g, key)), bars, pattern, tip, pid, t,
                                         list(dict.fromkeys(s["name"] for s in cols)))))
            continue
        # a clip in the song that the arranger never plays, or a card last read before 1.70.1
        t = next((t for t in g["tracks"] if key and t["key"] == key.rsplit("/", 1)[0]), None) if g else None
        name = f"{G.track_label(t)}, clip {clip.get('n', '?')}" if t else f"Clip {clip.get('n', '?')}"
        out.append(((1, at), Row(at, name, "Not in the arrangement" if key else "Sync to see", bars, pattern,
                                 tip, pid, t)))
    return [r for _o, r in sorted(out, key=lambda z: z[0])]


def count(card) -> str:
    """For the card's header: "7 clips · 2 patterns"."""
    lines = card.patterns()
    clips = sum(1 for x in lines if x.get("clip") and not x.get("not_in_song"))
    pats = sum(1 for x in lines if x.get("id"))
    bits = [f"{n} {w}{'s' if n != 1 else ''}" for n, w in ((clips, "clip"), (pats, "pattern")) if n]
    return " · ".join(bits) or "no patterns"


def request(card, row: Row, section: str) -> dict:
    """What Request a pattern fills in for a clip: its song, part, section and length, and which track it is for."""
    t, clip = row.track or {}, card.patterns()[row.at].get("clip") or {}
    part = guess_part(G.track_label(t) if t else "", "", "kit" if t.get("kind") == "kit" else "melodic")
    # a MIDI track says which synth it is; a kit's request keeps its own wording about DRUMS-3's rows
    track = f"the song's {G.track_label(t)} track, MIDI channel {t['channel']}" if t.get("channel") else ""
    return {"song": card.sid, "part": part, "section": section, "bars": clip.get("bars") or 0,
            "track": track,
            "extra": f"In place of the clip I made on the Deluge ({row.clip})." if not row.pid else ""}
