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
