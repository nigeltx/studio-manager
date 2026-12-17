"""A song's pattern files on the Deluge, when the song is renamed or its genre changes (1.54).

`send.target_path` puts a song's pattern in `PATTERNS/RHYTHMIC/KIT/<the song's folder name>/`, and that folder
name is the song's whole label — `PT02 Ember Gate`, not `PT02`. So renaming a song and doing nothing else
leaves a folder on the instrument under the old name; the next send would walk straight past it and fill a
second folder beside it, and the Deluge's own file list — which is where Nigel picks a pattern — would show
the song twice. That is what he meant by *it will rename all references to that id/song in the app and on the
deluge*.

**This builds `send.Plan` rename lines and nothing else.** A rename line is already what `send._apply_line`
handles, what the journal records and what `undo_plan` reverses, so moving a song's folder on the card costs
no new write path, gets the read-back-and-compare discipline for free, and shows up in History like any other
send. Writing a second mover would have been the fourth place in this app that writes to the card.

**The old folder is left behind, empty.** Neither target can remove a directory — there is no such call in
`CardTarget` or `UsbTarget`, and adding one so a rename could tidy up after itself would be the one operation
on the card that destroys rather than moves. An empty folder on the Deluge costs nothing but a line in a list.
"""
from __future__ import annotations

import os
import re

from sm.patterns import send


def card_folder(folder_name: str) -> str:
    """The name a song's folder has ON THE CARD. `send.target_path` runs every path part through `safe`, so
    this has to as well or a song whose name holds a character the card can't take would never match."""
    return send.safe(os.path.basename(str(folder_name or "").replace("\\", "/").rstrip("/")))


def _renamed(name: str, old_id: str, new_id: str) -> str:
    """'PT02 DR Break.XML' -> 'PG05 DR Break.XML' when the ID changes. The same rule `regenre._renamed`
    keeps: matched at the start only, case ignored, and what follows must end the name or separate from it,
    so 'PT021 Other.XML' — a different song — is left alone."""
    if not old_id or not new_id or old_id == new_id:
        return name
    m = re.match(re.escape(old_id) + r"(?=$|[ _.\-])", name, re.I)
    return new_id + name[m.end():] if m else name


def files_for(files: list, folder_name: str) -> list:
    """Every file read off the card that sits in this song's pattern folder."""
    want = card_folder(folder_name).lower()
    if not want:
        return []
    out = []
    for f in files:
        parts = str(f.get("path", "")).replace("\\", "/").split("/")
        if len(parts) >= 2 and parts[-2].lower() == want and parts[0].upper() == "PATTERNS":
            out.append(f)
    return out


def plan_move(files: list, old_folder: str, new_folder: str, old_id: str = "", new_id: str = "") -> send.Plan:
    """The rename lines that move this song's patterns from one folder to the other on the card.

    `old_folder` / `new_folder` are the song's folder names as the app writes them (`studio.folder_name`);
    `old_id` / `new_id` are given only when the ID is changing too, in which case each file is renamed as
    well as moved.
    """
    plan = send.Plan(how="rename")
    old_c, new_c = card_folder(old_folder), card_folder(new_folder)
    if not old_c or not new_c or old_c.lower() == new_c.lower():
        return plan
    for f in files_for(files, old_folder):
        rel = str(f["path"]).replace("\\", "/")
        parts = rel.split("/")
        name = _renamed(parts[-1], old_id, new_id)
        parts[-2], parts[-1] = new_c, name
        to = "/".join(parts)
        if to == rel:
            continue
        plan.lines.append(send.Line("rename", f.get("pid", "") or os.path.splitext(parts[-1])[0],
                                    os.path.splitext(parts[-1])[0], to, old=rel,
                                    hash=f.get("hash", ""), note=f.get("problem", "")))
    plan.lines.sort(key=lambda ln: ln.path)
    return plan


# ------------------------------------------------------------------ the song file itself (1.65)
# Nigel, 17 Dec 2026: *The song is not being renamed on the deluge*, and then the rule for what it should be
# called: *the file name on the deluge should contain the song id and as much as the song name as will fit. For
# example, ER01 Iridium* - with no practical limit (the card allows 255 characters and the Deluge scrolls), and
# for every song, not only one being renamed.
#
# So a song's file in SONGS is `<ID><version letters> <name>.XML`: `ER01 Iridium.XML`, and `ER01A Iridium.XML`
# for the Deluge's own next-version letter, which is kept because it is the only thing telling two saves apart.
# Anything else after the ID - an old name, a sketch's working title - is replaced, because the card is where
# the song's name lives and the Deluge's list is where he reads it.

