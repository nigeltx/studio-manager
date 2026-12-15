"""Kits you build yourself, for the MPC (1.63, spec section 31).

Nigel, 15 Dec 2026: *I would like the ability to be able to assemble my own MPC kits from samples in the app.
It would use the current drum standard (drums-3) and allow me to select and audition samples while building the
kit. I would then be able to sync the kit with the MPC.*

A built kit is **a program and a folder of its own WAVs**, exactly the shape a kit the MPC saves has
(bench check 40): `PGMP012 Night Drive.xpm` beside `PGMP012 Night Drive_[ProgramData]`, the samples named by
their library ID and referenced by bare file name. The pair is self-contained and relocatable, so the copy in
the library is a working kit and the card's copy is the same two items. They always move together: the MPC
binds the folder to the program by NAME (bench check 39 - two clones that played silence).

**Bench check 37** (15 Dec 2026, on the instrument) is what this module rests on. A kit written into the empty
drum program the MPC itself saved - `sm/data/mpc-blank-drum.xpm`, shipped with the app - loaded from the card
with every pad and every setting right. So:

- **A new kit starts from that blank**, and every value the app does not set is Akai's own default. Nothing has
  to be guessed, which is the Syntakt lesson in reverse: there the app chose values it could not hear.
- **An edited kit starts from its own program.** Only the fields `apply_pad` writes are changed, for the pads
  that changed; a filter, an envelope or a second layer set on the MPC is carried through untouched. That is
  what makes two-way sync safe - the app never rebuilds a kit from what it knows, it edits what it was given.
- **This JSON may be re-serialised**, unlike Akai's programs in `mpcnorm` (spec 29.2). Those must stay
  byte-close to Akai's originals because the record compares them; a built kit has no original. Measured on
  the blank: `json.dumps(indent=4)` reproduces the MPC's text exactly except one float of eight in its
  seventeenth digit, and the two spellings are the same double.

The pads are DRUMS-3's seventeen and nothing else (`PADS`): A01-A16, and B01 for the second kick.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import logging
import os
import re
import shutil
import time
from dataclasses import dataclass, field

from sm import marker
from sm import trash

from . import ids as kitids
from . import layout as L

log = logging.getLogger("sm.kits.build")

SYNTH = "mpc"
EXT = ".xpm"
DATA = "_[ProgramData]"                 # what an MPC standalone save puts beside its .xpm (bench check 40)
CARD_DIR = "Kits"                       # the app's one folder on the card for these, beside Samples (spec 31.5)
ARCHIVE = "Archive"
RECORD = "mpc-built.json"
FORMAT = "studio-manager-mpc-built"
BLANK_NAME = "mpc-blank-drum.xpm"

# (pad index 0-based, pad label, DRUMS-3 voice, note). Index = note - 36: Akai's chromatic default IS DRUMS-3.
PADS = (
    (0, "A01", "kick", 36), (1, "A02", "snare", 37), (2, "A03", "chat", 38), (3, "A04", "ohat", 39),
    (4, "A05", "rim", 40), (5, "A06", "clap", 41), (6, "A07", "ride", 42), (7, "A08", "crash", 43),
    (8, "A09", "shaker", 44), (9, "A10", "toml", 45), (10, "A11", "tomm", 46), (11, "A12", "tomh", 47),
    (12, "A13", "perc", 48), (13, "A14", "perc2", 49), (14, "A15", "perc3", 50), (15, "A16", "perc4", 51),
    (16, "B01", "kick2", 52),
)
VOICE_LABEL = {"kick": "Kick", "snare": "Snare", "chat": "Closed hat", "ohat": "Open hat", "rim": "Rim",
               "clap": "Clap", "ride": "Ride", "crash": "Crash", "shaker": "Shaker", "toml": "Tom 1 low",
               "tomm": "Tom 2 mid", "tomh": "Tom 3 high", "perc": "Perc/FX 1", "perc2": "Perc/FX 2",
               "perc3": "Perc/FX 3", "perc4": "Perc/FX 4", "kick2": "Kick 2"}
PAD_LABEL = {i: lab for i, lab, _v, _n in PADS}
PAD_VOICE = {i: v for i, _lab, v, _n in PADS}
CHOKE_DEFAULT = {2: 1, 3: 1}            # closed and open hat cut each other off (spec 31.2, check 57)

AKAI_DEFAULT_DB = -3.0                  # 0.70794576 in the blank: 10 ** (-3 / 20), exactly
NAME_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
SUFFIX = re.compile(r"-\d+$")           # the MPC's own name-clash suffix, "PG04 Ember Kit-2"
SONG_ID = re.compile(r"^([A-Z]{2}\d{2})\b")


class BuildError(Exception):
    pass


# --------------------------------------------------------------------------------------------- the pads
@dataclass
class Pad:
    """What the builder sets on one pad. `file` is the WAV's name in the kit's data folder; `source` is where
    a NEW sample comes from (a path on disk) until the kit is saved; `sid` is its library ID when it has one."""
    file: str = ""
    sid: str = ""
    db: float = AKAI_DEFAULT_DB
    tune: int = 0
    fine: int = 0
    pan: float = 0.5
    choke: int = 0
    source: str = ""
    audio: str = ""
    label: str = ""                    # "KK0046 909 Kick" - what a new sample is called inside the kit

    @property
    def empty(self) -> bool:
        return not self.file and not self.source

    @property
    def stem(self) -> str:
        return os.path.splitext(self.file)[0]


def gain(db: float) -> float:
    return float(10 ** (db / 20.0))


def db_of(gain_: float) -> float:
    import math
    return round(20 * math.log10(gain_), 1) if gain_ > 0 else -96.0


def pan_label(pan: float) -> str:
    v = round((pan - 0.5) * 100)
    return "C" if v == 0 else (f"L{-v}" if v < 0 else f"R{v}")


# --------------------------------------------------------------------------------------------- reading
def blank_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    p = os.path.normpath(os.path.join(here, "..", "..", "data", BLANK_NAME))
    if os.path.exists(p):
        return p
    import sys
    base = getattr(sys, "_MEIPASS", "")
    return os.path.join(base, "sm", "data", BLANK_NAME)


def load(path: str) -> tuple[str, dict]:
    """(head, parsed JSON) of a gzipped-JSON program. Raises BuildError for anything else - an old XML
    expansion program is not something the builder edits."""
    try:
        raw = gzip.open(path, "rb").read().decode("utf-8")
    except OSError as e:
        raise BuildError(f"{os.path.basename(path)} isn't a program the builder can open ({e})") from e
    at = raw.find("\n{")
    if not raw.startswith("ACVS") or at < 0:
        raise BuildError(f"{os.path.basename(path)} has no Akai header")
    head = raw[:at + 1]
    if "\njson\n" not in head:
        raise BuildError(f"{os.path.basename(path)}'s header does not say json")
    return head, json.loads(raw[at + 1:])


def _data(doc: dict) -> dict:
    d = doc.get("data", doc)
    if "drum" not in d and "program" in d:          # a SerialisableTrackData file keeps it one level down
        d = d["program"]
    if "drum" not in d:
        raise BuildError("not a drum program")
    return d


def pads_of(doc: dict) -> dict[int, Pad]:
    """The seventeen pads as the builder sees them, read from a program's JSON."""
    d = _data(doc)
    ins = d["drum"]["instruments"]
    out = {}
    for i, _lab, _v, _n in PADS:
        if i >= len(ins):
            out[i] = Pad()
            continue
        x = ins[i]
        lay = (x.get("layersv") or [{}])[0]
        mix = x.get("mixable") or {}
        out[i] = Pad(file=str(lay.get("sampleFile") or ""), db=db_of(float(mix.get("volume", 0.708))),
                     tune=int(x.get("coarseTune") or 0), fine=int(x.get("fineTune") or 0),
                     pan=float(mix.get("pan", 0.5)), choke=int(x.get("whichMuteGroup") or 0))
        if out[i].file:
            out[i].sid = sid_in(out[i].file)
    return out


