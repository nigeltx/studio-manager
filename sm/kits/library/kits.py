"""The kit library (1.26: Deluge only).

A kit is a folder with a `kit.json` in it. The library is read from Drive each time rather than kept in a
database, because a kit.json is small and a second copy could fall out of step.

**The Syntakt side was removed in 1.26.** Nigel, 3 December 2026: *Remove the syntakt kits functionality and
data from app completely. Because you can't hear, they are not turning out as expected.* That is the honest
reason and it is worth keeping written down: a Syntakt kit was built by choosing machines and parameter values
from a table swept at the bench, and nothing in that loop could judge the result as a sound. Designing one was
guesswork dressed up as a recipe. What went with it: the thirteen generated genre kits and their guide PDFs,
`recipe.py`, `syntaktkits.py`, `demo.py`, Grab from the Syntakt, Send kit, Send demo, the Elektron SysEx
plumbing, the slot and bank scheme, and the Syntakt Kits drum-mapping standard. 1.46 took out what was left
of the instrument everywhere else in the app; the two things below stay, because they are what makes a file
left on Drive say so instead of being half-read.

What is left is the Deluge, where a kit is something Nigel programs himself on the instrument and the app only
reads (`delugekit.py`, `delugeread.py`). The app does not design kits any more, and that is the point.
"""
from __future__ import annotations

import json
import logging
import os
import re

from sm import genres as _genres

from . import ids as kids
from . import layout as L
from .delugekit import FORMAT, SCHEMA, SYNTH

log = logging.getLogger("sm.kits")


# ---------------------------------------------------------------- the kit
class Kit:
    """One kit in the library: its rows, where it came from, and the ID it keeps for ever.

    Plain class rather than a dataclass since 1.26 — it has no positional construction left to protect, and
    putting a field in the middle of a dataclass was what silently moved `folder` into `rows` in 1.25.
    """

    def __init__(self, name: str = "", genre: str = "", folder: str = "", rows=None, **extra):
        self.name = name
        self.genre = (genre or "").strip().lower()
        self.folder = folder or ""
        self.rows: list = list(rows or [])
        self.kid = str(extra.get("kid", ""))          # its kit ID, PGDL001 — written into its kit.json
        self.synth = str(extra.get("synth", "") or SYNTH)
        self.kind = str(extra.get("kind", ""))        # where it came from: factory | paid | free | user | ai | songs
        self.who = str(extra.get("who", ""))          # the pack, the AI, or the song
        self.problem = str(extra.get("problem", ""))

    def __repr__(self) -> str:
        return f"Kit({self.kid or '?'} {self.name!r} {self.kind}/{self.who} rows={len(self.rows)})"

    @property
    def label(self) -> str:
        """What the kit is called in the list, and what its folder is named."""
        return self.name

    @property
    def is_ai(self) -> bool:
        return self.kind == "ai"

    @property
    def source_label(self) -> str:
        """'Song PG04', 'User' — where the kit came from, for the list and the details."""
        if not self.kind:
            return ""
        if self.kind == "songs":
            return f"Song {self.who}" if self.who else "Song"
        base = L.TYPE_LABEL.get(self.kind, self.kind.title())
        return f"{base} › {self.who}" if self.who else base

    @property
    def song(self) -> str:
        """The song ID this kit belongs to, or '' when it is not a song's."""
        return self.who if self.kind == "songs" else ""

    @property
    def code(self) -> str:
        """The genre's two letters, or '' when its genre isn't one the list knows."""
        return _genres.code_for(self.genre)

    @property
    def family(self) -> str:
        return _genres.family_of(self.code)

    @property
    def sub(self) -> str:
        return _genres.sub_of(self.code)

    def to_dict(self) -> dict:
        return {"format": FORMAT, "schema": SCHEMA, "id": self.kid, "synth": self.synth,
                "name": self.name, "genre": self.genre,
                "family": self.family, "sub": self.sub, "code": self.code,
                "rows": [r.to_dict() if hasattr(r, "to_dict") else r for r in self.rows]}


def from_dict(d: dict, folder: str = "") -> Kit:
    """Read a kit.json. Only the Deluge's format is accepted from 1.26: a Syntakt kit.json left on Drive is
    reported as a problem rather than half-read, which is what `_read_folder` turns into a listed row."""
    fmt = d.get("format")
    if fmt != FORMAT:
        if fmt == "studio-manager-syntakt-kit":
            raise ValueError("a Syntakt kit; the app no longer reads these (1.26)")
        raise ValueError("not a kit file")
    from .delugekit import row_from_dict
    genre = str(d.get("genre", "")).strip().lower()
    fam, sub_name = str(d.get("family", "")).strip(), str(d.get("sub", "")).strip()
    if fam and sub_name:
        genre = f"{fam} {sub_name}".lower()
    elif genre:
        code = _genres.code_for(genre)
        genre = _genres.GENRES.get(code, "").lower() or genre
    kit = Kit(str(d.get("name", "")).strip(), genre, folder,
              [row_from_dict(r) for r in (d.get("rows") or [])])
    kid = str(d.get("id", "")).strip().upper()
    kit.kid = kid if kids.is_id(kid) else ""
    kit.synth = str(d.get("synth", "")).strip().lower() or SYNTH
    return kit


