"""The arrangement grid on a song card (1.70, spec 34): sections across, tracks down, every column the same size.

**The Deluge is the truth and always wins** (Nigel, 19 Dec 2026: *what is on the deluge is the truth and should
always win*). The grid is worked out again from the song file at every read; the card adds only what the Deluge
has no place for - which bars are a Verse, where you split or joined a section - and the names you gave.
A name on the Deluge that has CHANGED since the last read replaces the card's, without asking.

Nothing here moves a clip. *I want the arranging to remain on the deluge, otherwise we are rewriting ableton.*

`card.d["grid"]` holds the whole of it, so the song sheet and the card need no song file:
  view, bars, tracks [{key, kind, channel, name, seen, deluge_name, blocks [[from, to, clip]]}], clips {track/clip: name},
  sections [{id, name, seen, kind, from, to, print}], ticks [{bar, sig}], splits [sig], joins [sig]
`card.d["arrangement"]` and `section_names` are kept in step for the sounds' "plays in"."""
from __future__ import annotations

import hashlib
import re
from collections import Counter

_TRANS = re.compile(r"^transition\b", re.I)
_NUMBERED = re.compile(r"\s+\d+$")


def is_transition(name: str) -> bool:
    return bool(_TRANS.match(name or ""))


def _cells(g: dict) -> list:
    """One {track key: clip} for each bar."""
    out = [{} for _ in range(g["bars"])]
    for t in g["tracks"]:
        for a, b, clip in t["blocks"]:
            for i in range(a - 1, min(b, g["bars"])):
                out[i][t["key"]] = clip
    return out


def _class(g: dict, cell: dict) -> str:
    if not cell:
        return "gap"
    for k, c in cell.items():
        n = g["clips"].get(f"{k}/{c}", "")
        if is_transition(n):
            return "t:" + n.lower()
    return "music"


