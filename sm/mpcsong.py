"""Read the MPC project that belongs to a song (1.48). **Reads only, and never the MPC's own drive.**

Nigel, 12 Dec 2026: *There will be an MPC song whose first few characters will match a song name. The MPC
kit should not be a drop-down but a read-only id and name from the actual kit in the MPC project with the
song name (there will only be one kit). If the MPC uses an instrument, get that and the preset. If the MPC
uses a sample, get that as well.*

This is the MPC's half of what `sm/deluge.py` does for the Deluge: it reads an instrument's own files and
hands the song card what they say. Nothing here writes, and the card never writes back to the MPC.

**A project is matched to a song by the ID its file name starts with**, through `song.id_in` — the same
reading that names every other file in the studio. `IE01 Emerge.xpj` is song `IE01`; `Psychill.xpj` and
`WIP.xpj` are nobody's.

Proven on all twelve of Nigel's projects, 12 Dec 2026. Five facts, each of which contradicts something it
would have been reasonable to assume:

**One song can have two projects.** `IM02 Electric Choir.xpj` and `IM02 Glass Choir.xpj` are both song IM02,
so "the project for this song" is not a lookup, it is a choice: `for_song` takes the **newest by file date**
and names the others it passed over. Which matches the rule the tempo and the key follow — the instrument as
it is now wins — and saying what was passed over is what stops a stale project quietly supplying a kit.

**"Only one kit" needs the empty one skipped.** `HT01` embeds TWO drum programs: `Drum 001`, which the MPC
puts in every new project and which holds no samples, and `TPMP038 Zion Am 126-1`, which is the kit. So the
kit is the drum program **that has samples**, and `Drum 001` is a placeholder, not a second kit. The drift
checker learned the same thing from the other end (an empty program is not a drifted one).

**A project need not have a kit at all.** `TR01 HIGH CIRRUS` has no drum program: its "Drums" track is a
MIDI track, because that song's drums were played by an external machine. A song with no kit is an ordinary
state, not a failure to read.

**The embedded kit's name is a copy, and may predate the rename.** The MPC embeds the whole program, so the
name in the project is whatever the program was called when the project was saved. All three shapes are in
his projects: `TPMP019 Glory D#m 126` carries its ID (saved since 1.37), `Kit-SFM 727 Natural 118` is Akai's
original name (saved before it), and `Techno-Kit-1` is a kit he built himself that is in no pack and has no
ID. `Record.by_program_name` resolves the first two; the third keeps its name and has no ID, which the card
shows as it is rather than as nothing.

**An instrument is a plugin, and the preset is beside it.** A type-3 track is an AIR plugin:
`plugin.plugin.description.name` is the instrument (Jura, TubeSynth, Mellotron),
`plugin.plugin.presetName` the preset, and **`presetEdited` says he has moved off it** — which is worth
carrying, because "Boys Choir Clean" on a sheet when the sound has been edited is a wrong answer, not a
rounded one. The TRACK's name is his own word for the part (`Keys`, `Keys Chords`, `Pluck`, `Lead`), so both
are kept: the role is what he reads, the instrument and preset are what he reloads.

**What this module deliberately does NOT read.** `data["key"]` is `"C Major"` in all twelve projects — he
does not set it on the MPC — and `masterTempoEnabled` is false in nine of them, so the project's own key and
tempo are not evidence about the song. The Deluge supplies both (`sm/deluge.py`), which is what he asked for.
Reading them here would overwrite a correct answer with a default.
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field

from sm import song as S
from sm.kits.library import mpcids
from sm.kits.library import mpcprojects as P

log = logging.getLogger("sm.mpcsong")

DRUM, KEYGROUP, PLUGIN, MIDI = 0, 1, 3, 4       # program types; 7/8/9 are returns, submixes and outputs


@dataclass
class Plugin:
    """One plugin instrument in a project: the part he called it, and what it is set to."""
    track: str = ""                 # his own name for the part — "Keys", "Lead", "Pluck"
    instrument: str = ""            # the plugin — "Jura", "TubeSynth", "Mellotron"
    preset: str = ""                # the preset it is on
    edited: bool = False            # he has changed it since loading that preset

    @property
    def label(self) -> str:
        p = self.preset + (" (edited)" if self.edited and self.preset else "")
        return f"{self.instrument} - {p}" if p else self.instrument


@dataclass
class Sample:
    """One sample a project's programs use. The path is a BARE FILE NAME: a project references nothing by
    folder, which the sample bench test established on 10 Dec 2026 and every one of his projects agrees."""
    name: str = ""
    path: str = ""
    tempo: float = 0.0
    root: int = 0
    key: str = ""


@dataclass
class Kit:
    """The project's drum program, and the library kit it turned out to be."""
    track: str = ""
    name: str = ""                  # the program name as the project holds it
    id: str = ""                    # its MPC kit ID, when one could be established
    filed: str = ""                 # the name the kit has in the library now, when it is known
    samples: list = field(default_factory=list)

    @property
    def label(self) -> str:
        """What goes in the card's read-only kit field."""
        if self.id and self.filed:
            return self.filed
        if self.id:
            return f"{self.id} {self.name}".strip()
        return self.name