def read_pads(path: str) -> dict[int, Pad]:
    return pads_of(load(path)[1])


def program_name(doc: dict) -> str:
    return str(_data(doc).get("name") or "")


def sid_in(file_name: str) -> str:
    m = re.match(r"^([A-Z]{2}\d{3,})\b", os.path.basename(file_name or ""))
    return m.group(1) if m else ""


# --------------------------------------------------------------------------------------------- writing
def frames_of(path: str) -> int:
    import soundfile as sf
    return int(sf.info(path).frames)


def apply_pad(doc: dict, i: int, pad: Pad, frames: int = 0) -> None:
    """Write one pad's sample and four settings into the program. Touches nothing else on the pad.

    The fields are bench check 37's, every one seen working on the instrument: the sample in layer 0
    (`sliceIndex` 128 = the whole sample, 129 = empty; `sliceInfo.End` = frames - 1, as Akai's own saves
    have it), level as a linear gain in `mixable.volume`, pan 0-1 in `mixable.pan`, tune in
    `coarseTune`/`fineTune`, and the choke as `whichMuteGroup`.
    """
    d = _data(doc)
    x = d["drum"]["instruments"][i]
    lay = x["layersv"][0]
    if pad.file:
        lay["sampleName"] = os.path.splitext(pad.file)[0]
        lay["sampleFile"] = pad.file
        lay["sliceIndex"] = 128
        lay["active"] = True
        if frames:
            lay["sliceInfo"]["End"] = max(0, frames - 1)
    else:
        lay["sampleName"], lay["sampleFile"] = "", ""
        lay["sliceIndex"] = 129
        lay["sliceInfo"]["End"] = 0
    x["mixable"]["volume"] = gain(pad.db)
    x["mixable"]["pan"] = min(1.0, max(0.0, float(pad.pan)))
    x["coarseTune"] = int(pad.tune)
    x["fineTune"] = int(pad.fine)
    x["whichMuteGroup"] = int(pad.choke)


