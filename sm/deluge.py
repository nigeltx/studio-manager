"""Read Deluge (spec section 7): the songs in SONGS, over USB (the Community Firmware's file commands, the same route
as the Sample Manager and Pattern Manager) or from the card in a reader. Nothing is ever written to the Deluge.

A song file lists every sample it uses (fileName / filePath), every synth and kit, and every MIDI clip with the
program it selects (midiBank / midiSub / midiPGM; 128 = NONE). Read Deluge puts these on the song's card, keeps a
dated copy of each changed song in the song's Deluge folder, and checks each MIDI clip selects the card's song copy.
"""
from __future__ import annotations

import hashlib
import html
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from sm import genres
from sm import song as S

log = logging.getLogger("sm.deluge")
TOP = "SONGS"
NONE = 128
_DECL = re.compile(rb"<\?xml[^>]*\?>")


@dataclass
class DelugeSong:
    path: str                    # SONGS/PG04.XML
    size: int
    mtime: float
    data: bytes = b""
    problem: str = ""
    samples: list = field(default_factory=list)      # card paths
    synths: list = field(default_factory=list)       # preset names of the song's synths
    kits: list = field(default_factory=list)
    midi: list = field(default_factory=list)         # {channel, bank, sub, pgm, name}

    @property
    def base(self) -> str:
        return os.path.splitext(os.path.basename(self.path))[0]

    @property
    def sid(self) -> str:
        return S.id_in(self.base)

    @property
    def hash(self) -> str:
        return hashlib.sha1(self.data).hexdigest() if self.data else ""


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parse(data: bytes, path: str = "", size: int = 0, mtime: float = 0.0) -> DelugeSong:
    ds = DelugeSong(path, size or len(data), mtime, data)
    body = _DECL.sub(b"", data)
    try:
        root = ET.fromstring(b"<deluge-file>" + body + b"</deluge-file>")   # older files have several top elements
    except ET.ParseError as e:
        ds.problem = f"Can't read the song file: {e}"
        return ds
    seen = set()
    for el in root.iter():
        for a in ("fileName", "filePath"):
            v = el.get(a)
            if v:
                p = html.unescape(v).replace("\\", "/").lstrip("/")
                if p.lower() not in seen:
                    seen.add(p.lower()); ds.samples.append(p)
        if el.tag == "fileName" and (el.text or "").strip():
            p = el.text.strip().replace("\\", "/").lstrip("/")
            if p.lower() not in seen:
                seen.add(p.lower()); ds.samples.append(p)
    inst = root.find(".//instruments")
    if inst is not None:
        for el in inst:
            if el.tag == "sound":
                ds.synths.append(el.get("presetName") or el.get("name") or "")
            elif el.tag == "kit":
                ds.kits.append(el.get("presetName") or el.get("name") or "")
    # MIDI clips (checked on Nigel's PT01, 28 Nov 2026): <instrumentClip midiChannel="15"> with the channel counted
    # from 0 (15 = channel 16); the program is in midiBank / midiSub / midiPGM, left out when it is NONE.
    for el in root.iter("instrumentClip"):
        ch = _int(el.get("midiChannel"))
        if ch is None:
            continue
        vals = {k: _int(el.get(a)) for k, a in (("bank", "midiBank"), ("sub", "midiSub"), ("pgm", "midiPGM"))}
        vals = {k: (None if v is None or v == NONE else v) for k, v in vals.items()}
        ds.midi.append({"channel": ch + 1, **vals, "name": el.get("clipName") or ""})
    return ds


# ---------------------------------------------------------------- reading
def find_cards() -> list[str]:
    roots = []
    try:
        import psutil
        for p in psutil.disk_partitions(all=False):
            r = p.mountpoint
            if os.path.isdir(os.path.join(r, TOP)) and os.path.isdir(os.path.join(r, "SAMPLES")):
                roots.append(r)
    except Exception:  # noqa: BLE001
        pass
    return roots


def read_card(root: str, progress=None, cache=None) -> list[DelugeSong]:
    base = os.path.join(root, TOP)
    if not os.path.isdir(base):
        raise FileNotFoundError(f"No SONGS folder on {root}")
    names = sorted(n for n in os.listdir(base) if n.lower().endswith(".xml"))
    out = []
    for i, n in enumerate(names):
        if progress:
            progress(i, len(names), n)
        p = os.path.join(base, n)
        st = os.stat(p)
        rel = f"{TOP}/{n}"
        data = (cache or {}).get((rel, st.st_size, st.st_mtime))
        if data is None:
            with open(p, "rb") as f:
                data = f.read()
        out.append(parse(data, rel, st.st_size, st.st_mtime))
    return out


def read_usb(progress=None, cache=None, link=None) -> list[DelugeSong]:
    from sm.usb.link import connect, fat_time
    own = link is None
    link = link or connect()
    try:
        found = []
        for it in link.listdir("/" + TOP):
            name = it.get("name", "")
            if name in (".", "..") or it.get("attr", 0) & 0x10 or not name.lower().endswith(".xml"):
                continue
            found.append((f"{TOP}/{name}", int(it.get("size", 0)), fat_time(it.get("date", 0), it.get("time", 0))))
        out = []
        for i, (rel, size, mtime) in enumerate(sorted(found)):
            if progress:
                progress(i, len(found), rel)
            data = (cache or {}).get((rel, size, mtime))
            if data is None:
                data = link.read("/" + rel)
            out.append(parse(data, rel, size, mtime))
        return out
    finally:
        if own:
            link.close_link()


