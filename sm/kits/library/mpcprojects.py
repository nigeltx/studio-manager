"""Checking an MPC project's embedded kits against the standard (1.41). **Reads only.**

Normalizing a drum program rewrites which note each pad answers, so a pattern's kick row fires the kick on
every kit. A project does not reference its program — **the MPC embeds the whole thing**, under
`data.tracks[].program` — so a project saved before its kit was normalized keeps the OLD map inside it, and
goes on playing by that map however many times the file on the card is rewritten. The rows do not fall
silent; they fire the wrong drum, which is worse, and nothing on the instrument says so.

Nothing here fixes that, and nothing could: the fix is to load the kit into the project again on the MPC, and
in any case projects live on the drive the app must never write to. This module's whole job is to say which
projects need it and which voices are out.

**Two project containers, and only one of them can drift.** Proven on Nigel's own content, 9 Dec 2026:

    .xpj   gzip + the ACVS envelope, header `SerialisableProjectData` (MPC 3). `data.tracks[]`, and a track
           whose `program.type` is 0 is a drum program with its own `padNoteMap`. The other 28 tracks in a
           project are submixes, returns and outputs, and every one of them carries a padNoteMap too — so
           the type is the filter, not the presence of a map.
    .xpj   (MPC-V, plain XML, `<File_Version>2.1`) names its programs with `<ProgramName>` and embeds none
           of them. There is nothing to drift, and the 29 names in Akai's own demo projects are all mixer
           plumbing — `Submix 1`, `Out 1/2` — with no kit among them.

**Drift is asked of the pads, not of the record.** A project's embedded copy keeps the program's INTERNAL
name (`90s-Kit-SA Swat Em 103`), which the 1.37 rename never touched because it renames files, so matching
an embedded kit to a record entry by name is unreliable in both directions. Asking the pads instead is
self-contained and is the question that actually matters: the pad holding the kick either answers the kick's
note or it does not. It also means the check works on a kit that was never normalized at all, which is where
the two real hits on his machine came from.

The cost is that a classifier that misreads a pad reports a drift that isn't one, so **every finding carries
the sample name that produced it** — the reader has to be able to see that `Perc01` was called perc and
judge it.
"""
from __future__ import annotations

import gzip
import json
import os

from sm import marker, trash
from sm.kits.library import mpcnorm as N

PROJECT = ".xpj"

# Akai's own, plus the app's folder. Same list as the program walk's, and for the same reason: a project
# inside `_[ProjectData]` is not a second project, and the app's folders hold copies, never originals.
SKIP_DIRS = {"$recycle.bin", "system volume information", "[previews]", "temporary files"}

# Where a drive keeps its projects. The MPC writes nowhere else, and walking a whole card for `.xpj` would
# re-walk 454 programs' folders to find nine files.
# Where the MPC keeps projects. **Two layouts, and his real one was missing until 1.48.1.** The internal
# drive has Akai's fixed `MPC Documents\Projects`, but an SD card has no required layout and the MPC writes
# wherever it is pointed - Nigel's twelve projects are at `E:\Projects`, the card root. Looking only under
# `MPC Documents` found his EMPTY `F:\MPC Documents\Projects` and reported zero projects, which is exactly
# what "Read MPC is not working" looked like. Every candidate that exists is returned, not one per drive.
PROJECTS_AT = (os.path.join("MPC Documents", "Projects"), "Projects")


class Kit:
    """One drum program embedded in a project, and what the pads say about it."""

    __slots__ = ("track", "name", "pads", "drift", "checked", "problem")

    def __init__(self, track: str, name: str):
        self.track, self.name = track, name
        self.pads: dict[int, str] = {}
        # [(voice, pad, sample, answers, wants)] — one per voice whose pad answers the wrong note
        self.drift: list[tuple[str, int, str, int, int]] = []
        self.checked: list[str] = []                        # the voices the pads placed, drifting or not
        self.problem = ""                                   # why this kit could not be judged

    @property
    def ok(self) -> bool:
        return not self.problem and not self.drift

    @property
    def voices(self) -> str:
        """The drifting voices, for a line in a list."""
        return ", ".join(v for v, _p, _s, _a, _w in self.drift)


