"""Changes made on the Deluge cycle back into the pattern (1.56).

Nigel, 12 Dec 2026: *Patterns will be developed and cycled, and at some point will be modified on the deluge.
The changes should cycle back into the original pattern. For example, for IM02, IM02 DR Drums was slightly
modified but is definitely used in the song. There needs to be a way to keep them in sync.*

So this is Read Deluge's other direction. Read Deluge already asks "which pattern is this clip?" and answers
"IM02 DR, 93%" — which is the app saying the song plays a changed version of its own pattern and then doing
nothing about it. This takes that change in.

**The change lives in the CLIP, not in a file on the card** (his choice): he loads a pattern into a clip and
edits it there, and the pattern file on the card still holds the old version. So the source is the song's
own XML, which `deluge.keep_copy` already keeps a dated copy of in `Songs\\<song>\\Deluge\\` — meaning this
can be offered any time after a read, not only in the instant one finishes.

**The old version is archived and the ID is kept** (his choice): `IM02 DR` stays `IM02 DR`, gains a
revision, and what it used to play goes to the song folder's `Archive`, exactly as a revision Claude writes
already does. The song's card goes on pointing at the same pattern, and nothing is lost.

**The rows are translated back, never assumed.** A send may write the pattern TRANSLATED — MPC before 1.57,
and every song saved before 1.58 holds DRUMS-2's rows — so a clip loaded from such a file comes back in that
standard's rows: MPC puts the kick on row 1 where DRUMS-3 has it on row 0, and every voice above it moves
too. Since 1.58 the library is itself DRUMS-3, so a clip sent in the default standard comes back as it went. Taking such a clip in as if its rows were the
pattern's own would scramble every voice silently, which would be worse than not having the feature. So
`model.standard_of` MEASURES which standard the clip is in and `model.rows_back` inverts it, and a clip
whose standard cannot be established well enough is refused rather than guessed at.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import time
from dataclasses import dataclass, field

from sm.patterns import model as m

log = logging.getLogger("sm.patterns.takeback")

FLOOR = 0.5          # below this a clip is not that pattern at all — the same bar `deluge.NEAR` keeps
SURE = 0.85          # at or above this it is a tweak rather than a different pattern, so it is ticked
EXT = m.PATTERN_EXT


@dataclass
class Item:
    pattern: object                   # the song's .pmpat as it stands
    clip: object = None               # the Pattern read out of the song's clip
    clip_no: int = 0
    score: float = 0.0
    standard: str = ""                # the standard the clip's rows are in ("" = the pattern's own)
    lost: dict = field(default_factory=dict)
    tick: bool = True
    went: str = ""                    # where the old version was archived

    @property
    def pid(self) -> str:
        return self.pattern.pid

    @property
    def why(self) -> str:
        bits = [f"clip {self.clip_no} is {self.score:.0%} of it"]
        if self.standard:
            bits.append(f"in {self.standard} rows")
        if self.lost:
            bits.append(f"{len(self.lost)} row{'s' if len(self.lost) != 1 else ''} can't come back")
        return ", ".join(bits)


def song_xml(song_folder: str) -> str:
    """The newest Deluge song file kept for this song, or "". `deluge.keep_copy` writes one per read, dated,
    so the clips can be read again long after the read that fetched them.

    It goes through `deluge.newest_kept` (1.56.1) rather than globbing the folder itself: the name is that
    module's own convention, and the re-match that follows a take-back has to read THE SAME file this did
    or its clip numbers would mean something else. The import is inside the function because nothing else
    in this section reaches up out of `sm/patterns/`."""
    from sm import deluge as D
    return D.newest_kept(song_folder)


def clips_of(path: str) -> list:
    if not path:
        return []
    try:
        with open(path, "rb") as f:
            # 1.70: a transition is made from the parts around it, so it would look like a changed version of one
            return [c for c in m.clips_in_song(f.read()) if not c.transition]
    except (OSError, ValueError, m.PatternFileError, m.SetError):
        return []


def drift(clips, patterns) -> list:
    """Which of a song's own patterns the Deluge is playing a changed version of.

    One clip answers for at most one pattern and the other way round, taken best score first — otherwise a
    song with two similar drum patterns would have both take back the same clip and the second would quietly
    lose what it had.
    """
    pairs = []
    for p in patterns:
        if p.kind not in ("kit", "drum"):
            continue
        for n, c in enumerate(clips, 1):
            cp = getattr(c, "pattern", c)
            if cp.kind not in ("kit", "drum"):
                continue
            std, score = m.standard_of(p, cp)
            if score >= FLOOR:
                pairs.append((score, n, p, cp, std))
    pairs.sort(key=lambda x: (-x[0], x[1]))
    out, used_p, used_c = [], set(), set()
    for score, n, p, cp, std in pairs:
        if p.pid in used_p or n in used_c:
            continue
        used_p.add(p.pid)
        used_c.add(n)
        if score >= 1.0:
            continue                      # it is already exactly that pattern: nothing to bring back
        notes, lost = m.rows_back(cp.notes, std, p.kit_layout)
        out.append(Item(pattern=p, clip=cp, clip_no=n, score=score, standard=std, lost=lost,
                        tick=score >= SURE))
    out.sort(key=lambda i: i.pid)
    return out


def apply_one(item: Item) -> str:
    """Archive what the pattern plays now and write the clip's version in its place, same ID, next revision.
    -> the archived file's path.

    The pattern keeps everything that makes it what it IS — its ID, name, part, section, song, `from`, key,
    tempo and style — and takes only what it PLAYS. A revision replaces the content, not the identity.
    """
    p = item.pattern
    if not p.path or not os.path.isfile(p.path):
        raise OSError(f"{p.pid} isn't on the disk")
    with open(p.path, encoding="utf-8") as f:
        d = json.load(f)
    notes, lost = m.rows_back(item.clip.notes, item.standard, p.kit_layout)
    if not notes:
        raise OSError(f"{p.pid}: none of the clip's rows could be put back into {p.kit_layout}")
    archived = _archive(p.path, int(d.get("revision") or 1))
    d["notes"] = m.notes_to_dict(notes, p.kind, p.kit_layout)
    d["revision"] = int(d.get("revision") or 1) + 1
    d["bars"] = item.clip.bars or d.get("bars")
    d["from_deluge"] = time.strftime("%Y-%m-%d %H:%M")
    if lost:
        d["lost_on_the_way_back"] = sorted(str(x) for x in lost)
    tmp = p.path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, p.path)
    item.went = archived
    log.info("%s: took the Deluge's version (clip %d, %.0f%%, %s rows); old one in %s",
             p.pid, item.clip_no, item.score * 100, item.standard or p.kit_layout,
             os.path.basename(archived))
    return archived


def _archive(path: str, revision: int) -> str:
    """The version being replaced, kept beside the song's patterns as a revision — the same Archive folder
    `library.retire_copy` uses, and the one `deluge.match()` reads old revisions out of."""
    dest = os.path.join(os.path.dirname(path), "Archive")
    os.makedirs(dest, exist_ok=True)
    stem = os.path.splitext(os.path.basename(path))[0]
    dst = os.path.join(dest, f"{stem} r{revision}{EXT}")
    k = revision
    while os.path.exists(dst):
        k += 1
        dst = os.path.join(dest, f"{stem} r{k}{EXT}")
    shutil.copy2(path, dst)
    return dst


def run(items) -> tuple:
    """-> (done, problems). Each pattern is taken in on its own, so one that cannot be is reported and the
    rest still go — there is no sense in which they belong to one transaction."""
    done, problems = [], []
    for i in items:
        if not i.tick:
            continue
        try:
            apply_one(i)
            done.append(i)
        except (OSError, ValueError, m.PatternFileError) as e:
            problems.append(f"{i.pid}: {e}")
    return done, problems
