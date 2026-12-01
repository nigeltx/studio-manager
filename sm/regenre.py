"""Change a song's genre (1.15, Nigel 1 Dec 2026: "I need to change the genre of EL01 to HT01 (House Tech)").

A song's ID says its genre — PG04 is Psy › Goa, number 4 — so changing the genre means changing the ID, and the
ID is written into a lot of places: the song's folder name, its card's file name and the `id` inside it, every
file in the folder named after it (the song sheet, the Deluge reads, the recordings), the song copies each
library keeps under Songs\\<song>, and the number registry that stops an ID ever being handed out twice.

Doing that by hand is how things end up half-renamed, so it is one operation here, planned first and then
carried out:

    plan = regenre.plan(studio, song, "HT")     # what would change, and anything in the way
    regenre.run(studio, plan)                   # do it

`plan` touches nothing. It works out the new ID (the next free number in the new genre's series — never a
number that series has used before), lists every rename, and fills `problems` with anything that would stop it.
`run` refuses a plan that has problems, and does the folder last, so a failure part-way leaves the song where
it was rather than somewhere in between.

The old ID's number is not freed. EL01 becoming HT01 leaves EL01 used for ever, so nothing that still refers to
the old ID can quietly come to mean a different song.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
from dataclasses import dataclass, field

from sm import genres
from sm import song as S

log = logging.getLogger("sm.regenre")

# the libraries that keep a folder per song, and where their Songs folder is under the Studio folder
COPY_DIRS = (("Patterns", os.path.join("Patterns", "Songs")),
             ("Samples", os.path.join("Samples", "Songs")),
             ("Kits", os.path.join("Kits", "{synth}", "Songs")),
             ("Patches", os.path.join("Patches", "{synth}", "Songs")))
SYNTHS = ("Take 5", "Sub 37", "Syntakt", "Deluge")


@dataclass
class Plan:
    song: object
    old_id: str
    new_id: str
    code: str
    genre: str = ""
    folder_from: str = ""
    folder_to: str = ""
    files: list = field(default_factory=list)      # [(from, to)] inside the song's folder, relative
    copies: list = field(default_factory=list)     # [(what, from, to)] a library's song-copy folder
    card_fields: list = field(default_factory=list)  # the card fields that change, for the summary
    problems: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def summary(self) -> str:
        bits = [f"{self.old_id} becomes {self.new_id} ({self.genre})"]
        if self.folder_to:
            bits.append(f"the folder becomes “{os.path.basename(self.folder_to)}”")
        if self.files:
            bits.append(f"{len(self.files)} file{'s' if len(self.files) != 1 else ''} named after it are renamed")
        if self.copies:
            bits.append(f"{len(self.copies)} song-copy folder{'s' if len(self.copies) != 1 else ''} move")
        return "; ".join(bits) + "."


def _renamed(name: str, old: str, new: str) -> str:
    """'EL01 Elektron.WAV' -> 'HT01 Elektron.WAV'.

    The ID is matched whatever its case ('El01 2026-11-27.XML'), only at the start of the name, and with the
    letter a song's second and third sounds on one synth carry ('EL01A.syx' -> 'HT01A.syx'). What follows must
    end the name or separate from it, so 'EL012 something' — a different song — is left alone."""
    m = re.match(re.escape(old) + r"[A-Z]?(?=$|[ _.\-])", name, re.I)
    return new + name[m.end() - (1 if m.end() > len(old) else 0):] if m else name


def _copy_dirs(studio_root: str, sid: str) -> list:
    """Every library folder that holds this song's own copies, with what it is called."""
    out = []
    for what, pattern in COPY_DIRS:
        if "{synth}" in pattern:
            for synth in SYNTHS:
                d = os.path.join(studio_root, pattern.format(synth=synth), sid)
                if os.path.isdir(d):
                    out.append((f"{what} ({synth})", d))
        else:
            d = os.path.join(studio_root, pattern, sid)
            if os.path.isdir(d):
                out.append((what, d))
    return out


