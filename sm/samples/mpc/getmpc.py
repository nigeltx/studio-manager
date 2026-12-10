"""Get from the MPC (1.32): bring the MPC's own sample content into the library.

Nigel, 8 December 2026: *on the MPC the sources are on the destination. Would it make sense to keep the master
copy in the app even though they are initially installed as packs on the MPC* — and then, asked what for:
**so they can be used on the Deluge and the Syntakt too**, and **all of it**, from the card and the internal
drive.

The app has done this shape once already. The Deluge arrives with its factory samples on its card; they are
copied into `Factory\\Deluge\\` and a record maps each card file to its library copy for ever after
(`sm/samples/edit/factory.py`). This is the same thing for a different instrument, with three differences that
come from the MPC's own arrangement.

**Reading is not writing.** Most of Akai's content lives on the MPC's internal drive, which has about 2 GB free
and which the app must never write to. So an import reads from *places* — a list of drives or folders the user
picks — while sending and removing stay bound to the one card that carries the app's marker
(`sm/samples/mpc/card.py`). A place needs no marker, because nothing is written to it.

**The record is what stops a round trip.** Without it, importing Akai's `RnB-Kik-Deep1 SFM.WAV` and then sending
the library to the MPC would write a second copy of the same audio onto the same card under a different name —
the app's own ID naming cannot catch it, because Akai's original carries no ID. `Record` maps card path to
library path to audio identity, so the app knows the instrument already has it.

**Duplicates are read once.** Akai's kits share a great many of the same WAVs between them; the same kick can
sit in nine `_[TrackData]` folders. Identity is compared against the library and against everything already
seen in this import, exactly as `getdevice.find_new` does, so nine copies become one library file and nine
lines in the record.
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import asdict, dataclass, field

from sm import marker
from sm.samples.library import layout
from sm.samples.library import sources as src

log = logging.getLogger("sm.samples.mpc")

RECORD = "mpc-imported.json"                  # in the library's own folder
CARD_RECORD = "_Studio Manager/imported.json"  # beside the samples on the card, under the app's folder

# Not worth reading, wherever they appear.
SKIP_DIRS = {"$recycle.bin", "system volume information", "[previews]", "temporary files", ".trashes",
             marker.NAME.lower()}

# Where a source lands by default. **Asked of the pack's identifier first, and only then of its name** (1.43).
#
# Kits already keeps this decision properly: `sm/kits/library/mpcsources.py` records how each pack was
# acquired, keyed on the `<identifier>` in Akai's own `Expansion.xml`, with `mpc-packs.json` winning over the
# built-in table. One pack, one decision, used by both sections - and Samples asking the same table is what
# stops Nigel placing the same twenty-one packs twice and the two sections disagreeing about one of them.
#
# The word list below is the fallback, and it is only a fallback because **a name is never evidence of what a
# file is** - the lesson this module's own section of CLAUDE.md records three times over. It cannot be right
# for a bought pack sitting in `Expansions` beside a bundled one, which is exactly Nigel's card: fourteen of
# his packs came with the instrument and seven were bought, and every one of the twenty-one is in `Expansions`.
# It still earns its place for a folder with no manifest at all (a Splice pack, loose files, `MPC Documents`).
GUESS = (("mpc factory", "Factory"), ("factory", "Factory"), ("demos and templates", "Factory"),
         ("splice", "Paid"), ("expansions", "Paid"), ("synths", "Factory"), ("features", "Factory"))
TYPES = ("Factory", "Paid", "Free", "User")

# Folders that are containers rather than packs, so the plan groups one level deeper inside them. Without this,
# the whole of Expansions is one line: on the internal drive that is Akai's own (MPC Factory Kits, MPC Factory
# Instruments, MPC Demos and Templates) and on the card it is whatever was bought, and one guess cannot be
# right for both. Grouping deeper lets each pack be seen, guessed and ticked on its own.
CONTAINERS = {"expansions", "splice", "mpc documents", "samples", "projects"}

# A top-level folder that names who the content came FROM rather than the instrument it was found on. It becomes
# the vendor folder in the library and is not repeated inside it, so Splice packs land in `Paid\Splice\<pack>`
# the way any bought pack does — Akai did not sell them, and burying them under an Akai folder would say it did.
# Everything else keeps DEFAULT_VENDOR, because the MPC is where it came from as far as the app can tell.
VENDORS = {"splice": "Splice"}
DEFAULT_VENDOR = "Akai"


# --------------------------------------------------------------------------------- what was imported
@dataclass
class Line:
    """One file on the MPC and the library copy it became."""
    place: str                                # the drive or folder it was read from
    card: str                                 # its path below that place
    library: str                              # its path below the library root
    audio: str
    size: int = 0


@dataclass
class Record:
    made: str = ""
    lines: list = field(default_factory=list)

    def by_audio(self) -> dict:
        return {ln["audio"] if isinstance(ln, dict) else ln.audio: ln for ln in self.lines}

    def audios(self) -> set:
        return set(self.by_audio())

    def to_json(self) -> str:
        return json.dumps({"made": self.made, "lines": [asdict(ln) if not isinstance(ln, dict) else ln
                                                        for ln in self.lines]}, indent=1)

    @classmethod
    def of(cls, text: str) -> "Record":
        d = json.loads(text) or {}
        return cls(made=d.get("made") or "", lines=[Line(**ln) for ln in (d.get("lines") or [])])


def record_path(library_root: str) -> str:
    return os.path.join(library_root, marker.NAME, RECORD)


def load_record(library_root: str) -> Record:
    try:
        with open(record_path(library_root), encoding="utf-8") as f:
            return Record.of(f.read())
    except (OSError, ValueError, TypeError):
        return Record()


def save_record(library_root: str, rec: Record, card_root: str = ""):
    """The library's copy is the one that counts; the card gets one too so another PC can see it."""
    rec.made = rec.made or time.strftime("%Y-%m-%d %H:%M")
    for where in ([record_path(library_root)]
                  + ([os.path.join(card_root, *CARD_RECORD.split("/"))] if card_root else [])):
        try:
            os.makedirs(os.path.dirname(where), exist_ok=True)
            tmp = where + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(rec.to_json())
            os.replace(tmp, where)
        except OSError as e:
            log.warning("couldn't write %s: %s", where, e)