def referenced(doc: dict) -> set[str]:
    """Every sample file any layer of any pad plays - layers the builder never touches included."""
    out = set()
    for x in _data(doc)["drum"]["instruments"]:
        for lay in x.get("layersv") or []:
            f = lay.get("sampleFile")
            if f:
                out.add(f)
    return out


def fix_samples_list(doc: dict) -> None:
    """`data.samples` lists every WAV the program plays: keep the entries still played, add the new ones,
    drop the ones no pad plays any more."""
    d = _data(doc)
    used = referenced(doc)
    keep = [s for s in (d.get("samples") or []) if s.get("path") in used]
    have = {s.get("path") for s in keep}
    for f in sorted(used - have):
        keep.append({"version": 1, "name": os.path.splitext(f)[0], "path": f, "loadImpl": 0,
                     "metadata": {"tempo": 20.0, "rootNote": 60, "tune": 0.0, "key": "C Major"}})
    d["samples"] = keep


def dump(path: str, head: str, doc: dict) -> None:
    text = head + json.dumps(doc, indent=4, ensure_ascii=False)
    tmp = path + ".~sm"
    with gzip.GzipFile(tmp, "wb", mtime=0) as fh:
        fh.write(text.encode("utf-8"))
    os.replace(tmp, path)


def data_dir(program: str) -> str:
    return os.path.splitext(program)[0] + DATA


def safe(name: str) -> str:
    n = NAME_BAD.sub("", name or "").strip().rstrip(".")
    return re.sub(r"\s+", " ", n)[:96]


def wav_name(sid_label: str, fallback: str) -> str:
    """The name a sample gets inside a kit: its library ID label, `KK0046 909 Kick.wav`."""
    return safe(sid_label or os.path.splitext(os.path.basename(fallback))[0]) + ".wav"


def _write_wav(src: str, dest: str) -> int:
    """Copy a sample into a kit as WAV. A WAV goes byte for byte; anything else is converted, because the
    program names a .wav. Returns its length in frames."""
    import soundfile as sf
    tmp = dest + ".~sm"
    if src.lower().endswith(".wav"):
        shutil.copyfile(src, tmp)
    else:
        data, rate = sf.read(src, always_2d=True)
        sf.write(tmp, data, rate, subtype="PCM_24", format="WAV")
    os.replace(tmp, dest)
    return frames_of(dest)


