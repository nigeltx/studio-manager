"""Renaming the MPC's drum programs to their IDs (1.36, step 4 of the plan).

`Kit-SFM 808 Classy 124.xtd` becomes `KEMP001 SFM 808 Classy 124.xtd`. **This is the one operation in the
MPC side that touches the card's own layout** — everything before it either patched a pad map inside a file
or wrote bookkeeping on Drive — so it gets a plan you read first, a journal, and an undo of its own.

**A `.xtd` is a file AND a folder.** The MPC 3 track format keeps a program's audio in
`<program name>_[TrackData]` beside it, so the two are bound by name: rename one without the other and the
kit loads silent. That is bench check 39, learned when two clones played nothing. All 400 of Nigel's `.xtd`
kits have the folder; the other 53 are `.xpm` and are a file alone.

**The folder goes first, and a failed file rename puts it back.** If the folder cannot be renamed nothing
has been touched; if it is renamed and the file then fails, the folder is returned to its old name before
anything else is attempted. So a kit is either fully renamed or untouched, never half.

**Revert does not undo a rename.** `mpcrecord.revert` restores a program's CONTENTS from the kept original;
it knows nothing about what the file is called. Hence `undo()` here, reading the journal.

**1.42: the name INSIDE the program is renamed too.** The MPC's track list shows a drum program's own
`name` field, not its file name, so after 1.36 renamed 453 files Nigel's MPC still showed Akai's names
(*the track name for the kit shows the old name, not the new one*, 9 Dec 2026). He chose to **match the
file name**, which is what the instrument itself writes when it saves a program (bench check 40:
`ZZ99 Bench Kit.xpm` carries `"name": "ZZ99 Bench Kit"`). So a kit has two things that can be out of
date and either can need doing alone — **every kit renamed before 1.42 needs only the name inside**,
which is why `plan()` now reads each program rather than skipping a file that already carries its ID.

**The name goes first, and a failed rename puts it back.** `set_program_name` reads its write back off the
disk and is exactly reversible, so it is the safest of the three steps to undo; the file rename is the one
that can fail on a locked card. Done the other way round, a failed rename would leave the name inside
saying the NEW file name while the file kept its old one — a mismatch in the direction the whole step
exists to remove. Writing the name changes the file's bytes, so `written_sha1` is updated with it, or all
453 kits would read as `rewritten` (something else saved the file) for ever after.

What is deliberately not done: Akai's per-pack `.cache-mpc3.json` is left alone — it goes stale and the MPC
rebuilds it. And nothing re-points a project, because an MPC project embeds the whole program under
`tracks[].program`; there are zero `.xtd`/`.xpm` path references across all eight of Nigel's.
"""
from __future__ import annotations

import json
import os
import time

from sm import marker
from sm.kits.library import mpcids as I, mpcnorm as N

FILE = "mpc-renames.json"
DATA = "_[TrackData]"


class Row:
    """One kit's rename: where it is, what it would be called, and why not when it can't."""

    __slots__ = ("key", "name", "pack", "kid", "path", "new_name", "dir_from", "dir_to", "problem",
                 "name_from", "name_to")

    def __init__(self, key, name, pack, kid, path="", new_name="", dir_from="", dir_to="", problem="",
                 name_from="", name_to=""):
        self.key, self.name, self.pack, self.kid = key, name, pack, kid
        self.path, self.new_name = path, new_name
        self.dir_from, self.dir_to, self.problem = dir_from, dir_to, problem
        self.name_from, self.name_to = name_from, name_to

    @property
    def ok(self) -> bool:
        return not self.problem

    @property
    def renaming(self) -> bool:
        """Whether the FILE is being renamed. A kit renamed before 1.42 needs only its name inside."""
        return bool(self.new_name) and self.new_name != self.name

    @property
    def new_path(self) -> str:
        if not self.path:
            return ""
        return os.path.join(os.path.dirname(self.path), self.new_name) if self.renaming else self.path

    @property
    def new_key(self) -> str:
        return self.key.rpartition("/")[0] + "/" + self.new_name if self.renaming else self.key

    @property
    def does(self) -> str:
        """What this row would do, for the plan's last column."""
        if self.problem:
            return self.problem
        bits = []
        if self.renaming:
            bits.append("the file" + (" + its folder" if self.dir_from else ""))
        if self.name_to:
            bits.append("the name inside")
        return " and ".join(bits)


