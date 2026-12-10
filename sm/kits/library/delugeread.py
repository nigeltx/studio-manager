"""Reading the Deluge's saved kits and filing them into the library (1.25).

Nigel, 3 Dec 2026: *i'm going to be doing a lot of kit programming on the deluge. As a result, I need the
ability to read kits from the deluge and have them added to the kit library under a songs category because they
will all be song-specific.* He chose: saved kit files only (not the kits inside a song), named by song ID so the
app files them itself, and a DRUMS-2 check that names what is off and changes nothing.

Read-only from the Deluge's side. `delugekit` knows the file format; this module knows how to get the files and
where they go.

Two things worth knowing before changing anything here:

* **The raw file is always kept**, in the kit's `Read` folder with a `reads.json` beside it, exactly as Get from
  the raw XML is kept beside it. That is what makes a wrong guess cheap: if a row is read badly, the file it was
  read from is still on Drive and the parse can be fixed without going back to the Deluge.
* **A kit is only filed when its name is a song ID.** Anything else is listed with the reason and left alone —
  the Deluge's card holds forty-odd factory kits, and sweeping those into the library would be worse than
  useless.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time

from sm import song as _song
from . import delugekit as dk
from . import ids as kids
from . import kits as K
from . import layout as L

log = logging.getLogger("sm.kits.deluge")

TOP = dk.CARD_DIR                 # "KITS"
# A kit named after a song: PG04, or PG04B when a song has more than one on the Deluge. The same shape the
# patches library uses for a song's sounds (studio.py: "PG04, or PG04A, PG04B … when a song has more than one").
SONG_RX = re.compile(r"^([A-Z]{2}\d{2,3})([A-Z]?)$")


def song_of(name: str) -> str:
    """'PG04B' -> 'PG04'. '' when the name isn't a song's."""
    m = SONG_RX.match((name or "").strip().upper())
    return m.group(1) if m else ""


def song_ids(songs):
    """The Studio's song list, however it arrives — ['PG04'] or [('PG04', 'Joy')] — as a set of IDs, or None.

    One place does this now: the hooks hand over (id, label) pairs and three callers wanted the ids, which
    is the sort of thing that works until one of them forgets and compares a name against "('PG04', …)"."""
    if songs is None:
        return None
    return {str(s[0] if isinstance(s, (tuple, list)) else s).strip().upper() for s in songs}


# ---------------------------------------------------------------- what a read found
class Found:
    """One kit file on the card, read."""

    def __init__(self, path: str, size: int = 0, mtime: float = 0.0, data: bytes = b"", fetched: bool = True):
        self.path = path                      # "KITS/PG04.XML", as the card spells it
        self.size, self.mtime, self.data = size, mtime, data
        self.name = dk.name_of(path)
        self.rows: list = []
        self.verdict = None
        self.problem = ""
        self.song = song_of(self.name)
        self.skip = ""                        # why it is not being filed, when it isn't
        # fetched=False: listed but deliberately never transferred, because its name isn't a song's and it was
        # never going to be filed (1.28.1). It must not look like a file that couldn't be read, so nothing is
        # parsed and `problem` stays empty — plan() gives it its reason from the name alone.
        self.fetched = fetched
        if not fetched:
            return
        try:
            self.rows = dk.read_xml(data)
            self.verdict = dk.check(self.rows)
        except ValueError as e:
            self.problem = str(e)

    @property
    def kit_rows(self) -> int:
        return len(self.rows)

    @property
    def state(self) -> str:
        """'problem' | 'skipped' | 'ready' — what the plan line shows."""
        if self.problem:
            return "problem"
        return "skipped" if self.skip else "ready"

    @property
    def why(self) -> str:
        """One line for the plan: what will happen to this file, or why nothing will."""
        if self.problem:
            return f"can't be read: {self.problem}"
        if self.skip:
            return self.skip
        n = self.kit_rows
        return f"{n} row{'' if n == 1 else 's'} → song {self.song}" + (
            f" — {self.verdict.summary}" if self.verdict else "")


def plan(found: list, songs=None) -> list:
    """Decide what happens to each file. `songs` is the song IDs the Studio knows; when it is given, a kit whose
    name points at a song that doesn't exist is skipped rather than quietly making a folder for it.

    Nothing is written here — the plan is shown first, the way every other write in this app is."""
    known = song_ids(songs)
    for f in found:
        if f.problem:
            continue
        if not f.song:
            f.skip = "not named after a song, so it stays on the Deluge"
        elif known is not None and f.song not in known:
            f.skip = f"its name says song {f.song}, which this Studio hasn't got"
        else:
            f.skip = ""
    return found


# ---------------------------------------------------------------- getting them off the Deluge
def wanted(name: str, songs=None) -> str:
    """"" when this file is worth transferring, else the reason it isn't (1.28.1).

    Whether a kit can be filed is decided by its NAME — plan() does it with song_of and the Studio's song
    list — so the answer is known before a byte moves. Nigel's card holds 22 kit files and 2 of them are
    named after songs; reading the other 20 over SysEx took about fifteen seconds and ended with them
    listed and left alone. The reasons here are the ones plan() would have given, so a line reads the same
    whether the file was fetched or not."""
    song = song_of(dk.name_of(name))
    if not song:
        return "not named after a song, so it stays on the Deluge"
    known = song_ids(songs)
    if known is not None and song not in known:
        return f"its name says song {song}, which this Studio hasn't got"
    return ""


def read_card(root: str, progress=None, songs=None) -> list:
    """Every saved kit on a card in a reader."""
    base = os.path.join(root, TOP)
    if not os.path.isdir(base):
        return []
    names = sorted(n for n in os.listdir(base) if n.lower().endswith(".xml"))
    out = []
    for i, n in enumerate(names):
        full = os.path.join(base, n)
        if progress:
            progress(i, len(names), n)
        try:
            st = os.stat(full)
            why = wanted(n, songs)
            if why:
                f_ = Found(f"{TOP}/{n}", st.st_size, st.st_mtime, fetched=False)
                f_.skip = why
                out.append(f_)
                continue
            with open(full, "rb") as f:
                out.append(Found(f"{TOP}/{n}", st.st_size, st.st_mtime, f.read()))
        except OSError as e:
            f_ = Found(f"{TOP}/{n}")
            f_.problem = str(e)
            out.append(f_)
    return out


def read_usb(progress=None, link=None, songs=None) -> list:
    """Every saved kit over USB, through the Community Firmware's file commands — the same route the patterns
    section reads PATTERNS by (sm/usb/link.py). The link is left open when one was passed in."""
    from sm.usb.link import connect, fat_time
    own = link is None
    link = link or connect()
    try:
        try:
            items = link.listdir("/" + TOP)
        except FileNotFoundError:
            return []
        files = []
        for it in items:
            name = it.get("name", "")
            if name in (".", "..") or it.get("attr", 0) & 0x10:
                continue
            if name.lower().endswith(".xml"):
                files.append((name, int(it.get("size", 0)),
                              fat_time(it.get("date", 0), it.get("time", 0))))
        out = []
        todo = [(n, s, m) for n, s, m in sorted(files) if not wanted(n, songs)]
        skipped = 0
        for n, s, m in sorted(files):
            why = wanted(n, songs)
            if why:
                f_ = Found(f"{TOP}/{n}", s, m, fetched=False)
                f_.skip = why
                out.append(f_)
                skipped += 1
        if skipped:
            log.info("%d of %d kit files are not named after a song; listing them without reading them",
                     skipped, len(files))
        for i, (name, size, mtime) in enumerate(todo):
            if progress:
                progress(i, len(todo), name)
            try:
                data = link.read(f"/{TOP}/{name}")
            except (OSError, ValueError) as e:
                f_ = Found(f"{TOP}/{name}", size, mtime)
                f_.problem = str(e)
                out.append(f_)
                continue
            out.append(Found(f"{TOP}/{name}", size, mtime, data))
        out.sort(key=lambda f: f.path.lower())
        return out
    finally:
        if own:
            link.close_link()


def read(source: str, progress=None, songs=None) -> tuple:
    """source 'usb' or a card's drive / folder. -> (found, how it was read).

    songs: the song IDs this Studio knows. Given, a kit that could never be filed is listed from its name
    and never transferred (see wanted)."""
    if source == "usb":
        return read_usb(progress, songs=songs), "over USB"
    return read_card(source, progress, songs=songs), f"from the card in {source}"


# ---------------------------------------------------------------- filing one into the library
def keep_read(folder: str, f: Found, when=None) -> str:
    """Put the raw file in the kit's Read folder and note it in reads.json. Nothing is ever overwritten: each
    read is stamped with its own time. -> the Read folder."""
    stamp = time.strftime("%Y-%m-%d %H%M%S", time.localtime(when))
    out = os.path.join(folder, "Read")
    os.makedirs(out, exist_ok=True)
    raw = f"{stamp} {f.name}.XML"
    with open(os.path.join(out, raw), "wb") as fh:
        fh.write(f.data)
    log_path = os.path.join(out, "reads.json")
    try:
        with open(log_path, encoding="utf-8") as fh:
            entries = json.load(fh)
        entries = entries if isinstance(entries, list) else []
    except (OSError, ValueError):
        entries = []
    entries.append({"when": stamp, "file": f.path, "kept": raw, "size": f.size,
                    "rows": f.kit_rows, "standard": f.verdict.standard if f.verdict else "",
                    "matches": bool(f.verdict and f.verdict.ok)})
    tmp = log_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(entries, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, log_path)
    return out


def kit_of(f: Found, genre: str = "") -> K.Kit:
    """A library Kit for what was read. A Deluge kit has no slot, so its label is just its name."""
    kit = K.Kit(slot="", name=f.name, genre=genre, tracks=[])
    kit.synth = dk.SYNTH
    kit.rows = list(f.rows)
    kit.kind, kit.who = "songs", f.song
    return kit


def keep(f: Found, root: str, genre: str = "", when=None) -> K.Kit:
    """File one kit into Kits\\Deluge\\Songs\\<song ID>\\<name>\\ — its kit.json, and the raw file it was read
    from in Read. -> the Kit, carrying its new ID.

    This is the one place the Kits section writes into a Songs folder, which `layout.ADDED_TO` does not cover
    because that names the *sources* the app adds to. A song's own kits are not a source.
    """
    if f.problem or f.skip:
        raise ValueError(f.skip or f.problem)
    kit = kit_of(f, genre)
    # An ID belongs to the kit, not to the reading of it. Nigel will read the same kit many times as he works
    # on it, so a kit.json already in the folder lends its ID back rather than a second one being handed out —
    # which is what the first version did, giving PGDL001 then PGDL002 for one kit.
    kit.kid = id_already_there(root, kit, f.song)
    folder = K.save(kit, root, kind="songs", who=f.song)
    keep_read(folder, f, when)
    return kit


def id_already_there(root: str, kit: K.Kit, song: str) -> str:
    """The ID in the kit.json this read would land on, or '' when there isn't one yet."""
    path = os.path.join(K.folder_for(root, kit, "songs", song), "kit.json")
    try:
        with open(path, encoding="utf-8") as fh:
            was = json.load(fh)
    except (OSError, ValueError):
        return ""
    kid = str(was.get("id", "")).strip().upper()
    return kid if kids.is_id(kid) else ""