def save(program: str, name: str, pads: dict[int, Pad], base: str = "", archive: bool = True) -> list[str]:
    """Write the kit: `program` (.xpm) and its data folder, from `base` (its own program, or the blank).

    Copies each pad's new sample into the data folder, writes the program, reads it back. A WAV no pad plays
    any more is moved to the kit folder's `Archive\\<stamp>\\`, never deleted. Returns what was archived.
    """
    base = base or (program if os.path.exists(program) else blank_path())
    head, doc = load(base)
    folder = data_dir(program)
    os.makedirs(folder, exist_ok=True)
    if base != program and os.path.isdir(data_dir(base)):
        for f in os.listdir(data_dir(base)):         # starting from another kit: bring its samples along
            s = os.path.join(data_dir(base), f)
            if os.path.isfile(s) and not os.path.exists(os.path.join(folder, f)):
                shutil.copyfile(s, os.path.join(folder, f))
    _data(doc)["name"] = name
    for i, pad in pads.items():
        frames = 0
        if pad.source:
            dest = os.path.join(folder, wav_name(pad.label or pad.sid, pad.source))
            frames = _write_wav(pad.source, dest)
            pad.file, pad.source = os.path.basename(dest), ""
        elif pad.file and os.path.exists(os.path.join(folder, pad.file)):
            frames = frames_of(os.path.join(folder, pad.file))
        apply_pad(doc, i, pad, frames)
    fix_samples_list(doc)
    dump(program, head, doc)
    back = read_pads(program)                       # read it back: a write is only counted once it reads
    for i, pad in pads.items():
        b = back[i]
        if b.file != pad.file or b.tune != pad.tune or b.choke != pad.choke or abs(b.db - pad.db) > 0.06:
            raise BuildError(f"{PAD_LABEL[i]} didn't read back as written")
    gone = []
    used = referenced(load(program)[1])
    stray = [f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f)) and f not in used]
    if stray and archive:
        to = os.path.join(os.path.dirname(program), ARCHIVE, time.strftime("%Y-%m-%d %H%M%S"),
                          os.path.basename(folder))
        os.makedirs(to, exist_ok=True)
        for f in stray:
            shutil.move(os.path.join(folder, f), os.path.join(to, f))
            gone.append(f)
    return gone


# --------------------------------------------------------------------------------------------- fingerprints
def fingerprint(program: str) -> str:
    """What a kit IS, for telling which side changed: the program's JSON (not its gzip wrapper, whose header
    differs between writers) plus the name and size of every WAV in its folder. Never a date."""
    h = hashlib.sha1()
    try:
        h.update(gzip.open(program, "rb").read())
    except OSError:
        return ""
    folder = data_dir(program)
    try:
        for f in sorted(os.listdir(folder)):
            p = os.path.join(folder, f)
            if os.path.isfile(p):
                h.update(f"{f}\0{os.path.getsize(p)}\0".encode())
    except OSError:
        pass
    return h.hexdigest()


# --------------------------------------------------------------------------------------------- the record
def record_path(kits_root: str) -> str:
    return os.path.join(L.mine_dir(kits_root), RECORD)


def load_record(kits_root: str) -> dict:
    try:
        with open(record_path(kits_root), encoding="utf-8") as fh:
            d = json.load(fh)
        return d.get("kits", {}) if d.get("format") == FORMAT else {}
    except (OSError, ValueError):
        return {}


def save_record(kits_root: str, kits: dict) -> None:
    p = record_path(kits_root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".~sm"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"format": FORMAT, "kits": kits}, fh, indent=1, sort_keys=True)
    os.replace(tmp, p)