# --------------------------------------------------------------------------------- surveying a place
@dataclass
class Source:
    """One top-level folder of a place — Expansions, Splice, Synths — as the plan shows it."""
    place: str
    name: str                                 # "" for files loose at the place's root
    files: int = 0
    bytes: int = 0
    kind: str = "Paid"                        # Factory, Paid, Free or User — the user's to set
    take: bool = True

    @property
    def key(self) -> tuple:
        return (self.place, self.name)


def _group(rel_dir: str) -> str:
    """The source a file belongs to: its top folder, or two levels in when that is a container."""
    parts = [p for p in (rel_dir or "").split("/") if p]
    if not parts:
        return ""
    if parts[0].lower() in CONTAINERS and len(parts) > 1:
        return parts[0] + "/" + parts[1]
    return parts[0]


def pack_table(kits_root: str) -> dict:
    """{identifier: kind} as Kits records it, or {} when there is no Kits library to ask."""
    if not kits_root:
        return {}
    try:
        from sm.kits.library import mpcsources
        return mpcsources.read(kits_root)
    except Exception as e:                        # a Kits library that cannot be read is not a reason to stop
        log.warning("couldn't read the MPC pack list from %s: %s", kits_root, e)
        return {}


def placed_kind(place: str, group: str, table: dict | None) -> str:
    """The kind Kits has recorded for the pack at `place/group`, or "" when there is nothing to go on.

    "" covers all three honest misses, which the caller then takes to the word list: the folder has no
    `Expansion.xml` (so it is not a declared pack), the manifest has no identifier, or the pack is declared
    but has never been placed. An unplaced pack is never guessed from the table - that is `mpcsources`' own
    rule, and inventing an acquisition here would undo it.
    """
    if not (table and place and group):
        return ""
    try:
        from sm.kits.library import mpcnorm
        pack = mpcnorm.pack_at(os.path.join(place, *group.split("/")))
    except Exception:
        return ""
    pid = getattr(pack, "pid", "") if pack else ""
    if not pid or pid.startswith("folder:"):      # `pack_for`'s spelling for "no manifest above this"
        return ""
    from sm.kits.library import mpcsources
    return mpcsources.KIND_LABEL.get(table.get(pid, ""), "")


def guess_kind(name: str, place: str = "", table: dict | None = None) -> str:
    """Factory, Paid, Free or User. The pack's own identifier decides it where Kits has placed the pack;
    otherwise the word list, and Paid when even that says nothing."""
    placed = placed_kind(place, name, table)
    if placed:
        return placed
    low = (name or "").lower()
    for word, kind in GUESS:
        if word in low:
            return kind
    return "Paid"


