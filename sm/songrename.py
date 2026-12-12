"""Change a song's NAME (1.54, Nigel 12 Dec 2026: *the song name in the app should be read only with an edit
button. When I change the name, a confirmation should be shown because it will rename all references to that
id/song in the app and on the deluge*).

This is `sm/regenre.py`'s sibling, and the split between them is the point:

    regenre    changes the song's ID       ZZ01 -> PT04        the ID moves, the name may too
    songrename changes the song's NAME     PT04 Ember Gate -> PT04 Night Garden

The ID is in the file names; the NAME is in the folder names. A song's folder is `"<ID> <name>"`
(`studio.folder_name`), every library keeps its song copies under a folder of the same shape, and — the part
that is easy to miss — **so does the Deluge's card**: `send.target_path` puts a song's pattern in
`PATTERNS/RHYTHMIC/KIT/<the song's folder name>/`, not under its bare ID. So renaming a song and doing nothing
else leaves a folder on the instrument under the old name, which the next send would walk past and fill a
second folder beside it.

That is why Nigel's "and on the deluge" was right and the first reading of it was wrong. The card half is
`sm/patterns/songmove.py`, because the card belongs to Patterns and nothing else may write to it.

Three rules carried over from regenre, for the same reasons:

- **Plan first, then run.** `plan` touches nothing and fills `problems` with anything in the way; `run`
  refuses a plan that has problems and does the song's own folder LAST, so a failure part-way leaves the song
  where it was rather than somewhere in between.
- **Nothing inside the folder is renamed.** Those files are named after the ID, which is not changing. A name
  change moves folders and rewrites one field; that is all it is.
- **The ID is untouched**, so no number is minted and none is freed.
"""
from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass, field

from sm import song as S
from sm import songcopies

log = logging.getLogger("sm.songrename")

BAD = '<>:"/\\|?*'


@dataclass
class Plan:
    song: object
    old_name: str
    new_name: str
    sid: str = ""
    folder_from: str = ""
    folder_to: str = ""
    copies: list = field(default_factory=list)     # [(what, from, to)] a library's song-copy folder
    card: object = None                            # a sm.patterns.send.Plan of rename lines, or None
    problems: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def moves(self) -> int:
        return (1 if self.folder_to else 0) + len(self.copies)

    def summary(self) -> str:
        bits = [f"“{self.old_name or self.sid}” becomes “{self.new_name}”"]
        if self.folder_to:
            bits.append(f"the song's folder becomes “{os.path.basename(self.folder_to)}”")
        if self.copies:
            bits.append(f"{len(self.copies)} song-copy folder{'s' if len(self.copies) != 1 else ''} move")
        n = len(self.card.lines) if self.card is not None else 0
        if n:
            bits.append(f"{n} pattern file{'s' if n != 1 else ''} move on the Deluge")
        return "; ".join(bits) + "."


def tidy(name: str) -> str:
    """What a name may be. The folder is built from it, so the characters Windows refuses go first."""
    return "".join(c for c in (name or "") if c not in BAD).strip().rstrip(". ")


def plan(studio, song, new_name: str) -> Plan:
    """What renaming this song would do. Touches nothing."""
    new_name = tidy(new_name)
    p = Plan(song=song, old_name=song.name, new_name=new_name, sid=song.sid)
    if not new_name:
        p.problems.append("A song needs a name.")
        return p
    if new_name == song.name:
        p.problems.append(f"{song.sid} is already called “{new_name}”.")
        return p
    other = next((s for s in studio.songs
                  if s.sid != song.sid and s.name.lower() == new_name.lower()), None)
    if other is not None:
        # Not fatal in principle — the ID is what identifies a song — but two songs with one name makes
        # every folder list in the app ambiguous to read, and he is the one who has to read them.
        p.problems.append(f"{other.sid} is already called “{new_name}”.")
        return p

    folder = song.folder or ""
    if not folder or not os.path.isdir(folder):
        p.problems.append("The song's folder isn't there.")
        return p
    p.folder_from = folder
    p.folder_to = os.path.join(os.path.dirname(folder), studio.folder_name(song.sid, new_name))
    if os.path.exists(p.folder_to) and os.path.normcase(p.folder_to) != os.path.normcase(folder):
        p.problems.append(f"There is already a folder called “{os.path.basename(p.folder_to)}”.")
        return p

    root = os.path.dirname(studio.songs_dir)
    for what, d in songcopies.copy_dirs(root, song.sid):
        to = os.path.join(os.path.dirname(d), studio.folder_name(song.sid, new_name))
        if os.path.normcase(to) == os.path.normcase(d):
            continue                                   # already named that way
        if os.path.exists(to):
            p.problems.append(f"{what} already has a folder called “{os.path.basename(to)}”.")
            continue
        p.copies.append((what, d, to))
    return p


def run(studio, p: Plan) -> Plan:
    """Carry the plan out. The song's own folder goes last, so a failure leaves it where it was."""
    if not p.ok:
        raise S.SongError("; ".join(p.problems))
    song = p.song

    for what, frm, to in p.copies:
        shutil.move(frm, to)
        log.info("%s: %s renamed to %s", what, os.path.basename(frm), os.path.basename(to))

    song.d["name"] = p.new_name                        # the card itself
    song.save()

    if os.path.normcase(p.folder_to) != os.path.normcase(p.folder_from):
        shutil.move(p.folder_from, p.folder_to)
        # `Song.folder` is derived from `path`, as regenre already knew: setting the path moves the song.
        song.path = os.path.join(p.folder_to, os.path.basename(song.path or (song.sid + S.EXT)))
    studio.folders[song.sid] = p.folder_to or p.folder_from
    studio.journal("rename song", f"{p.sid}: “{p.old_name}” -> “{p.new_name}”", song.path)
    log.info("%s renamed: %r -> %r", p.sid, p.old_name, p.new_name)
    return p