# --------------------------------------------------------------------------------------------- the library
@dataclass
class Built:
    """One built kit in the library, with the same attribute surface the Kits window reads off `kits.Kit`."""
    program: str
    kits_root: str
    entry: dict = field(default_factory=dict)

    synth = SYNTH

    @property
    def name(self) -> str:
        return os.path.splitext(os.path.basename(self.program))[0]

    @property
    def label(self) -> str:
        return self.name

    @property
    def short(self) -> str:
        """The name the list shows: without the ID or song in front, which have columns of their own."""
        for pre in (self.kid, self.song):
            if pre and self.name.startswith(pre):
                return self.name[len(pre):].strip() or self.name
        return self.name

    @property
    def kid(self) -> str:
        m = re.match(r"^([A-Z]{2}MP\d{3,})\b", self.name)
        return m.group(1) if m else ""

    @property
    def song(self) -> str:
        if self.kind != "songs":
            return ""
        m = SONG_ID.match(self.name)
        return m.group(1) if m else ""

    @property
    def kind(self) -> str:
        rel = os.path.relpath(self.program, L.synth_dir(self.kits_root, SYNTH)).split(os.sep)
        return "songs" if rel and rel[0].lower() == L.SONGS.lower() else "user"

    @property
    def who(self) -> str:
        return ""

    @property
    def built(self) -> bool:
        return True

    @property
    def folder(self) -> str:
        return ""                                # Delete uses `paths`, which names both halves

    @property
    def paths(self) -> list[str]:
        return [self.program, data_dir(self.program)]

    @property
    def rows(self) -> list:
        return []

    @property
    def problem(self) -> str:
        return ""

    @property
    def is_ai(self) -> bool:
        return False

    @property
    def source_label(self) -> str:
        return "Songs" if self.kind == "songs" else "User · built"

    @property
    def code(self) -> str:
        if self.kid:
            return self.kid[:2]
        return self.song[:2] if self.song else ""

    @property
    def genre(self) -> str:
        from sm import genres as _g
        return _g.GENRES.get(self.code, "").lower()

    @property
    def family(self) -> str:
        from sm import genres as _g
        return _g.family_of(self.code) or self.code

    @property
    def placed(self) -> int:
        return int(self.entry.get("placed", 0))

    @property
    def thin(self) -> bool:
        return False

    @property
    def state(self) -> str:
        return f"Built · {self.placed} of {len(PADS)} · {self.sync_word}"

    @property
    def sync_word(self) -> str:
        sync = self.entry.get("sync") or {}
        if not sync.get("card"):
            return "not sent"
        if fingerprint(self.program) != sync.get("lib"):
            return "changed here"
        return "sent"


def folder_for(kits_root: str, kind: str, song_label: str = "") -> str:
    if kind == "songs":
        if not song_label:
            raise BuildError("A song kit needs its song")
        return L.songs_dir(kits_root, SYNTH, song_label)
    return L.user_dir(kits_root, SYNTH)


def _programs_in(folder: str) -> list[str]:
    try:
        return [os.path.join(folder, f) for f in sorted(os.listdir(folder))
                if f.lower().endswith(EXT) and os.path.isfile(os.path.join(folder, f))]
    except OSError:
        return []


def scan(kits_root: str) -> list[Built]:
    """Every built kit: the .xpm files at the top of MPC\\Sources\\User and of each MPC\\Songs\\<song>.

    Akai's own kits never live there - their originals are under Factory, Paid and Free, and the live files
    are on the card - so a program in these two places is one this app built, or one taken in from the MPC.
    A kit renamed with its song (regenre moves the whole folder) keeps its record entry by fingerprint."""
    if not kits_root:
        return []
    rec = load_record(kits_root)
    found = _programs_in(L.user_dir(kits_root, SYNTH))
    songs = L.songs_dir(kits_root, SYNTH)
    try:
        for n in sorted(os.listdir(songs)):
            if os.path.isdir(os.path.join(songs, n)) and n.lower() != ARCHIVE.lower():
                found += _programs_in(os.path.join(songs, n))
    except OSError:
        pass
    out, changed = [], False
    by_lib = {e.get("sync", {}).get("lib"): k for k, e in rec.items() if e.get("sync", {}).get("lib")}
    for p in found:
        name = os.path.splitext(os.path.basename(p))[0]
        entry = rec.get(name)
        if entry is None:                       # renamed with its song: find it by what it is, never by name
            old = by_lib.get(fingerprint(p))
            if old and old in rec:
                entry = rec.pop(old)
                rec[name] = entry
                changed = True
        out.append(Built(p, kits_root, entry or {}))
    if changed:
        try:
            save_record(kits_root, rec)
        except OSError as e:
            log.warning("Couldn't update the built-kit record: %s", e)
    return out


def next_id(kits_root: str, genre_code: str, taken_names=()) -> str:
    """The next library kit ID for this sub-genre: `PGMP012`. Never reuses a number - not one in ids.json,
    not one an Akai kit carries in the normalization record, not one a built kit's file name shows."""
    from . import mpcrecord
    reg = kitids.Registry(kits_root)
    code = kitids.code_for(genre_code, SYNTH)
    top = reg.last.get(code, 0)
    try:
        rec = mpcrecord.Record(kits_root)
        rec.load()
        names = [str(e.get("id") or "") for e in rec.entries.values()] + [str(e.get("name") or "")
                                                                         for e in rec.entries.values()]
    except (OSError, ValueError):
        names = []
    for n in list(names) + [b.name for b in scan(kits_root)] + list(taken_names):
        m = re.match(rf"^{code}(\d{{3,}})\b", n or "")
        if m:
            top = max(top, int(m.group(1)))
    kid = kitids.fmt(code, top + 1)
    reg.remember(kid, key=kid)
    reg.save()
    return kid


