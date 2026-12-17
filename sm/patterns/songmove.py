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
# Nigel, 17 Dec 2026: *The song is not being renamed on the deluge*. From 1.54 a rename and a genre change moved
# the song's PATTERNS on the card and left its SONG file alone, so a sketch that became ER01 was still ZZ03.XML
# on the Deluge, Read Deluge matched it to no card, and the song looked as if it had never come in at all.
#
# A Deluge song file is named by whoever saved it: `ZZ03.XML`, `ZZ03A.XML` (the Deluge's own next-version
# letter), or `PT02 Fractal Dawn.XML`. So the ID is matched at the start with up to two letters after it, the
# way `song.id_in` reads it, and the NAME is only touched when the file actually carries the old name — a file
# called `PT04.XML` has no name in it to change.

_AFTER_ID = r"(?=[A-Z]{0,2}(?:$|[ _.\-]))"
_ID_PART = re.compile(r"^([A-Z]{2}\d{2,}[A-Z]{0,2})([ _\-]+)(.+)$", re.I)


def _same_name(a: str, b: str) -> bool:
    norm = lambda x: re.sub(r"[\s_]+", " ", str(x or "")).strip().lower()
    return bool(norm(a)) and norm(a) == norm(b)


def song_file_renamed(name: str, old_id: str = "", new_id: str = "", old_name: str = "", new_name: str = "") -> str:
    """What a song file in SONGS becomes. `name` comes back unchanged when it is not this song's or has nothing
    in it to change. 'ZZ03.XML' -> 'ER01.XML', 'ZZ03A.XML' -> 'ER01A.XML', 'ZZ031.XML' (another song) untouched;
    'PT02 Ember Gate.XML' -> 'PT02 Night Garden.XML' on a name change, 'PT02.XML' untouched."""
    stem, ext = os.path.splitext(name)
    out = stem
    if old_id and new_id and old_id.upper() != new_id.upper():
        m = re.match(re.escape(old_id) + _AFTER_ID, out, re.I)
        if not m:
            return name                       # not this song's file at all
        out = new_id + out[m.end():]
    if old_name and new_name and not _same_name(old_name, new_name):
        m = _ID_PART.match(out)
        if m and _same_name(m.group(3), old_name):
            out = m.group(1) + m.group(2) + send.safe(new_name)
    return out + ext if out != stem else name


def of_song(name: str, sid: str) -> bool:
    """Is this SONGS file one of this song's? The ID at the start, up to two version letters, then the end
    or a separator."""
    return bool(sid) and bool(re.match(re.escape(sid) + _AFTER_ID, os.path.splitext(name)[0], re.I))


def plan_song_files(target, names: list, old_id: str, new_id: str = "", old_name: str = "",
                    new_name: str = "") -> list:
    """The rename lines for this song's files in SONGS. Each line carries the file's own hash, read now, so
    Undo can tell the file it moved from one the Deluge has saved since. A name already taken is planned all
    the same: `CardTarget.move` / `UsbTarget.move` refuse it, the line fails, and the caller changes nothing
    on Drive — never a second song written over the first."""
    lines = []
    for n in names:
        if not of_song(n, old_id):
            continue
        new = song_file_renamed(n, old_id, new_id, old_name, new_name)
        if new == n:
            continue
        rel, to = f"{send.SONGS}/{n}", f"{send.SONGS}/{new}"
        lines.append(send.Line("rename", new_id or old_id, f"song {os.path.splitext(n)[0]}", to, old=rel,
                               hash=send.file_hash(target.read(rel)),
                               note=f"the Deluge song file becomes {new}"))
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


def old_names(history: list[str]) -> dict:
    """{song ID: [every name it has had]}, from the 'rename song' lines. The ID in such a line is the ID at
    the time, so an ID that has changed since is followed by the caller."""
    out = {}
    for line in reversed(history):
        parts = line.split("\t")
        if len(parts) >= 3 and parts[1] == "rename song":
            m = re.match(r"\s*(\S+):\s*[“\"](.*?)[”\"]\s*->", parts[2])
            if m:
                out.setdefault(m.group(1).upper(), []).append(m.group(2))
    return out


def catch_up(names: list, history: list[str], cards: dict) -> list:
    """[(file, new file, why)] for the song files on the Deluge that still carry an ID or a name the app has
    since changed. `cards` is {song ID: its current name} for every song with a card.

    Only a file whose ID has NO card of its own is moved, and only to an ID that HAS one: a ZZ03.XML beside a
    live ZZ03 card is that song's, whatever the history says. Nothing is planned onto a name already on the
    card, so a second file is never written over a first."""
    ids = id_changes(history)
    renamed = old_names(history)
    taken = {n.lower() for n in names}
    from sm import song as S
    out = []
    for n in names:
        sid = S.id_in(os.path.splitext(n)[0])
        if not sid:
            continue
        new, why = n, []
        target = sid
        if sid not in cards and ids.get(sid) in cards:
            target = ids[sid]
            new = song_file_renamed(new, sid, target)
            why.append(f"{sid} became {target}")
        if target in cards:
            was = renamed.get(target, []) + [o for old, now in ids.items() if now == target
                                            for o in renamed.get(old, [])]
            for old in was:
                cand = song_file_renamed(new, "", "", old, cards[target])
                if cand != new:
                    new = cand
                    why.append(f"renamed “{cards[target]}”")
                    break
        if new != n and new.lower() not in taken:
            out.append((n, new, "; ".join(why)))
            taken.add(new.lower())
    return out