@dataclass
class Project:
    path: str = ""
    mtime: float = 0.0
    problem: str = ""
    kit: Kit | None = None
    plugins: list = field(default_factory=list)
    midi: list = field(default_factory=list)        # external instruments the project sequences, by track name
    samples: list = field(default_factory=list)
    passed_over: list = field(default_factory=list)  # other projects for the same song, newest first

    @property
    def name(self) -> str:
        return os.path.splitext(os.path.basename(self.path))[0]

    @property
    def sid(self) -> str:
        return S.id_in(self.name)


def _f(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _i(v, default=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def samples_in(prog: dict) -> list:
    """The samples a program references, in the order it lists them."""
    out = []
    for s in prog.get("samples") or []:
        if not isinstance(s, dict):
            continue
        meta = s.get("metadata") or {}
        name = (s.get("name") or "").strip()
        path = (s.get("path") or "").strip()
        if not (name or path):
            continue
        out.append(Sample(name=name, path=path, tempo=_f(meta.get("tempo")),
                          root=_i(meta.get("rootNote")), key=(meta.get("key") or "").strip()))
    return out


def plugin_in(track: str, prog: dict) -> Plugin:
    """One plugin program's instrument and preset."""
    pl = (prog.get("plugin") or {}).get("plugin") or {}
    dsc = pl.get("description") or {}
    return Plugin(track=track, instrument=(dsc.get("name") or "").strip(),
                  preset=(pl.get("presetName") or "").strip(), edited=bool(pl.get("presetEdited")))


def read(path: str, record=None) -> Project:
    """One `.xpj`. `record` is an `mpcrecord.Record`, used to put an ID on the kit; without one the kit keeps
    the name the project holds and has no ID."""
    pr = Project(path=path)
    try:
        pr.mtime = os.path.getmtime(path)
    except OSError:
        pass
    try:
        d = P.load(path)
    except Exception as e:                                          # noqa: BLE001 — one bad file, not a lost read
        pr.problem = f"Can't read the project: {e}"
        return pr
    if d is None:                       # the older MPC-V flavour: plain XML, and it embeds no programs
        pr.problem = "An older MPC-V project, which holds no programs to read"
        return pr
    data = d.get("data", d)
    seen = set()
    for t in data.get("tracks") or []:
        if not isinstance(t, dict):
            continue
        prog = t.get("program") or {}
        ty = prog.get("type")
        track = (t.get("name") or "").strip()
        if ty == MIDI:
            if track:
                pr.midi.append(track)
            continue
        if ty == PLUGIN:
            p = plugin_in(track, prog)
            if p.instrument:
                pr.plugins.append(p)
            continue
        if ty not in (DRUM, KEYGROUP):
            continue
        samples = samples_in(prog)
        for s in samples:                                           # the project's samples, each once
            if s.path.lower() not in seen:
                seen.add(s.path.lower()); pr.samples.append(s)
        # The kit is the drum program THAT HAS SAMPLES. `Drum 001` with none is what the MPC puts in a new
        # project, and HT01 carries both it and the real kit.
        if ty == DRUM and samples and pr.kit is None:
            pr.kit = _kit(track, prog, samples, record)
    return pr


def _kit(track: str, prog: dict, samples: list, record) -> Kit:
    name = (prog.get("name") or track).strip()
    kit = Kit(track=track, name=name, samples=samples)
    kit.id = mpcids.id_in_name(name)                                # the renamed shape says its own ID
    entry = record.by_program_name(name) if record is not None else None
    if entry:
        kit.id = kit.id or (entry.get("id") or "")
        kit.filed = os.path.splitext(entry.get("name") or "")[0]
    return kit


def read_all(places: list, record=None, progress=None) -> list:
    """Every project under each `(label, folder)`, newest first. `places` is `mpcprojects.places()`."""
    paths = []
    for _label, folder in places:
        paths += P.find_projects(folder)
    out = []
    for i, p in enumerate(paths):
        if progress:
            progress(i, len(paths), os.path.basename(p))
        out.append(read(p, record))
    out.sort(key=lambda pr: -pr.mtime)
    return out


def for_song(sid: str, projects: list) -> Project | None:
    """The project that belongs to song `sid`, or None.

    One song can hold two projects (his IM02 does), so this is a choice and not a lookup: the NEWEST wins,
    for the same reason the Deluge wins on tempo — the card should say what the instrument says now — and
    the ones passed over are named on the project it returns, so a stale project cannot quietly supply a kit
    without the card admitting that another exists.
    """
    sid = (sid or "").strip().upper()
    if not sid:
        return None
    mine = sorted([p for p in projects if p.sid == sid], key=lambda p: -p.mtime)
    if not mine:
        return None
    best = mine[0]
    best.passed_over = [p.name for p in mine[1:]]
    return best


def apply(card, pr: "Project | None", looked: bool = True) -> list[str]:
    """Put what the MPC project says on the card. Returns what changed, in words.

    The card keeps its own copy of this (`card.d["mpc"]`), for the same reason it keeps the Deluge's: the
    song sheet has to print without the MPC plugged in. `card.d["kit"]` is written in step, so everything
    that already reads a card's kit ID goes on working.

    `looked` is the difference between **the MPC was there and has no project for this song** and **nobody
    looked** — which the card must not confuse, because "no MPC project found" is a claim about the
    instrument and is a lie when the card was never mounted. A read with `looked=False` leaves the block
    alone; only a real look can write an empty one.
    """
    if not looked:
        return []
    said = []
    was = dict(card.d.get("mpc") or {})
    now = {"read": time.strftime("%Y-%m-%dT%H:%M"), "project": pr.name if pr else "",
           "problem": pr.problem if pr else "", "passed_over": list(pr.passed_over) if pr else []}
    if pr and pr.kit:
        now["kit"] = {"id": pr.kit.id, "name": pr.kit.label}
    if pr:
        now["instruments"] = [{"track": p.track, "instrument": p.instrument, "preset": p.preset,
                               "edited": p.edited} for p in pr.plugins]
        now["samples"] = [s.path for s in pr.samples]
        now["midi"] = list(pr.midi)
    card.d["mpc"] = now
    if was.get("project") != now["project"]:
        said.append(f"MPC project {now['project']}" if now["project"] else "no MPC project for this song")
    # The kit's own field, so the sheet and anything else that reads a card's kit ID see one answer.
    kid = (now.get("kit") or {}).get("id") or ""
    if kid and (card.d.get("kit") or {}).get("id") != kid:
        said.append(f"MPC kit {kid}")
    if kid:
        card.d["kit"] = {"id": kid}
    if pr and pr.plugins:
        said.append(f"{len(pr.plugins)} MPC instrument" + ("s" if len(pr.plugins) != 1 else ""))
    if pr and pr.passed_over:
        said.append("also for this song: " + ", ".join(pr.passed_over))
    return said