def journal_path(kits_root: str) -> str:
    return os.path.join(kits_root, marker.NAME, FILE)


def plan(entries: dict, on_card: dict, seps: dict | None = None, progress=None) -> list:
    """What a rename pass would do. Reads only.

    `entries` is `mpcrecord.Record.entries`; `on_card` is `mpcnorm.program_keys(root)`. A kit with no ID is
    left out entirely — that is how `Multi-F9 Neptune Kick` and anything with no genre stay untouched.

    This OPENS every program it finds on the card, to read the name inside it, so it belongs on a job with
    a progress bar — it is the read phase, not the look (1.40's distinction, and 1.34.2's freeze).
    """
    rows, seen = [], 0
    want = [(k, e) for k, e in sorted((entries or {}).items()) if e.get("id")]
    for key, entry in want:
        seen += 1
        if progress:
            progress(seen, len(want))
        kid = entry["id"]
        name = entry.get("name") or key.rpartition("/")[2]
        pack = entry.get("pack") or key.rpartition("/")[0]
        sep = (seps or {}).get(key.rpartition("/")[0]) or "-"
        new_name = I.card_name(kid, name, sep)
        row = Row(key, name, pack, kid, new_name=new_name)
        path = on_card.get(key)
        if not path:
            if row.renaming:
                row.problem = "not on this card"
                rows.append(row)
            continue                                      # nothing can be said about the name inside
        row.path = path
        # The name inside, which is its own piece of work: a kit renamed before 1.42 has the right file
        # name and Akai's name inside it.
        want_inside = os.path.splitext(new_name)[0]
        try:
            row.name_from = N.program_name(path)
        except (N.Unreadable, OSError) as e:
            row.problem = f"its name inside could not be read: {e}"
            rows.append(row)
            continue
        if row.name_from != want_inside:
            row.name_to = want_inside
        if not row.renaming and not row.name_to:
            continue                                      # file and name inside are both already right
        if row.renaming:
            if os.path.exists(row.new_path):
                row.problem = f"{new_name} is already there"
                rows.append(row)
                continue
            stem, ext = os.path.splitext(name)
            if ext.lower() == N.XTD:
                row.dir_from = os.path.join(os.path.dirname(path), stem + DATA)
                row.dir_to = os.path.join(os.path.dirname(path), want_inside + DATA)
                if not os.path.isdir(row.dir_from):
                    # Refuse rather than rename the file alone: the audio is bound to the folder's name, so
                    # a file renamed without it is a kit that loads silent (bench check 39).
                    row.problem = "its _[TrackData] folder is missing"
                elif os.path.exists(row.dir_to):
                    row.problem = f"{os.path.basename(row.dir_to)} is already there"
        rows.append(row)
    return rows


