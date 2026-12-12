"""Move the library's own patterns into the songs that use them (1.55).

Nigel, 12 Dec 2026: *I want to move away from generic genre-based patterns to song-specific patterns*, and
then, asked what should happen to the nineteen already in the library: **move the ones a song uses into that
song's folder, and get rid of the rest.** This is that, once.

**What counts as "a song uses it" is the card, and the card says it two ways, which are not equally strong.**
Both are kept and both are named on the plan, because the weaker one is a guess and he should be able to see
which is which before he agrees to it:

- `typed` — the song's card carries a `patterns[]` line with that ID. He put it there himself. That is his
  own association and the strongest thing available, and it counts **even when the line says
  `not_in_song`**: that flag means the song does not PLAY the pattern, which is a fact about the clips, not
  a retraction of the link he made.
- `near` — a clip on that song matched the pattern above `deluge.NEAR` without being it. The matcher's
  guess, nothing more.

**Not one of his nineteen is played exactly by any song** (checked against all nine cards after the 12 Dec
read), so there is no third and strongest grade to have. That is the finding this whole feature rests on and
it is why the operation is worth doing at all.

**A moved pattern becomes a song's own**, through `library.make_song_copy`: it is renamed `IB01 DR` and its
`from` keeps the library ID, so what it came from is never lost. The original then goes to the library's
trash with the rest, through `sm/deletion.py` — so **Undo puts the whole thing back**, and nothing here
deletes anything.

**The card is not touched.** A moved pattern's file on the Deluge still sits under its old name in its genre
folder, and the trashed ones are still there too; `stale_on_card` says which, and sending the moved ones
again is what puts them where they now belong. Reaching into the card here would mean a second write to the
instrument inside an operation that is already a bulk move on Drive, and the two failures would be hard to
tell apart.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

log = logging.getLogger("sm.patterns.tosongs")

TYPED, NEAR = "typed", "near"
WHY = {TYPED: "on the song's card", NEAR: "a clip on the song is close to it"}


@dataclass
class Item:
    pattern: object                   # the library Pattern
    pid: str = ""
    song: str = ""                    # "" = nothing uses it, so it goes to the trash
    label: str = ""
    how: str = ""                     # TYPED or NEAR
    score: float = 0.0                # NEAR only
    tick: bool = True
    went: str = ""                    # where it ended up

    @property
    def moves(self) -> bool:
        return bool(self.song)

    @property
    def why(self) -> str:
        if not self.song:
            return "no song names it"
        if self.how == NEAR:
            return f"{WHY[NEAR]} ({self.score:.0%})"
        return WHY.get(self.how, self.how)


@dataclass
class Plan:
    items: list = field(default_factory=list)

    @property
    def to_move(self) -> list:
        return [i for i in self.items if i.tick and i.moves]

    @property
    def to_trash(self) -> list:
        return [i for i in self.items if i.tick and not i.moves]

    def summary(self) -> str:
        m, t = len(self.to_move), len(self.to_trash)
        return (f"{m} pattern{'s' if m != 1 else ''} move into song folders; "
                f"{t} go{'es' if t == 1 else ''} to the library's trash.")


def refs_from_cards(songs) -> dict:
    """{pattern ID: (song id, label, how, score)} — what every song's card says about a library pattern.

    `songs` is an iterable of song cards (anything with `.sid`, `.label` and `.d`). A typed line always
    beats a near match, and an earlier song beats a later one for the same pattern, so the answer does not
    depend on what order the cards happened to be read in.
    """
    out: dict = {}
    for s in songs:
        lines = (getattr(s, "d", None) or {}).get("patterns") or []
        for ln in lines:
            if not isinstance(ln, dict):
                continue
            for pid, how, score in _refs_in(ln):
                if not pid:
                    continue
                have = out.get(pid)
                if have and (have[2] == TYPED or how != TYPED):
                    continue                       # typed wins; otherwise first one in wins
                out[pid] = (s.sid, s.label, how, score)
    return out


def _refs_in(line: dict):
    pid = str(line.get("id") or "").strip()
    if pid:
        yield pid, TYPED, 0.0
    near = line.get("near") or {}
    if isinstance(near, dict) and near.get("id"):
        yield str(near["id"]).strip(), NEAR, float(near.get("score") or 0.0)


def plan(lib, songs) -> Plan:
    """What moving the library into songs would do. Touches nothing."""
    refs = refs_from_cards(songs)
    p = Plan()
    for pat in sorted(lib.claude, key=lambda x: x.pid):
        if not pat.path:
            continue
        sid, label, how, score = refs.get(pat.pid, ("", "", "", 0.0))
        p.items.append(Item(pattern=pat, pid=pat.pid, song=sid, label=label, how=how, score=score))
    return p


def stale_on_card(p: Plan, deluge_files) -> list:
    """The files this leaves behind on the Deluge, under names the library will no longer have. Said rather
    than fixed: sending the moved ones again is what puts them where they now belong, and reaching into the
    card inside a bulk move on Drive would make the two failures hard to tell apart.

    A card file belongs to a pattern when its name IS that ID or begins with it and a separator — the same
    rule `regenre._renamed` and `songmove._renamed` keep, so "IBDR0011 Other" is never taken for IBDR001.
    """
    import re
    ids = [i.pid for i in p.items if i.tick and i.pid]
    if not ids:
        return []
    rx = re.compile("|".join(re.escape(x) for x in ids) + r"(?=$|[ _.\-])", re.I)
    out = []
    for f in deluge_files or []:
        rel = str(f.get("path", "")).replace("\\", "/")
        name = os.path.splitext(os.path.basename(rel))[0]
        if rx.match(name):
            out.append(rel)
    return sorted(set(out))


def run(lib, p: Plan, delete) -> Plan:
    """Carry the plan out. `delete(paths)` takes the originals to the library's trash — `sm/deletion.py`,
    passed in so this module never removes anything itself and Undo stays the one way back.

    The copies are made FIRST and the originals go in one delete at the end, so a failure part-way leaves
    the library whole with a few extra song copies in it rather than patterns that are in neither place.
    """
    made = []
    for i in p.to_move:
        try:
            i.went = make_copy(lib.root, i.pattern, i.song, i.label)
            made.append(i)
        except OSError as e:
            i.went = ""
            log.warning("%s could not be copied into %s: %s", i.pid, i.song, e)
    paths = [i.pattern.path for i in made] + [i.pattern.path for i in p.to_trash]
    if paths:
        delete(paths)
    log.info("the library moved into songs: %d copied, %d to the trash", len(made), len(p.to_trash))
    return p


def make_copy(root: str, pattern, song: str, label: str) -> str:
    from sm.patterns import library as L
    return L.make_song_copy(root, pattern, song, label, origin=pattern.pid)