def read(source: str, progress=None, cache=None):
    """→ (songs, how). source: 'usb' or a card's drive / folder."""
    if source == "usb":
        return read_usb(progress, cache), "USB"
    return read_card(source, progress, cache), f"card {source}"


# ---------------------------------------------------------------- matching and filling cards
def songs_for(files: list[DelugeSong], sid: str) -> list[DelugeSong]:
    """The Deluge songs that belong to a card: named with its ID (PG04, PG04A, PG04 anything); newest first."""
    return sorted([f for f in files if f.sid == sid], key=lambda f: (f.mtime, f.path), reverse=True)


def sample_id_for(path: str, index: list) -> str:
    """A card path → its Sample Manager ID: from the ID the card's file name starts with, else by library path."""
    from sm.studio import SAMPLE_ID
    base = os.path.basename(path)
    m = SAMPLE_ID.match(base.upper())
    if m:
        return m.group(1)
    low = base.lower()
    for s in index:
        if os.path.basename(s.get("file", "")).lower() == low:
            return s["id"]
    return ""


def apply(card, ds: DelugeSong, studio) -> list[str]:
    """Put what the Deluge song uses on the card; keep a dated copy. Returns what changed, in words."""
    said = []
    old = {s.get("path", "").lower(): s for s in card.samples()}
    new = []
    for p in ds.samples:
        line = dict(old.get(p.lower(), {}))
        line.update({"path": p, "id": sample_id_for(p, studio.samples)})
        new.append(line)
    if [s["path"] for s in new] != [s.get("path") for s in card.samples()]:
        said.append(f"{len(new)} samples")
    card.d["samples"] = new
    # the song's Deluge synths (spec 4.2): a line each, keeping what you typed (role, plays in)
    lines = [x for x in card.sounds() if x.get("synth") == "deluge"]
    have = {x.get("name", "").lower(): x for x in lines}
    for name in ds.synths:
        if not name or name.lower() in have:
            continue
        origin = next((p["id"] for p in studio.patches if p.get("synth") == "deluge"
                       and p.get("name", "").lower() == name.lower()), "")
        card.sounds().append({"synth": "deluge", "name": name, "origin": origin, "role": "", "plays_in": []})
        said.append(f"Deluge sound {name}")
    card.d["deluge"] = {"file": ds.path, "read": time.strftime("%Y-%m-%dT%H:%M"), "size": ds.size,
                        "hash": ds.hash, "midi": ds.midi, "kits": ds.kits}
    keep_copy(card, ds)
    return said


def keep_copy(card, ds: DelugeSong) -> str:
    """A dated copy of the song file in the song's Deluge folder, when it differs from the last one kept."""
    if not card.folder or not ds.data:
        return ""
    d = os.path.join(card.folder, "Deluge")
    os.makedirs(d, exist_ok=True)
    for n in sorted(os.listdir(d), reverse=True):
        if n.lower().startswith(ds.base.lower()) and n.lower().endswith(".xml"):
            try:
                with open(os.path.join(d, n), "rb") as f:
                    if f.read() == ds.data:
                        return ""
            except OSError:
                pass
            break
    when = ds.mtime if ds.mtime and ds.mtime > 631152000 else time.time()   # over USB the Deluge gives no date
    stamp = time.strftime("%Y-%m-%d %H%M", time.localtime(when))
    path = os.path.join(d, f"{ds.base} {stamp}.XML")
    with open(path, "wb") as f:
        f.write(ds.data)
    return path


def program_checks(card) -> list[str]:
    """Do the song's SUB 37 and TAKE 5 clips select the card's song copies? (spec Table 7.1)"""
    midi = (card.d.get("deluge") or {}).get("midi")
    if midi is None or not (card.d.get("deluge") or {}).get("file"):
        return []
    out = []
    for synth in ("sub37", "take5"):
        lines = card.copy_sounds(synth)
        if not lines:
            continue
        ch = genres.SYNTHS[synth]["channel"]
        clip = genres.SYNTHS[synth]["clip"]
        label = genres.synth_label(synth)
        clips = [m for m in midi if m.get("channel") == ch]
        first = lines[0]
        target = S.program_text(synth, first.get("slot")) or "its slot's program"
        if not clips:
            out.append(f"The Deluge song has no {clip} clip (MIDI channel {ch}).")
            continue
        sending = [m for m in clips if any(m.get(k) is not None for k in ("bank", "sub", "pgm"))]
        if not sending:
            out.append(f"The {clip} clip (channel {ch}) sends no program change yet. To select "
                       f"{card.copy_name(first)} when the song opens, set its MIDI program to {target}.")
            continue
        want = {}
        for line in lines:
            p = S.program_for(synth, line.get("slot"))
            if p:
                want[p] = card.copy_name(line)
        if not want:
            continue
        for m in sending:
            got = (m.get("bank"), m.get("sub"), m.get("pgm"))
            if got not in want:
                out.append(f"A {clip} clip selects Bank {_t(m.get('bank'))} · Sub {_t(m.get('sub'))} · "
                           f"Pgm {_t(m.get('pgm'))}, which is none of this song's copies.")
        p0 = S.program_for(synth, first.get("slot"))
        if p0 and not any((m.get("bank"), m.get("sub"), m.get("pgm")) == p0 for m in sending):
            out.append(f"No {clip} clip selects {card.copy_name(first)} ({target}) when the song opens.")
    return out


def _t(v):
    return "NONE" if v is None else v


def when_text(t: float) -> str:
    return time.strftime("%d %b %H:%M", time.localtime(t)) if t else "never"