def survey(places, skip_under=None, progress=None, kits_root: str = "") -> list:
    """What is in each place, grouped by its top-level folder, with counts and sizes. Reads no file contents,
    so it is quick — the plan can be shown before anything is hashed. `skip_under` is the app's own folder on
    a card, which holds samples the library already has."""
    skip_under = [p.replace("\\", "/").lower().strip("/") for p in (skip_under or [])]
    table = pack_table(kits_root)                 # read once: every source asks it, and it is a file per call
    out = {}
    for place in places:
        for here, dirs, files in os.walk(place):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            rel_dir = os.path.relpath(here, place).replace("\\", "/")
            rel_dir = "" if rel_dir == "." else rel_dir
            if any(rel_dir.lower() == s or rel_dir.lower().startswith(s + "/") for s in skip_under):
                dirs[:] = []
                continue
            top = _group(rel_dir)
            for n in files:
                if not src.is_audio(n):
                    continue
                try:
                    size = os.path.getsize(os.path.join(here, n))
                except OSError:
                    continue
                s = out.get((place, top))
                if s is None:
                    s = out[(place, top)] = Source(place=place, name=top,
                                                  kind=guess_kind(top or place, place, table))
                s.files += 1
                s.bytes += size
            if progress:
                progress(len(out), 0, f"Looking at {rel_dir or place}")
    return sorted(out.values(), key=lambda s: (s.place, s.name.lower()))


# --------------------------------------------------------------------------------- the plan
@dataclass
class Found:
    place: str
    rel: str                                  # below the place
    source: str                               # its top-level folder
    kind: str
    size: int
    audio: str

    @property
    def path(self) -> str:
        return os.path.join(self.place, *self.rel.split("/"))


def find_new(sources, db, rec: Record, progress=None, cancelled=None) -> tuple:
    """Every file in the ticked sources whose audio is in no source in the library and has not already been
    imported. -> (what to keep, how many were duplicates). Reads each file to get its identity, so this is the
    slow part and belongs on a background job."""
    have = set(db.source_audios()) | rec.audios()
    want = {s.key: s for s in sources if s.take}
    keep, dupes = [], 0
    todo = sum(s.files for s in want.values())
    done = 0
    for (place, top), s in want.items():
        base = os.path.join(place, *top.split("/")) if top else place
        for here, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            if top == "" and here != base:
                continue                      # files loose at the root are that source, nothing below it
            if top and _group(os.path.relpath(here, place).replace("\\", "/")) != top:
                continue                      # a container's other packs are their own sources
            for n in sorted(files):
                if cancelled and cancelled():
                    return keep, dupes
                if not src.is_audio(n):
                    continue
                p = os.path.join(here, n)
                done += 1
                if progress and done % 25 == 0:
                    progress(done, todo, f"Reading {n}")
                try:
                    with open(p, "rb") as f:
                        data = f.read()
                except OSError:
                    continue
                a = src.identity(data)
                if a in have:
                    dupes += 1
                    continue
                have.add(a)
                keep.append(Found(place=place, rel=os.path.relpath(p, place).replace("\\", "/"),
                                  source=top, kind=s.kind, size=len(data), audio=a))
    if progress:
        progress(todo, todo, "")
    return keep, dupes


def library_rel(f: Found) -> str:
    """Where one file lands in the library. Factory keeps the device's own name, as `Factory\\Deluge` does; the
    rest go under the VENDOR that sold them, so a pack reads the way any other bought pack in the library does."""
    parts = f.rel.split("/")
    if f.kind == "Factory":
        return os.path.join("Factory", "MPC", *parts)
    vendor = VENDORS.get(parts[0].lower()) if len(parts) > 1 else None
    if vendor:
        return os.path.join(f.kind, vendor, *parts[1:])
    return os.path.join(f.kind, DEFAULT_VENDOR, *parts)


def keep(found, library_root: str, rec: Record, card_root: str = "", progress=None, cancelled=None) -> dict:
    """Copy into the library and write the record. Never overwrites; a file already there is left as it is and
    still recorded, so the round-trip guard covers it."""
    out = {"kept": 0, "bytes": 0, "problems": []}
    for k, f in enumerate(found):
        if cancelled and cancelled():
            break
        if progress and k % 10 == 0:
            progress(k, len(found), f"Keeping {os.path.basename(f.rel)}")
        rel = library_rel(f)
        dst = os.path.join(library_root, rel)
        try:
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(f.path, "rb") as fi:
                    data = fi.read()
                if src.identity(data) != f.audio:
                    out["problems"].append(f"Changed since it was read: {f.rel}")
                    continue
                tmp = dst + ".smtmp"
                with open(tmp, "wb") as fo:
                    fo.write(data)
                os.replace(tmp, dst)
                out["kept"] += 1
                out["bytes"] += f.size
            rec.lines.append(Line(place=f.place, card=f.rel, library=rel.replace("\\", "/"),
                                  audio=f.audio, size=f.size))
        except OSError as e:
            out["problems"].append(f"{f.rel}: {e}")
    save_record(library_root, rec, card_root)
    if progress:
        progress(len(found), len(found), "")
    return out