# ---------------------------------------------------------------- where a kit lives
def _safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "-", name).strip()


def folder_for(root: str, kit: Kit, kind: str = "", who: str = "") -> str:
    """Sources\\<Kind>\\[who]\\<name>, or Songs\\<song ID>\\<name>."""
    kind = kind or kit.kind or "user"
    who = who or kit.who
    base = L.songs_dir(root, kit.synth, who) if kind == "songs" else L.source_dir(root, kit.synth, kind, who)
    return os.path.join(base, _safe(kit.label))


def save(kit: Kit, root: str = "", kind: str = "", who: str = "") -> str:
    """Write the kit's kit.json into its folder (made if need be). -> the folder.

    A kit that has no ID yet is given one here, from the registry on Drive, and carries it from then on."""
    folder = kit.folder or folder_for(root, kit, kind, who)
    os.makedirs(folder, exist_ok=True)
    kit.folder = folder
    if root:
        kit.kind, kit.who = (kind or kit.kind, who or kit.who) if kind or not kit.kind else (kit.kind, kit.who)
        if not kit.kid:
            reg = kids.Registry(root)
            kit.kid = reg.take(kit.code, kit.synth, key=kit.label)
            reg.save()
    tmp = os.path.join(folder, "kit.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(kit.to_dict(), f, indent=1, ensure_ascii=False)
    os.replace(tmp, os.path.join(folder, "kit.json"))
    return folder


# ---------------------------------------------------------------- reading the library
def _read_folder(root: str, folder: str) -> Kit | None:
    path = os.path.join(folder, "kit.json")
    if not os.path.isfile(path):
        return None
    synth, kind, who = L.where(root, folder)
    try:
        with open(path, encoding="utf-8") as f:
            kit = from_dict(json.load(f), folder)
    except (OSError, ValueError, TypeError, KeyError) as e:
        kit = Kit(os.path.basename(folder), folder=folder, problem=str(e))
    kit.kind, kit.who = kind, who
    if synth:
        kit.synth = synth
    return kit


def scan(root: str) -> list[Kit]:
    """Every kit in the library, by name. A folder whose kit.json can't be read is listed with its problem
    rather than left out, so nothing goes quietly missing — including a Syntakt kit.json left behind on a PC
    that has not been tidied.

    A kit that has no ID yet is given one and its kit.json written back: the one time the app writes into a
    source, and only to fill in what wasn't there."""
    out = []
    if not root or not os.path.isdir(root):
        return out
    for synth in L.SCANNED:
        for base in (L.sources_dir(root, synth), L.songs_dir(root, synth)):
            if not os.path.isdir(base):
                continue
            for here, dirs, _files in os.walk(base):
                dirs[:] = [d for d in sorted(dirs) if d.lower() not in L.NEVER_SCANNED]
                kit = _read_folder(root, here)
                if kit is not None:
                    out.append(kit)
                    dirs[:] = []                 # a kit's folder holds no other kits
    give_ids(root, out)
    out.sort(key=lambda k: (k.synth, k.who.lower(), k.name.lower()))
    return out


def give_ids(root: str, found: list) -> list:
    """Make sure every kit carries an ID, and that no number is ever handed out twice. -> the ones newly given."""
    if not root:
        return []
    reg = kids.Registry(root)
    for k in found:
        if k.kid:
            reg.remember(k.kid, key=k.label)
    fresh = []
    for k in found:
        if k.kid or k.problem:
            continue
        k.kid = reg.take(k.code, k.synth, key=k.label)
        fresh.append(k)
        try:
            save(k)
        except OSError as e:                     # a read-only folder: the ID is still in ids.json
            log.warning("Couldn't write the ID into %s: %s", k.folder, e)
    if fresh or reg.ids:
        reg.save()
    return fresh


def by_song(kits) -> dict:
    """{song ID: [its kits]} — what a song card picks its kit from (1.26)."""
    out: dict = {}
    for k in kits:
        if k.song and not k.problem:
            out.setdefault(k.song, []).append(k)
    for v in out.values():
        v.sort(key=lambda k: k.name.lower())
    return out


def kit_by_id(kits, kid: str):
    return next((k for k in kits if k.kid and k.kid == (kid or "").strip().upper()), None)


def reads(kit: Kit) -> list:
    """What Read kits from the Deluge has kept for this kit, oldest first."""
    try:
        with open(os.path.join(kit.folder, "Read", "reads.json"), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []
