"""The Deluge's kits for an outside drum machine (1.64).

Nigel, 16 Dec 2026: *I'm using the syntakt as a substitute for the mpc at the moment. I indeed need the mapping
kept in the app*, and of the two ways offered, the one that also has the app WRITE the Deluge kit.

A drum pattern is sent in DRUMS-3 whatever plays it. What decides the sound is the kit loaded on the Deluge:
seventeen MIDI rows in DRUMS-3's order (kick at the bottom, the rumble on top), each sending one note on one
channel. For the MPC that note is the pad's own, 36 to 52. For the Syntakt it is the TRACK's trigger note,
0 to 11, taken from the Syntakt standard in `sm/patterns/standards.py` - so the sixteen voices fold onto twelve
tracks in the kit, and no pattern needs a second file. Swapping drum machines is loading the other kit.

The Tonverk (1.74) is two tracks that answer the same eight notes, so its rows go out on TWO channels: the one
chosen for track 1, and the next one up for track 2 (`row_channels`).

How a kit is written is the Patterns send's own machinery (`sm/patterns/send.py`), not a second copy of it:
the file goes to a temporary name, is read back byte for byte, and only then takes its real name; a kit that
was already there goes to SM_TRASH at the top of the card, never deleted; Undo puts it back, and refuses when
the Deluge has changed the file since. The history is `Kits\\_Studio Manager\\deluge-kits.json`.

The rows are built from a MIDI row his Deluge wrote (`sm/data/deluge-midi-kit.XML`, the kit off his card that
`tests/data/kits/Mpc.XML` captures), so every setting the firmware puts on a row is the firmware's own; only the
name, channel and note change - the same way `tools/drums3/drums3.py` built the MPC kit on 12 Dec 2026.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time

from sm import marker
from sm.patterns import send
from sm.patterns import standards as S

FROM = "DRUMS-3"                          # the rows every kit has: the patterns are written and sent in it
TEMPLATE = "deluge-midi-kit.XML"
HISTORY = "deluge-kits.json"

# The drum machines a Deluge kit can be written for. `standard` says which note each DRUMS-3 voice sends; the
# channel is the standard's own when it has one (the Syntakt's is 10, Nigel's choice), else the one here.
KITS = {
    "Tonverk": {"standard": "Tonverk", "file": "KITS/TONVERK.XML", "channel": 10,
                "about": "Two Tonverk tracks of eight sounds each. Both answer the same eight notes (60-72), so each "
                         "track has its own MIDI channel. Kick 2 plays Perc/FX 4's sound."},
    "MPC": {"standard": "DRUMS-3", "file": "KITS/Mpc.XML", "channel": 10,
            "about": "The MPC's pads A01-A16 and B01: notes 36-52, one row per pad."},
    "Syntakt": {"standard": "Syntakt", "file": "KITS/SYNTAKT.XML", "channel": 10,
                "about": "The Syntakt's twelve tracks: notes 0-11. Voices that share a track send the same note."},
}

# Row names as the Deluge shows them. Short, because the Deluge's display is.
ROW_NAMES = {"kick": "Kick", "snare": "Snare", "chat": "Closed hat", "ohat": "Open hat", "rim": "Rim",
             "clap": "Clap", "ride": "Ride", "crash": "Crash", "shaker": "Shaker", "toml": "Tom 1",
             "tomm": "Tom 2", "tomh": "Tom 3", "perc": "Perc 1", "perc2": "Perc 2", "perc3": "Perc 3",
             "perc4": "Perc 4", "kick2": "Kick 2"}

_MIDI_ROW = re.compile(r"\t\t<midiOutput\b.*?</midiOutput>\n", re.S)
_SOURCES = re.compile(r"(<soundSources>\n)(.*?)(\t</soundSources>)", re.S)


class KitError(ValueError):
    pass


def template_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    p = os.path.normpath(os.path.join(here, "..", "..", "data", TEMPLATE))
    if os.path.exists(p):
        return p
    return os.path.join(getattr(sys, "_MEIPASS", ""), "sm", "data", TEMPLATE)


def channel_of(name: str, stds: dict) -> int:
    std = stds.get(KITS[name]["standard"]) or {}
    return int(std.get("channel") or KITS[name]["channel"])


def rows(name: str, stds: dict) -> list:
    """[(row 1-based, voice, row name, place)], bottom row first: DRUMS-3's seventeen rows, each with the place the
    drum machine wants for that voice - its note, except on the Tonverk (`standards.sends`). A voice the machine's standard cannot place stops the kit, with its
    name - a row sending a guessed note would play the wrong drum, which is worse than no kit."""
    if name not in KITS:
        raise KitError(f"There is no Deluge kit called {name}.")
    order = S.row_names(stds[FROM])
    std = stds.get(KITS[name]["standard"])
    if std is None:
        raise KitError(f"The {KITS[name]['standard']} standard isn't in the registry.")
    out, lost = [], []
    for i, v in enumerate(order):
        note = S.place(std, v)
        if not isinstance(note, int) or not 0 <= note <= 127:
            lost.append(S.VOICE_LABELS.get(v, v))
            continue
        out.append((i + 1, v, ROW_NAMES.get(v, S.VOICE_LABELS.get(v, v)), note))
    if lost:
        raise KitError(f"{KITS[name]['standard']} has no note for: {', '.join(lost)}. Give each one a place on "
                       "the mapping card (Patterns › Mappings…) first.")
    return out


def row_channels(name: str, stds: dict, channel: int | None = None) -> list:
    """[(MIDI channel, note)] for each of `rows`, channels counted from 1. A machine played on one channel sends
    every row there; the Tonverk's second track is on the next channel up."""
    std = stds[KITS[name]["standard"]]
    ch = int(channel if channel is not None else channel_of(name, stds))
    last = ch + S.tracks(std) - 1
    if ch < 1 or last > 16:
        raise KitError(f"MIDI channel {last if ch >= 1 else ch} doesn't exist: 1 to 16."
                       + (f" The {name} uses {S.tracks(std)} channels in a row." if S.tracks(std) > 1 else ""))
    out = []
    for _row, _v, _label, at in rows(name, stds):
        track, _sound, note = S.sends(std, at)
        out.append((ch + track, note))
    return out