_FILE_ID = re.compile(r"^([A-Z]{2}\d{2,3})([A-Z]{0,2})(?=$|[ _.\-])", re.I)
MAX_STEM = 200                                # well inside FatFs' 255-character long names, with ".XML"


def deluge_song_name(name: str, sid: str, song_name: str) -> str:
    """What a song file in SONGS should be called. 'ZZ03.XML' for ER01 "Iridium" -> 'ER01 Iridium.XML';
    'ZZ03A.XML' -> 'ER01A Iridium.XML'; a file with no song ID at the start comes back unchanged."""
    stem, ext = os.path.splitext(name)
    m = _FILE_ID.match(stem)
    if not m or not sid:
        return name
    title = send.safe(re.sub(r"\s+", " ", song_name or "")).strip()
    new = sid.upper() + m.group(2).upper() + (f" {title}" if title else "")
    return new[:MAX_STEM].rstrip(" .") + (ext or ".XML")


def of_song(name: str, sid: str) -> bool:
    """Is this SONGS file one of this song's? The ID at the start, up to two version letters, then the end
    or a separator - so ZZ031 is never ZZ03's."""
    m = _FILE_ID.match(os.path.splitext(name)[0])
    return bool(m and sid) and m.group(1).upper() == sid.upper()


def plan_song_files(target, names: list, old_id: str, new_id: str, song_name: str) -> list:
    """The rename lines that give this song's files in SONGS their right names, under the new ID if it is
    changing. Each line carries the file's own hash, read now, so Undo can tell the file it moved from one the
    Deluge has saved since. A name already taken by ANOTHER file is planned all the same: the move refuses it,
    the line fails, and the caller changes nothing on Drive - never one song written over another."""
    lines = []
    sid = new_id or old_id
    for n in names:
        if not of_song(n, old_id):
            continue
        new = deluge_song_name(n, sid, song_name)
        if new == n:
            continue
        rel, to = f"{send.SONGS}/{n}", f"{send.SONGS}/{new}"
        lines.append(send.Line("rename", sid, f"song {os.path.splitext(n)[0]}", to, old=rel,
                               hash=send.file_hash(target.read(rel)), note=f"the Deluge song file becomes {new}"))
    return lines


# ------------------------------------------------------------------ catching up (1.65)
def id_changes(history: list[str]) -> dict:
    """{old ID: the ID it is now}, from Studio's history.txt lines (newest first, as `Studio.history` gives
    them). Followed through, so ZZ03 -> ER01 -> EI01 gives ZZ03: EI01."""
    step = {}
    for line in reversed(history):           # oldest first, so a later change wins
        parts = line.split("\t")
        if len(parts) >= 3 and parts[1] == "change genre":
            m = re.match(r"\s*(\S+)\s*->\s*(\S+)", parts[2])
            if m:
                step[m.group(1).upper()] = m.group(2).upper()
    out = {}
    for old in step:
        cur, seen = old, set()
        while cur in step and cur not in seen:
            seen.add(cur)
            cur = step[cur]
        out[old] = cur
    return out


def catch_up(names: list, history: list[str], cards: dict) -> list:
    """[(file, new file, why)] for every song file on the Deluge that is not yet `<ID> <name>`. `cards` is
    {song ID: its current name} for every song with a card.

    A file whose ID has a card is that song's, whatever the history says. A file whose ID has NO card follows
    the history to the ID it became, and only if THAT has a card. Nothing is planned onto a name already on the
    card, and two files never get the same new name, so nothing is ever written over."""
    from sm import song as S
    ids = id_changes(history)
    taken = {n.lower() for n in names}
    out = []
    for n in sorted(names):
        sid = S.id_in(os.path.splitext(n)[0])
        if not sid:
            continue
        target, why = sid, "named after the song"
        if sid not in cards:
            target = ids.get(sid, "")
            why = f"{sid} became {target}"
        if target not in cards:
            continue
        new = deluge_song_name(n, target, cards[target])
        if new != n and new.lower() not in taken:
            out.append((n, new, why))
            taken.add(new.lower())
            taken.discard(n.lower())
    return out