class Project:
    """One `.xpj`: where it is, what it embeds, and what is out."""

    __slots__ = ("path", "name", "where", "kits", "problem", "embeds")

    def __init__(self, path: str, where: str = ""):
        self.path, self.where = path, where
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.kits: list[Kit] = []
        self.problem = ""
        self.embeds = True                                  # False for MPC-V, which references by name

    @property
    def drifted(self) -> list[Kit]:
        return [k for k in self.kits if k.drift]

    @property
    def judged(self) -> list[Kit]:
        """The kits the pads could actually answer for. The MPC puts an empty `Drum 001` in every new
        project, and counting it would make a one-kit project read "1 of 2"."""
        return [k for k in self.kits if not k.problem]

    @property
    def state(self) -> str:
        if self.problem:
            return "Can't read — " + self.problem
        if not self.embeds:
            return "Nothing embedded"
        judged = self.judged
        if not judged:
            return "No drum track" if not self.kits else self.kits[0].problem.capitalize()
        bad = self.drifted
        if bad:
            return f"Re-load {len(bad)} of {len(judged)}" if len(judged) > 1 else "Re-load the kit"
        return "Matches the standard"


# ------------------------------------------------------------------ finding them
def find_projects(folder: str) -> list[str]:
    """Every `.xpj` under `folder`. **Opens none of them.**

    The same skips as the program walk. `_[ProjectData]` holds a project's own samples and `_[TrackData]` a
    program's, so neither can hold a project of its own — and walking into the app's folder is how 1.33.5 and
    1.33.8 each came back offering a backup as live work.
    """
    out = []
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs
                   if d.lower() not in SKIP_DIRS
                   and d.lower() not in marker.SKIP
                   and d.upper() not in trash.ALL
                   and not any(d.endswith(x) for x in N.DATA_FOLDERS)]
        for f in files:
            if os.path.splitext(f)[1].lower() == PROJECT:
                out.append(os.path.join(here, f))
    return sorted(out)


def places() -> list[tuple[str, str]]:
    """`[(label, folder)]` to look for projects in. **Read-only, and so not `mpcnorm_ui.places()`.**

    That list is where the app may WRITE, and the MPC's own drive was taken off it on 9 December 2026 and
    cannot be put back. Projects live on that drive, and reading is not writing — the same line Samples' Get
    from the MPC has always stood on.

    A drive is found by the layouts the MPC itself writes (`PROJECTS_AT`), rather than by a letter or by
    asking which drive is "the internal one" - which drive holds what has already changed once: on 9 Dec his
    projects were on `F:` and on 12 Dec they were on `E:`, and this module should not claim to know.

    **Every candidate folder that exists is returned, including an empty one.** His `F:` has an EMPTY
    `MPC Documents/Projects` and his `E:` holds twelve at the root, so stopping at the first hit per drive, or
    taking only one layout, finds nothing. An empty place is still a place that was looked in, which is what
    lets the caller tell "no projects" from "nowhere to look".
    """
    out = []
    try:
        from sm.samples.mpc import card as mpccard
        roots = mpccard.drives()
    except Exception:                                       # Samples not built yet, or no drive
        return out
    for root in roots:
        for rel in PROJECTS_AT:
            folder = os.path.join(root, rel)
            if os.path.isdir(folder):
                out.append((root, folder))
    return out