def program_for(kits_root: str, kind: str, name: str, song: str = "", song_label: str = "",
                genre_code: str = "") -> str:
    """Where a new kit's program goes, ID and all. A library kit is minted its ID here."""
    name = safe(name)
    if not name:
        raise BuildError("Give the kit a name")
    if kind == "songs":
        if not song:
            raise BuildError("A song kit needs its song")
        full = name if SONG_ID.match(name) and name.startswith(song) else f"{song} {name}"
    else:
        if not genre_code:
            raise BuildError("A library kit needs a genre")
        full = f"{next_id(kits_root, genre_code)} {name}"
    taken = {b.name.lower() for b in scan(kits_root)}
    if full.lower() in taken:
        raise BuildError(f"There is already a kit called {full}")
    return os.path.join(folder_for(kits_root, kind, song_label), full + EXT)


def remember(kits_root: str, program: str, pads: dict[int, Pad], **extra) -> dict:
    """Write the kit's line in the record: its pads' sample IDs and audio, how many are filled."""
    rec = load_record(kits_root)
    name = os.path.splitext(os.path.basename(program))[0]
    e = rec.get(name) or {"made": time.strftime("%Y-%m-%d %H:%M")}
    e["pads"] = {PAD_LABEL[i]: {"file": p.file, "sid": p.sid, "audio": p.audio}
                 for i, p in sorted(pads.items()) if p.file}
    e["placed"] = len(e["pads"])
    e["changed"] = time.strftime("%Y-%m-%d %H:%M")
    e.update(extra)
    rec[name] = e
    save_record(kits_root, rec)
    return e


# --------------------------------------------------------------------------------------------- sync
def card_kits_dir(card_root: str) -> str:
    return os.path.join(card_root, CARD_DIR)


def _move_pair(program: str, to_dir: str) -> None:
    os.makedirs(to_dir, exist_ok=True)
    folder = data_dir(program)
    if os.path.isdir(folder):
        shutil.move(folder, os.path.join(to_dir, os.path.basename(folder)))
    if os.path.exists(program):
        shutil.move(program, os.path.join(to_dir, os.path.basename(program)))


def _copy_pair(program: str, dest_dir: str, name: str = "") -> str:
    """Copy a program and its folder into `dest_dir` under `name`: the folder first, beside its final name and
    renamed into place, then the program the same way - so a cable pulled half-way leaves no program pointing
    at a half folder where the MPC would load it."""
    name = name or os.path.splitext(os.path.basename(program))[0]
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, name + EXT)
    dfolder = data_dir(dest)
    tmpf = dfolder + ".~sm"
    if os.path.isdir(tmpf):
        shutil.rmtree(tmpf)                     # our own half-copy from an earlier failure, nothing else
    if os.path.isdir(data_dir(program)):
        shutil.copytree(data_dir(program), tmpf)
    else:
        os.makedirs(tmpf)
    if os.path.isdir(dfolder):
        raise BuildError(f"{os.path.basename(dfolder)} is still there")
    os.replace(tmpf, dfolder)
    tmp = dest + ".~sm"
    shutil.copyfile(program, tmp)
    os.replace(tmp, dest)
    return dest


def _seen(entry: dict) -> set:
    """Every fingerprint this kit has had at a sync, either side. A copy on the MPC showing one of these is
    an OLD copy - something to send over - never a change made on the instrument."""
    sync = entry.get("sync") or {}
    return {x for x in list(sync.get("seen") or []) + [sync.get("lib"), sync.get("card")] if x}