def keep_all(found: list, root: str, genre_for=None, when=None) -> tuple:
    """File every ready kit. -> (the Kits filed, [(name, what went wrong)]).

    One kit failing does not stop the rest: a read is worth keeping even when part of it cannot be filed."""
    done, failed = [], []
    for f in found:
        if f.problem or f.skip:
            continue
        try:
            done.append(keep(f, root, (genre_for(f.song) if genre_for else "") or "", when))
        except (OSError, ValueError) as e:
            log.warning("Couldn't file the kit %s: %s", f.name, e)
            failed.append((f.name, str(e)))
    return done, failed


def genre_from_song(sid: str) -> str:
    """The genre a song ID says, as a kit's `genre` field wants it ('psy chill'). '' when the code is unknown."""
    from sm import genres as _g
    try:
        code = _song.split_id(sid)[0] if hasattr(_song, "split_id") else (sid or "")[:2]
    except (ValueError, TypeError):
        code = (sid or "")[:2]
    return _g.GENRES.get((code or "").upper(), "").lower()


def ids_in(root: str) -> dict:
    """What IDs the Deluge kits in this library already carry, for the plan to show."""
    reg = kids.Registry(root)
    return {k: v for k, v in reg.ids.items() if kids.synth_of(v) == dk.SYNTH}


def songs_with_kits(root: str) -> list:
    """The song folders under Kits\\Deluge\\Songs, so the section can show what is already there."""
    base = L.songs_dir(root, dk.SYNTH)
    if not os.path.isdir(base):
        return []
    return sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)) and not d.startswith("_"))