def _sig(a: dict, b: dict) -> tuple:
    """What changes between two bars: which tracks, from what, to what. It names the PLACE in the music and not
    the bar number, so a split you made survives the whole song moving along."""
    diff = [(k, a.get(k, ""), b.get(k, "")) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    return hashlib.sha1(repr(diff).encode()).hexdigest()[:10], len(diff)


def _columns(g: dict) -> tuple[list, list]:
    """The song cut into columns (spec 34.3), and the bars where one track changes alone.

    A gap - bars where no track plays - is a transition waiting to be filled, so it cuts. So does a bar where two
    or more tracks change together. One track changing alone is only marked: on ER01 without its gaps that missed
    two of Nigel's sections, which is why he can split there and why a joint change can be joined."""
    cells = _cells(g)
    if not cells:
        return [], []
    kinds = [_class(g, c) for c in cells]
    cuts, ticks, seen = [1], [], Counter()
    joinable = {}
    for b in range(2, len(cells) + 1):
        a, c = cells[b - 2], cells[b - 1]
        raw, n = _sig(a, c)
        if kinds[b - 2] != kinds[b - 1] or g["view"] == "song":
            cuts.append(b)
            continue
        if not n or kinds[b - 1] != "music":
            continue
        sig = f"{raw}#{seen[raw]}"
        seen[raw] += 1
        if (n >= 2 and sig not in g["joins"]) or (n == 1 and sig in g["splits"]):
            cuts.append(b)
            joinable[b] = sig
        else:
            ticks.append({"bar": b, "sig": sig})
    cols = []
    for i, start in enumerate(cuts):
        end = cuts[i + 1] - 1 if i + 1 < len(cuts) else len(cells)
        k = kinds[start - 1]
        kind = ("section" if k == "music" or g["view"] == "song" else
                "lead" if k == "gap" and start == 1 else "transition")
        cols.append({"from": start, "to": end, "kind": kind, "filled": k != "gap",
                     "cut": joinable.get(start, ""),
                     "print": sorted({f"{t}/{c}" for cell in cells[start - 1:end] for t, c in cell.items()})})
    return cols, ticks


def _alike(a: dict, b: dict) -> float:
    """How much two sections are the same one: the clips they share, or the same tracks in the same bars."""
    x, y = set(a["print"]), set(b["print"])
    score = len(x & y) / len(x | y) if x | y else 0.0
    same_place = (a["from"], a["to"]) == (b["from"], b["to"])
    if same_place and {p.split("/")[0] for p in x} == {p.split("/")[0] for p in y}:
        score = max(score, 0.6)                             # every clip edited, nothing moved
    return score + (0.05 if a["to"] - a["from"] == b["to"] - b["from"] else 0) + (0.02 if same_place else 0)


def _follow(old: list, new: list) -> dict:
    """Which new section each old one is, in order: {new index: old section}. The best whole match rather than the
    first one that fits, or two Verses that play the same clips would swap names."""
    n, m = len(old), len(new)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            s = _alike(old[i], new[j])
            best[i][j] = max(best[i + 1][j], best[i][j + 1], s + best[i + 1][j + 1] if s >= 0.5 else 0)
    out, i, j = {}, 0, 0
    while i < n and j < m:
        s = _alike(old[i], new[j])
        if s >= 0.5 and abs(best[i][j] - (s + best[i + 1][j + 1])) < 1e-9:
            out[j] = old[i]
            i, j = i + 1, j + 1
        elif best[i + 1][j] >= best[i][j + 1]:
            i += 1
        else:
            j += 1
    return out


def _words() -> dict:
    from sm.patterns.model import SECTIONS
    return {s.lower(): s for s in SECTIONS}


def _said_by_clips(g: dict, cols: list) -> list:
    """The name the Deluge gives each section, or "". A clip used in two sections carries the first one's name
    (spec 34.4), so only the clips that play for the FIRST time in a column speak for it. And only a section word,
    or a name two clips agree on: one clip called "Acid" is the name of a sound."""
    words, used, out = _words(), set(), []
    for c in cols:
        fresh = [p for p in c["print"] if p not in used]
        used |= set(c["print"])
        votes = Counter()
        for p in fresh:
            n = _NUMBERED.sub("", g["clips"].get(p, "")).strip()
            if n and not is_transition(n):
                votes[words.get(n.lower(), n)] += 1
        top = votes.most_common(1)
        out.append(top[0][0] if c["kind"] == "section" and top and (top[0][1] > 1 or top[0][0].lower() in words)
                   else "")
    return out


def _build(g: dict, old: list, hints=None, typed=None) -> dict:
    """Work the sections out again and carry the names over."""
    cols, g["ticks"] = _columns(g)
    secs = [c for c in cols if c["kind"] == "section"]
    said = _said_by_clips(g, secs)
    was = _follow([o for o in old if o["kind"] == "section"], secs)
    ids = {o["id"] for o in was.values()}

    def fresh_id(name):
        base = re.sub(r"[^a-z0-9]+", "-", (name or "section").lower()).strip("-") or "section"
        sid, k = base, 2
        while sid in ids:
            sid, k = f"{base}{k}", k + 1
        ids.add(sid)
        return sid

    for i, c in enumerate(secs):
        o = was.get(i)
        if o:
            c.update(id=o["id"], name=o["name"], seen=o.get("seen", ""))
            if said[i] and said[i] != c["seen"]:            # changed on the Deluge since the last read: it wins
                c["name"], c["seen"] = said[i], said[i]
            continue
        c["seen"] = said[i]
        t = (typed or {}).get(c["from"])
        hint = next((h for p in c["print"] if (h := (hints or {}).get(p))), "")
        name = said[i] or (t or ("", ""))[1] or hint
        if not name:                                        # a second Verse has no clip of its own to say so
            near = max(((_alike(x, c), x) for x in secs[:i] if x.get("name")), key=lambda s: s[0], default=None)
            name = near[1]["name"] if near and near[0] > 0.57 else ""
        c["name"] = name
        c["id"] = t[0] if t and t[0] not in ids else ""
        if c["id"]:
            ids.add(c["id"])
        else:
            c["id"] = fresh_id(name)
    n = 0
    for c in cols:
        if c["kind"] == "transition":
            n += 1
            c.update(id=f"transition-{n}", name=f"Transition {n}", seen="")     # numbered in playing order
        elif c["kind"] == "lead":
            c.update(id="lead", name="", seen="")
    g["sections"] = cols
    return g


def _hints(card, raw: dict, studio) -> dict:
    """{track/clip: section}, from clips that ARE one of the song's own patterns ("IM02 DR Intro")."""
    out, at = {}, raw.get("at") or []
    for x in card.patterns() if studio is not None else []:
        i, p = (x.get("clip") or {}).get("at"), studio.pattern(x.get("id", ""))
        if p is not None and getattr(p, "section", "") and isinstance(i, int) and i < len(at):
            out[at[i]] = p.section
    return out


def _typed(card) -> dict:
    """{first bar: (id, name)} from an arrangement typed before 1.70, so its names are not lost."""
    out, bar = {}, 1
    for sec, bars in card.d.get("arrangement") or []:
        out[bar] = (sec, card.section_label(sec))
        try:
            bar += int(bars)
        except (TypeError, ValueError):
            break
    return out


def apply(card, raw: dict | None, studio=None) -> list[str]:
    """Put a song's arrangement on its card. -> what changed, in words."""
    if not raw:
        return []
    old = card.d.get("grid") or {}
    g = {"view": raw["view"], "bars": raw["bars"], "tracks": [dict(t) for t in raw["tracks"]],
         "clips": dict(raw["clips"]), "splits": list(old.get("splits") or []), "joins": list(old.get("joins") or [])}
    before = {t["key"]: t for t in old.get("tracks") or []}
    for t in g["tracks"]:
        o, there = before.get(t["key"]), t.get("deluge_name", "")
        t["seen"] = there
        t["name"] = there if not o or (there and there != o.get("seen", "")) else o.get("name", "")
    _build(g, old.get("sections") or [], _hints(card, raw, studio), None if old else _typed(card))
    card.d["grid"] = g
    _in_step(card)
    if not g["bars"]:
        return []
    now = summary(card)
    return [now] if _shape(old) != _shape(g) else []


def _shape(g: dict):
    return ([(s["from"], s["to"], s["name"]) for s in g.get("sections") or []],
            [(t["key"], t["name"], t["blocks"]) for t in g.get("tracks") or []])


def _in_step(card):
    """The sounds' "plays in" and the other sections of the app still read these two."""
    secs = [s for s in card.d["grid"]["sections"] if s["kind"] == "section"]
    if not secs:
        return
    song_view = card.d["grid"]["view"] == "song"
    card.d["arrangement"] = [[s["id"], 0 if song_view else s["to"] - s["from"] + 1] for s in secs]
    card.d["section_names"] = {s["id"]: label(card.d["grid"], s) for s in secs}


# ---------------------------------------------------------------- what is on screen
def of(card) -> dict | None:
    """The card's grid when it has something to show."""
    g = card.d.get("grid") if card else None
    return g if g and g.get("bars") and g.get("sections") else None


def label(g: dict, s: dict) -> str:
    if s.get("name"):
        return s["name"]
    if s["kind"] == "lead":
        return "Empty"
    return f"Section {s['from']}" if g["view"] == "song" else f"Bars {s['from']}–{s['to']}"


def track_label(t: dict) -> str:
    if t.get("name"):
        return t["name"]
    return f"MIDI {t['channel']}" if t.get("channel") else t["kind"].title()


def letters(g: dict) -> dict:
    """{track/clip: A, B, C...}: the clips of each track in the order they first play."""
    out = {}
    for t in g["tracks"]:
        n = 0
        for _a, _b, c in t["blocks"]:
            k = f"{t['key']}/{c}"
            if k in out or is_transition(g["clips"].get(k, "")):
                continue
            out[k] = chr(ord("A") + n) if n < 26 else str(n + 1)
            n += 1
    return out


def cell(g: dict, s: dict, t: dict, lets: dict) -> str:
    """What a block says: the clip's letter, and the bars it starts late from or stops early at."""
    mine = [b for b in t["blocks"] if b[0] <= s["to"] and b[1] >= s["from"]]
    if not mine:
        return ""
    names = []
    for _a, _b, c in mine:
        k = f"{t['key']}/{c}"
        w = "silent" if c == "silent" else lets.get(k) or f"T{s['name'].split()[-1]}"
        if w not in names:
            names.append(w)
    text = " ".join(names)
    if g["view"] != "song":
        if mine[0][0] > s["from"]:
            text += f" from {mine[0][0]}"
        if mine[-1][1] < s["to"]:
            text += f" to {mine[-1][1]}"
    return text


def length_text(card) -> str:
    g = of(card)
    if not g or g["view"] == "song":
        return ""
    bpm = card.d.get("bpm") or 0
    secs = round(g["bars"] * 240 / bpm) if bpm else 0
    return f"{g['bars']} bars" + (f" · {secs // 60}:{secs % 60:02d}" if secs else "")


def summary(card) -> str:
    g = of(card)
    if not g:
        return ""
    count = Counter("gap" if s["kind"] == "transition" and not s["filled"] else s["kind"] for s in g["sections"])
    words = [(count["section"], "section"), (count["transition"], "transition"), (count["gap"], "gap to fill")]
    bits = [f"{n} {w if n == 1 else w.replace('gap', 'gaps') if 'gap' in w else w + 's'}" for n, w in words if n]
    return " · ".join(x for x in [length_text(card)] + bits if x)


# ---------------------------------------------------------------- what you can do to it
def name_section(card, i: int, name: str) -> bool:
    g = of(card)
    if not g or g["sections"][i]["kind"] != "section":
        return False
    name = (name or "").strip()
    if is_transition(name):
        return False                                        # that word is how a filled gap is told from a section
    g["sections"][i]["name"] = name
    _in_step(card)
    return True


def name_track(card, key: str, name: str) -> bool:
    g = of(card)
    t = next((t for t in g["tracks"] if t["key"] == key), None) if g else None
    if t is None:
        return False
    t["name"] = (name or "").strip() or t.get("deluge_name", "")
    return True


def ticks_in(g: dict, s: dict) -> list:
    return [t for t in g.get("ticks") or [] if s["from"] < t["bar"] <= s["to"]]


def split(card, bar: int) -> bool:
    """Start a new section at a bar where a track changes. The first half keeps the name."""
    g = of(card)
    t = next((t for t in g["ticks"] if t["bar"] == bar), None) if g else None
    if not t:
        return False
    if t["sig"] in g["joins"]:
        g["joins"].remove(t["sig"])
    else:
        g["splits"].append(t["sig"])
    whole = next(s for s in g["sections"] if s["from"] < bar <= s["to"])
    old = [{**s, "to": bar - 1} if s is whole else s for s in g["sections"]]
    keep, name = whole["id"], whole["name"]
    _build(g, old)
    for s in g["sections"]:
        if s["from"] == whole["from"]:
            s["id"], s["name"] = keep, name
        elif s["from"] == bar:
            s["id"] = keep + "-b" if s["id"] == keep else s["id"]
            s["name"] = ""
    _in_step(card)
    return True


def can_join(g: dict, i: int) -> bool:
    return 0 <= i < len(g["sections"]) - 1 and bool(g["sections"][i + 1].get("cut"))


def join(card, i: int) -> bool:
    """Make a section and the next one into one, under the first one's name."""
    g = of(card)
    if not g or not can_join(g, i):
        return False
    a, b = g["sections"][i], g["sections"][i + 1]
    if b["cut"] in g["splits"]:
        g["splits"].remove(b["cut"])
    else:
        g["joins"].append(b["cut"])
    old = [s for s in g["sections"] if s is not b]
    start, keep, name = a["from"], a["id"], a["name"]
    _build(g, old)
    for s in g["sections"]:
        if s["from"] == start:
            s["id"], s["name"] = keep, name
    _in_step(card)
    return True