def send(kits_root: str, built: Built, card_root: str) -> str:
    """Write the kit to the card's Kits folder. A copy already there goes to SM_TRASH first - never written
    over in place. The card must be the app's (Samples' marker): a drive letter is no proof."""
    from sm.samples.mpc import card as mpccard
    if not mpccard.is_ours(card_root):
        raise BuildError("That drive isn't the MPC card the app has set up (it has no marker).")
    dest_dir = card_kits_dir(card_root)
    there = os.path.join(dest_dir, built.name + EXT)
    if os.path.exists(there) or os.path.isdir(data_dir(there)):
        _move_pair(there, os.path.join(card_root, trash.NAME, time.strftime("%Y-%m-%d %H%M%S"), CARD_DIR))
    dest = _copy_pair(built.program, dest_dir)
    fp = fingerprint(built.program)
    rec = load_record(kits_root)
    e = rec.setdefault(built.name, {})
    seen = _seen(e) | {fp}
    e["sync"] = {"lib": fp, "card": fingerprint(dest), "card_rel": f"{CARD_DIR}/{built.name}{EXT}",
                 "when": time.strftime("%Y-%m-%d %H:%M"), "seen": sorted(seen)}
    save_record(kits_root, rec)
    return dest


def take_in(kits_root: str, built: Built | None, source: str, dest_program: str = "") -> str:
    """Bring a kit saved on the MPC into the library: the library's copy goes to its folder's Archive first,
    then the MPC's program and folder are copied in under the library's name, with the name inside set to
    match (the MPC may have saved it as `-2` after a clash). Reads `source`, never writes there."""
    target = built.program if built is not None else dest_program
    if not target:
        raise BuildError("Nowhere to put it")
    name = os.path.splitext(os.path.basename(target))[0]
    here = os.path.dirname(target)
    if os.path.exists(target):
        _move_pair(target, os.path.join(here, ARCHIVE, time.strftime("%Y-%m-%d %H%M%S")))
    got = _copy_pair(source, here, name)
    if os.path.splitext(os.path.basename(source))[0] != name:
        # the folder was copied under the library's name; the program still has to say so inside
        head, doc = load(got)
        _data(doc)["name"] = name
        dump(got, head, doc)
    pads = read_pads(got)
    lib = load_record(kits_root)
    e = lib.get(name) or {"made": time.strftime("%Y-%m-%d %H:%M")}
    e["pads"] = {PAD_LABEL[i]: {"file": p.file, "sid": p.sid, "audio": ""} for i, p in pads.items() if p.file}
    e["placed"] = len(e["pads"])
    seen = _seen(e) | {fingerprint(got), fingerprint(source)}
    e["sync"] = {"seen": sorted(seen), "lib": fingerprint(got), "card": fingerprint(source),
                 "card_rel": f"{CARD_DIR}/{name}{EXT}", "when": time.strftime("%Y-%m-%d %H:%M"),
                 "from": source}
    lib[name] = e
    save_record(kits_root, lib)
    return got


@dataclass
class Copy:
    """A program found on the MPC that is, or may be, one of the built kits."""
    path: str
    where: str                     # "card" or "internal"
    name: str                      # the kit name it answers to, suffix stripped

    @property
    def fp(self) -> str:
        return fingerprint(self.path)


def mpc_places(card_root: str = "") -> list[tuple[str, str]]:
    """[(where, folder)] to look for saved kits in: the card's Kits folder, and every drive's
    `MPC Documents\\Programs` - where the MPC saves by default (bench check 40). Read only, both."""
    out = []
    if card_root and os.path.isdir(card_kits_dir(card_root)):
        out.append(("card", card_kits_dir(card_root)))
    try:
        from sm.samples.mpc import card as mpccard
        drives = mpccard.drives()
    except Exception:  # noqa: BLE001
        drives = []
    for d in drives:
        p = os.path.join(d, "MPC Documents", "Programs")
        if os.path.isdir(p):
            out.append(("internal", p))
    return out


def find_copies(places: list[tuple[str, str]]) -> list[Copy]:
    out = []
    for where, folder in places:
        for p in _programs_in(folder):
            stem = os.path.splitext(os.path.basename(p))[0]
            out.append(Copy(p, where, SUFFIX.sub("", stem)))
    return out


@dataclass
class SyncLine:
    """One kit's question for Sync: what each side holds against the record, and what to do about it."""
    name: str
    built: Built | None
    copies: list = field(default_factory=list)
    state: str = ""                # in-step | not-sent | send | get | choose | take-in
    pick: Copy | None = None       # the MPC copy a Get would take

    @property
    def why(self) -> str:
        return {"in-step": "In step", "not-sent": "Not on the MPC yet", "send": "Changed here",
                "get": "Changed on the MPC", "choose": "Changed on both", "take-in": "Only on the MPC"}[self.state]


