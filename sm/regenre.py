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
from sm import songcopies
from sm import song as S

log = logging.getLogger("sm.regenre")

# the libraries that keep a folder per song, and where their Songs folder is under the Studio folder
COPY_DIRS = songcopies.COPY_DIRS      # 1.30: one definition, in sm/songcopies.py
SYNTHS = songcopies.SYNTHS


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
    presets: list = field(default_factory=list)    # [(file name, old name, new name)] Iridium presets renamed inside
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
        if self.presets:
            bits.append(f"{len(self.presets)} Iridium preset{'s' if len(self.presets) != 1 else ''} "
                        f"renamed inside ({', '.join(f'{a} → {b}' for _, a, b in self.presets)}); Sync song presets "
                        "puts them on the Iridium")
        return "; ".join(bits) + "."


def _renamed(name: str, old: str, new: str) -> str:
    """'EL01 Ember Gate.WAV' -> 'HT01 Ember Gate.WAV'.

    The ID is matched whatever its case ('El01 2026-11-27.XML'), only at the start of the name, and with the
    letter a song's second and third sounds on one synth carry ('EL01A.syx' -> 'HT01A.syx'). What follows must
    end the name or separate from it, so 'EL012 something' — a different song — is left alone."""
    m = re.match(re.escape(old) + r"[A-Z]?(?=$|[ _.\-])", name, re.I)
    return new + name[m.end() - (1 if m.end() > len(old) else 0):] if m else name


def _copy_dirs(studio_root: str, sid: str) -> list:
    """Every library folder that holds this song's own copies. In sm/songcopies.py since 1.30, because this one
    looked for 'Patterns\\Songs\\PG04' when the folder is really 'Patterns\\Songs\\PG04 Ember Gate', so Change
    genre renamed nothing in any library."""
    return songcopies.copy_dirs(studio_root, sid)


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
        # The folder is named after the song, so it is renamed the way the files inside it are: 'EL01 Ember Gate'
        # becomes 'HT01 Ember Gate', and a bare 'EL01' becomes 'HT01'.
        base = os.path.dirname(d)
        p.copies.append((what, d, os.path.join(base, _renamed(os.path.basename(d), old, p.new_id))))
        inst = _renames_inside(what)
        if inst:
            p.presets = _iridium_presets(d, old, p.new_id, inst)
        theirs = songcopies.find_dir(base, p.new_id)
        if theirs is not None:
            p.problems.append(f"{what} already has a folder for {p.new_id} "
                              f"(“{os.path.basename(theirs)}”).")

    p.card_fields = ["id", "genre", "subgenre"]
    return p


def _new_name(name: str, old: str, new: str) -> str:
    """'ZZ06A' -> 'ER01A' when the preset's name is the song's ID (and its letter); anything else -> ''."""
    from sm.patches.library import songcopy
    if songcopy.song_of(name) != old.upper():
        return ""
    return new + name.strip()[len(old):].upper()


def _renames_inside(what: str):
    """The instrument whose song presets carry the song's ID inside the file, for a copy folder labelled
    'Patches (<its folder>)' - its description says (spec 33). None for any other folder."""
    from sm import instruments
    for i in instruments.with_role("presets"):
        if i.regenre_inside and what == f"Patches ({i.dir_name})":
            return i
    return None


def _iridium_presets(folder: str, old: str, new: str, inst=None) -> list:
    """1.68.1 (Nigel, 17 Dec 2026, of sketch songs): an Iridium preset's NAME is inside its file - it is what the
    Load page lists and what Sync song presets matches by - so the song's presets are renamed inside as well as
    on disk, or a sketch that became ER01 would go on showing as ZZ06 on the instrument."""
    from sm import instruments
    inst = inst or instruments.get("iridium")
    out = []
    for n in sorted(os.listdir(folder)):
        if not n.lower().endswith(inst.preset_ext.lower()):
            continue
        try:
            with open(os.path.join(folder, n), "rb") as f:
                name = inst.name_of(f.read())
        except Exception:                                 # noqa: BLE001 - one bad file is listed by Presets, not here
            continue
        to = _new_name(name, old, new)
        if to:
            out.append((n, name, to))
    return out


def _rename_iridium_presets(folder: str, p: Plan, inst=None) -> dict:
    """Rename them inside, in the folder that has just moved. -> {old hash: new hash} for the song card."""
    from sm import instruments
    from sm.patches.library.formats import sha
    inst = inst or instruments.get("iridium")
    moved = {}
    for n, name, to in p.presets:
        path = os.path.join(folder, _renamed(n, p.old_id, p.new_id))
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as f:
            data = f.read()
        new = inst.rename(data, to)                       # reads back, and changes nothing but the name
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(new)
        os.replace(tmp, path)
        moved[sha(data)] = sha(new)
        log.info("%s preset %s renamed %s inside", inst.label, name, to)
    return moved


def run(studio, p: Plan) -> Plan:
    """Carry the plan out. The song's own folder is renamed last, so a failure leaves it where it was."""
    if not p.ok:
        raise S.SongError("; ".join(p.problems))
    song = p.song

    hashes = {}
    for what, frm, to in p.copies:                        # the other libraries' copies of this song
        shutil.move(frm, to)
        for n in sorted(os.listdir(to)):
            new_n = _renamed(n, p.old_id, p.new_id)
            if new_n != n:
                os.replace(os.path.join(to, n), os.path.join(to, new_n))
        inst = _renames_inside(what)
        if inst and p.presets:
            hashes = _rename_iridium_presets(to, p, inst)
        log.info("%s: %s became %s", what, p.old_id, p.new_id)
    for line in song.sounds():                            # the card follows its renamed presets
        if line.get("hash") in hashes:
            line["hash"] = hashes[line["hash"]]
            line.pop("origin", None)                      # follow_ids gives it the new preset's ID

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