def run(rows: list, record, kits_root: str) -> dict:
    """Do the renames, re-key the record and write the journal. -> {done, failed:[(name, why)]}.

    Folder first, then the file, and the folder is put back if the file rename fails — so a kit is either
    fully renamed or untouched.
    """
    done, failed, steps = 0, [], []
    retire = []
    for row in rows:
        if not row.ok:
            continue
        # 1. The name inside. First because it is the one step that reads its own write back and is exactly
        #    reversible, so it is the cheapest to take back if the rename then fails.
        try:
            if row.name_to:
                N.set_program_name(row.path, row.name_to)
        except (N.Unreadable, OSError) as e:
            failed.append((row.name, f"its name inside could not be set: {e}"))
            continue
        # 2. The folder, then 3. the file — and both come back if either fails, along with the name.
        moved_dir = False
        try:
            if row.renaming:
                if row.dir_from:
                    os.rename(row.dir_from, row.dir_to)
                    moved_dir = True
                os.rename(row.path, row.new_path)
        except OSError as e:
            why = str(e)
            if moved_dir:
                try:
                    os.rename(row.dir_to, row.dir_from)         # leave nothing half-renamed
                except OSError:
                    why += f" — and its folder is now {os.path.basename(row.dir_to)}"
            if row.name_to:
                try:
                    N.set_program_name(row.path, row.name_from)
                except (N.Unreadable, OSError):
                    why += f' — and its name inside now says "{row.name_to}"'
            failed.append((row.name, why))
            continue
        final = row.new_path if row.renaming else row.path
        entry = record.entries.pop(row.key, None)
        if entry is not None:
            entry["name"] = os.path.basename(final)
            if row.name_to and entry.get("written_sha1"):
                # Writing the name changed the file, so the fingerprint that says "this is how we left it"
                # has to move with it, or `state_of` reports every renamed kit as `rewritten` for ever.
                entry["written_sha1"] = N.sha1(final)
            record.entries[row.new_key] = entry
            if row.new_key != row.key:
                retire.append(row.key)
        steps.append({"key_from": row.key, "key_to": row.new_key,
                      "file_from": row.path, "file_to": final,
                      "dir_from": row.dir_from, "dir_to": row.dir_to,
                      "name_from": row.name_from if row.name_to else "",
                      "name_to": row.name_to})
        done += 1
    if steps:
        record.save(drop=retire)
        _write(kits_root, {"when": time.strftime("%Y-%m-%d %H:%M"), "steps": steps})
    return {"done": done, "failed": failed}


def runs(kits_root: str) -> list:
    """Every rename pass, newest first."""
    try:
        with open(journal_path(kits_root), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    return [r for r in (data.get("runs") or []) if isinstance(r, dict)]


def _write(kits_root: str, run_record: dict):
    got = runs(kits_root)
    got.insert(0, run_record)
    p = journal_path(kits_root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"format": "studio-manager-mpc-renames", "runs": got[:50]}, fh, indent=1)
    os.replace(tmp, p)


def undo(kits_root: str, record) -> dict:
    """Put the newest run back. -> {done, failed:[(name, why)]}.

    Never writes over something that is there again — the newer file wins, the same rule
    `sm/deletion.py`'s Undo keeps.
    """
    got = runs(kits_root)
    if not got:
        return {"done": 0, "failed": []}
    done, failed, retire = 0, [], []
    for step in reversed(got[0].get("steps") or []):
        back, now = step["file_from"], step["file_to"]
        renamed = back != now
        if not os.path.exists(now):
            failed.append((os.path.basename(now), "not there any more"))
            continue
        if renamed and os.path.exists(back):
            failed.append((os.path.basename(back), "something is there under the old name"))
            continue
        try:
            if renamed:
                os.rename(now, back)
                if step.get("dir_to") and os.path.isdir(step["dir_to"]):
                    os.rename(step["dir_to"], step["dir_from"])
            if step.get("name_to"):
                N.set_program_name(back, step["name_from"])
        except (OSError, N.Unreadable) as e:
            failed.append((os.path.basename(now), str(e)))
            continue
        entry = record.entries.pop(step["key_to"], None)
        if entry is not None:
            entry["name"] = os.path.basename(back)
            if step.get("name_to") and entry.get("written_sha1"):
                entry["written_sha1"] = N.sha1(back)
            record.entries[step["key_from"]] = entry
            if step["key_to"] != step["key_from"]:
                retire.append(step["key_to"])
        done += 1
    if done:
        record.save(drop=retire)
        rest = got[1:]
        p = journal_path(kits_root)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"format": "studio-manager-mpc-renames", "runs": rest}, fh, indent=1)
        os.replace(tmp, p)
    return {"done": done, "failed": failed}