def plan_sync(kits_root: str, places: list[tuple[str, str]], songs=()) -> list[SyncLine]:
    """Which side moved, kit by kit. Decided by fingerprints against the record, never by dates.

    A copy on the MPC is changed when its fingerprint is neither what was last sent nor what was last taken
    in. Several changed copies (the card's and the internal drive's) are all listed; the first is offered.
    A program on the MPC whose name starts with a song's ID and that the library has never seen is offered
    as a new song kit - one built on the instrument.
    """
    rec = load_record(kits_root)
    built = {b.name: b for b in scan(kits_root)}
    copies: dict = {}
    for c in find_copies(places):
        copies.setdefault(c.name, []).append(c)
    song_ids = {s for s, _lab in songs}
    out = []
    for name, b in sorted(built.items()):
        sync = (b.entry or {}).get("sync") or {}
        mine = copies.get(name, [])
        seen = set(sync.get("seen") or []) | {sync.get("card"), sync.get("lib")}
        moved = [c for c in mine if c.fp not in seen]
        now = fingerprint(b.program)
        lib_moved = bool(sync.get("lib")) and now != sync.get("lib")
        on_card = [c for c in mine if c.where == "card"]
        if moved and lib_moved:
            state = "choose"
        elif moved:
            state = "get"
        elif not sync.get("card") and not on_card:
            state = "not-sent"
        elif not on_card or any(c.fp != now for c in on_card):
            state = "send"
        else:
            state = "in-step"
        out.append(SyncLine(name, b, mine, state, moved[0] if moved else None))
    for name, cs in sorted(copies.items()):
        if name in built:
            continue
        m = SONG_ID.match(name)
        if m and m.group(1) in song_ids:
            out.append(SyncLine(name, None, cs, "take-in", cs[0]))
    return out


# --------------------------------------------------------------------------------------------- the card's walks
def skips_on_card(root: str, here: str, dirs: list) -> list:
    """For a walk of the whole card: leave out the app's Kits folder at the card's top level. Its programs are
    built kits, already in DRUMS-3 and in the library - not Akai's kits to normalize, and its WAVs are not
    the MPC's factory content."""
    if os.path.normcase(os.path.abspath(here)) == os.path.normcase(os.path.abspath(root)):
        return [d for d in dirs if d.lower() != CARD_DIR.lower()]
    return dirs


def from_kit(path: str) -> dict[int, str]:
    """{pad index: WAV path} for an existing kit on DRUMS-3's pads - a built kit, or one of Akai's converted
    ones - so a new kit can start from it (Fill from a kit…, Make a song copy…)."""
    head, doc = load(path)
    pads = pads_of(doc)
    folders = [data_dir(path), os.path.splitext(path)[0] + "_[TrackData]", os.path.dirname(path)]
    out = {}
    for i, p in pads.items():
        if not p.file:
            continue
        for f in folders:
            cand = os.path.join(f, p.file)
            if os.path.isfile(cand):
                out[i] = cand
                break
    return out


def load_audio(src: str):
    """(float32 frames x channels, rate) for playback, from a path or bytes."""
    import soundfile as sf
    import numpy as np  # noqa: F401
    f = io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src
    data, rate = sf.read(f, dtype="float32", always_2d=True)
    return data, rate


def render(data, rate: int, pad: Pad):
    """Roughly what the MPC plays for this pad: level, pan and tune applied. Tune by resampling, which is what
    the MPC does to a one-shot too; at large intervals it will not match the instrument exactly."""
    import numpy as np
    x = data
    semis = pad.tune + pad.fine / 100.0
    if semis:
        ratio = 2 ** (semis / 12.0)
        n = max(1, int(len(x) / ratio))
        pos = np.arange(n) * ratio
        x = np.stack([np.interp(pos, np.arange(len(x)), x[:, c]) for c in range(x.shape[1])], axis=1)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    import math
    a = (min(1.0, max(0.0, pad.pan))) * math.pi / 2
    x = x * np.array([math.cos(a), math.sin(a)], dtype=np.float32) * math.sqrt(2)
    return (x * gain(pad.db - AKAI_DEFAULT_DB)).astype(np.float32)


__all__ = ["PADS", "Pad", "Built", "BuildError", "save", "scan", "send", "take_in", "plan_sync", "marker"]