def plan(studio, song, code: str) -> Plan:
    """What changing this song to the genre `code` would do. Touches nothing."""
    code = (code or "").strip().upper()
    old = song.sid
    p = Plan(song=song, old_id=old, new_id="", code=code, genre=genres.label(code) or code)
    if code not in genres.GENRES:
        p.problems.append(f"{code} isn't one of your genres — add it in Settings › Genres… first.")
        return p
    old_code, _ = S.split_id(old)
    if old_code == code:
        p.problems.append(f"{old} is already {p.genre}.")
        return p
    p.new_id = studio.next_id(code)
    if studio.song(p.new_id):
        p.problems.append(f"{p.new_id} is already a song.")          # can't happen, but never overwrite one
        return p

    folder = song.folder or ""
    if not folder or not os.path.isdir(folder):
        p.problems.append("The song's folder isn't there.")
        return p
    p.folder_from = folder
    p.folder_to = os.path.join(os.path.dirname(folder), studio.folder_name(p.new_id, song.name))
    if os.path.exists(p.folder_to) and os.path.normcase(p.folder_to) != os.path.normcase(folder):
        p.problems.append(f"There is already a folder called “{os.path.basename(p.folder_to)}”.")
        return p

    card_name = os.path.basename(song.path or "")
    for here, _dirs, files in os.walk(folder):
        for n in files:
            if here == folder and n == card_name:
                continue                                  # the card is rewritten under its new name, not moved
            new_n = _renamed(n, old, p.new_id)
            if new_n != n:
                rel = os.path.relpath(os.path.join(here, n), folder)
                p.files.append((rel, os.path.join(os.path.dirname(rel), new_n)))
    p.files.sort()

    root = os.path.dirname(studio.songs_dir)
    for what, d in _copy_dirs(root, old):
        p.copies.append((what, d, os.path.join(os.path.dirname(d), p.new_id)))
    for what, _d, to in p.copies:
        if os.path.exists(to):
            p.problems.append(f"{what} already has a folder for {p.new_id}.")

    p.card_fields = ["id", "genre", "subgenre"]
    return p


def run(studio, p: Plan) -> Plan:
    """Carry the plan out. The song's own folder is renamed last, so a failure leaves it where it was."""
    if not p.ok:
        raise S.SongError("; ".join(p.problems))
    song = p.song

    for what, frm, to in p.copies:                        # the other libraries' copies of this song
        shutil.move(frm, to)
        for n in sorted(os.listdir(to)):
            new_n = _renamed(n, p.old_id, p.new_id)
            if new_n != n:
                os.replace(os.path.join(to, n), os.path.join(to, new_n))
        log.info("%s: %s became %s", what, p.old_id, p.new_id)

    for frm, to in p.files:                               # files in the song's folder named after it
        os.replace(os.path.join(p.folder_from, frm), os.path.join(p.folder_from, to))
    renamed = {os.path.basename(f): os.path.basename(t) for f, t in p.files}

    song.d["id"] = p.new_id                               # the card itself
    song.set_genre(p.code)
    if song.d.get("master"):
        song.d["master"] = renamed.get(song.d["master"], song.d["master"])
    for r in song.d.get("recordings") or []:
        if isinstance(r, dict) and r.get("file"):
            r["file"] = renamed.get(r["file"], r["file"])
    old_card = song.path
    song.path = os.path.join(p.folder_from, p.new_id + S.EXT)
    song.save()
    if old_card and os.path.isfile(old_card) and os.path.normcase(old_card) != os.path.normcase(song.path):
        os.remove(old_card)

    if os.path.normcase(p.folder_to) != os.path.normcase(p.folder_from):
        shutil.move(p.folder_from, p.folder_to)
        song.path = os.path.join(p.folder_to, p.new_id + S.EXT)

    studio.take_id(p.new_id)                              # the new number is used; the old one stays used too
    studio.folders.pop(p.old_id, None)
    studio.journal("change genre", f"{p.old_id} -> {p.new_id}", song.path)
    log.info("%s became %s (%s)", p.old_id, p.new_id, p.genre)
    return p