def kit_xml(name: str, stds: dict, channel: int | None = None, template: str = "") -> str:
    """The Deluge kit file. `channel` counts from 1, as the Deluge and the Dispatch show it; the file counts
    from 0 (`<midiOutput channel="9">` is channel 10)."""
    where = row_channels(name, stds, channel)
    with open(template or template_path(), encoding="utf-8") as f:
        xml = f.read()
    found = _MIDI_ROW.findall(xml)
    m = _SOURCES.search(xml)
    if not found or not m:
        raise KitError("The kit template has no MIDI row to copy.")
    proto = found[0]
    out = []
    for (_row, _v, label, _at), (ch, note) in zip(rows(name, stds), where):
        r = re.sub(r'name="[^"]*"', f'name="{label}"', proto, count=1)
        r = re.sub(r'channel="\d+"', f'channel="{ch - 1}"', r, count=1)
        r = re.sub(r'note="\d+"', f'note="{note}"', r, count=1)
        out.append(r)
    new = xml[:m.start(2)] + "".join(out) + xml[m.end(2):]
    return re.sub(r"<selectedDrumIndex>\d+</selectedDrumIndex>", "<selectedDrumIndex>0</selectedDrumIndex>", new)


def sha(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def plan(name: str, data: bytes, target) -> send.Plan:
    """One line: new, replace, or up to date. Read against what is on the Deluge NOW."""
    rel = KITS[name]["file"]
    label = f"{name} kit"
    if target.exists(rel):
        if target.read(rel) == data:
            ln = send.Line("uptodate", name, label, rel, note="the Deluge already has this kit", tick=False,
                           hash=sha(data))
        else:
            ln = send.Line("replace", name, label, rel, old=rel, data=data, hash=sha(data),
                           note="the kit there now goes to SM_TRASH")
    else:
        ln = send.Line("new", name, label, rel, data=data, hash=sha(data))
    return send.Plan(lines=[ln], how=getattr(target, "how", ""), standards=[KITS[name]["standard"]])


def write(p: send.Plan, target, kits_root: str = "") -> send.Plan:
    """Carry it out and keep a record, which is what Undo reads."""
    send.apply(p, target)
    if kits_root and any(ln.result == "done" for ln in p.lines):
        rec = send.record(p)
        hist = history(kits_root)
        hist.insert(0, rec)
        _save(kits_root, hist)
    return p


# ------------------------------------------------------------------ history and undo
def _file(kits_root: str) -> str:
    return os.path.join(kits_root, marker.NAME, HISTORY)


def history(kits_root: str) -> list:
    try:
        with open(_file(kits_root), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _save(kits_root: str, hist: list) -> None:
    p = _file(kits_root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(hist, f, indent=2)
    os.replace(tmp, p)


def last_write(kits_root: str):
    """The newest write that has not been undone, or None."""
    for rec in history(kits_root):
        if not rec.get("undone"):
            return rec
    return None


def undo(kits_root: str, target) -> list:
    """Put the last write back: a new kit goes to SM_TRASH, a replaced one comes back out of it. A file the
    Deluge has changed since (a kit edited and saved on the instrument) is left alone and said so."""
    hist = history(kits_root)
    rec = next((r for r in hist if not r.get("undone")), None)
    if rec is None:
        return []
    steps = send.undo_plan(rec)
    files = []
    for s in steps:
        if target.exists(s["src"]):
            files.append({"path": s["src"], "hash": sha(target.read(s["src"]))})
    send.apply_undo(steps, target, files)
    if steps and all(s.get("result") == "done" for s in steps):
        rec["undone"] = time.time()
        _save(kits_root, hist)
    return steps