# ------------------------------------------------------------------ reading one
def load(path: str):
    """The project's JSON, or None when it is the XML flavour that embeds nothing."""
    with open(path, "rb") as fh:
        first = fh.read(5)
    if first.startswith(b"<?xml") or first.startswith(b"<MPCV"):
        return None
    raw = gzip.open(path, "rb").read().decode("utf-8", "replace")
    if not raw.startswith("ACVS"):
        raise N.Unreadable("no ACVS header")
    at = raw.find("\n{")
    if at < 0:
        raise N.Unreadable("no Akai header line")
    return json.loads(raw[at + 1:])


def pads_in(prog: dict) -> dict[int, str]:
    """pad (1-based) -> its first named sample, from a program already parsed out of a project.

    `mpcnorm.pads_of` reads the same shape from a file; this one is handed the dict, because a project holds
    its programs inside itself and there is no file to point at.
    """
    pads = {}
    for i, inst in enumerate(prog.get("drum", {}).get("instruments") or []):
        for layer in inst.get("layersv") or []:
            name = (layer.get("sampleName") or "").strip()
            if name:
                pads[i + 1] = name
                break
    return pads


def notes_in(prog: dict) -> list[int]:
    """The 128 notes, indexed by pad-1. `value0` is pad 1, as everywhere else in Akai's JSON."""
    nfp = (prog.get("padNoteMap") or {}).get("noteForPad") or {}
    if len(nfp) != 128:
        raise N.Unreadable(f"noteForPad holds {len(nfp)} pads, expected 128")
    return [int(nfp[f"value{i}"]) for i in range(128)]


def check_program(track: str, prog: dict) -> Kit:
    """One embedded program against the standard."""
    kit = Kit(track, (prog.get("name") or track or "").strip())
    try:
        kit.pads, notes = pads_in(prog), notes_in(prog)
    except (N.Unreadable, KeyError, TypeError, ValueError) as e:
        kit.problem = str(e) or "the program would not read"
        return kit
    if not kit.pads:
        # An empty program is not a drifted one. The MPC puts `Drum 001` in every new project.
        kit.problem = "no samples on any pad"
        return kit
    want = N.notes_of_standard()
    from sm.kits.library import mpcmove                     # 1.57: the DRUMS-3 classifier, Perc/FX 2-4 included
    by_voice, _unplaced = mpcmove.classify3(kit.pads)
    for voice, pad in sorted(by_voice.items(), key=lambda kv: want.get(kv[0], 999)):
        if voice not in want:                               # a bucket the classifier could not settle
            continue
        kit.checked.append(voice)
        answers = notes[pad - 1]
        if answers != want[voice]:
            kit.drift.append((voice, pad, kit.pads.get(pad, ""), answers, want[voice]))
    return kit


def check(path: str, where: str = "") -> Project:
    """One project file. Opens it, reads nothing else, writes nothing at all."""
    out = Project(path, where)
    try:
        d = load(path)
    except Exception as e:                                  # a half-written or foreign file is not a crash
        out.problem = str(e) or e.__class__.__name__
        return out
    if d is None:
        out.embeds = False                                  # MPC-V: `<ProgramName>` references, no programs
        return out
    tracks = ((d.get("data") or {}).get("tracks")) or []
    if not isinstance(tracks, list):
        out.problem = "no tracks"
        return out
    for t in tracks:
        prog = t.get("program") if isinstance(t, dict) else None
        # type 0 is a drum program. Submixes (8), returns (7) and outputs (9) all carry a padNoteMap of
        # their own, so the map's presence proves nothing and 28 of a project's 29 tracks are not kits.
        if isinstance(prog, dict) and prog.get("type") == 0:
            out.kits.append(check_program((t.get("name") or "").strip(), prog))
    return out


def check_all(found_places: list[tuple[str, str]], progress=None) -> list[Project]:
    """Every project in every place, in one list. The look is a walk; the read is one open per project."""
    found = []
    for label, folder in found_places:
        found += [(label, p) for p in find_projects(folder)]
    out = []
    for i, (label, path) in enumerate(found):
        if progress:
            progress(i, len(found), os.path.basename(path))
        out.append(check(path, label))
    return out
