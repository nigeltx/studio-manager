"""A song card (spec section 4) and its file, PG04.song (spec section 8).

The card is kept as the JSON dict it was read from, so fields this version doesn't know are written back unchanged
(spec 8.3). The helpers here work out what the card shows but doesn't store: the song copies' names (PG04, or PG04A,
PG04B …), the slot each copy should go to, the program the Deluge clip sends to select it, and the run sheet.
"""
from __future__ import annotations

import copy
import json
import os
import re
import time

from sm import genres

FORMAT = "studio-manager-song"
EXT = ".song"
STATUSES = ["in-progress", "playable", "finished", "shelved"]
STATUS_LABELS = {"sketch": "Sketch", "in-progress": "In progress", "playable": "Playable", "finished": "Finished",
                 "shelved": "Shelved"}
ROLES = ["bass", "sub", "pad", "chords", "lead", "arp", "FX", "drone", "drums"]
ID_RX = re.compile(r"^([A-Z]{2})(\d{2,3})$")
ID_AT_START = re.compile(r"^([A-Z]{2}\d{2,3})(?![0-9])")

# names a synth's blank sound goes by; a slot holding one counts as free (spec 5.2)
BLANK_NAMES = {"basic program", "init preset", "init", "init program", "initial program"}


class SongError(ValueError):
    pass


def split_id(sid: str):
    m = ID_RX.match(sid or "")
    return (m.group(1), int(m.group(2))) if m else (None, None)


def fmt_id(code: str, num: int) -> str:
    return f"{code}{num:02d}"


def id_in(name: str) -> str:
    """'PG04 Ember Gate' → 'PG04'; 'PG04A' → 'PG04'; 'SONG001' → ''."""
    m = ID_AT_START.match((name or "").strip().upper())
    if not m:
        return ""
    sid = m.group(1)
    code, _ = split_id(sid)
    return sid if code and (genres.genre_for(code) or code.isalpha()) else ""


class Song:
    def __init__(self, data: dict, path: str = ""):
        self.d = data
        self.path = path            # the .song file, '' until saved

    # ---------------------------------------------------------------- basic fields
    @property
    def sid(self) -> str:
        return self.d.get("id", "")

    @property
    def name(self) -> str:
        return self.d.get("name", "")

    @property
    def genre(self) -> str:
        return self.d.get("genre", "")

    @property
    def status(self) -> str:
        return self.d.get("status", "in-progress")

    @property
    def label(self) -> str:
        return f"{self.sid} {self.name}".strip()

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path) if self.path else ""

    def sounds(self) -> list[dict]:
        return self.d.setdefault("sounds", [])

    def samples(self) -> list[dict]:
        return self.d.setdefault("samples", [])

    def arrangement(self) -> list[list]:
        return self.d.setdefault("arrangement", [])

    def section_names(self) -> dict:
        return self.d.setdefault("section_names", {})

    def section_label(self, sec: str) -> str:
        return self.section_names().get(sec, sec)

    @property
    def kit(self) -> str:
        return (self.d.get("syntakt") or {}).get("kit", "")

    def key_text(self) -> str:
        k = self.d.get("key") or {}
        return f"{k.get('root', '')} {k.get('scale', '')}".strip()

    def uses(self) -> set[str]:
        """Every library ID on the card: patches, samples, the set."""
        out = {s.get("origin", "") for s in self.sounds()} | {s.get("id", "") for s in self.samples()}
        if (self.d.get("set") or {}).get("id"):
            out.add(self.d["set"]["id"])
        return {x for x in out if x}

    # ---------------------------------------------------------------- song copies
    def copy_sounds(self, synth: str) -> list[dict]:
        """The sound lines on a synth that get a song copy, in the order they first play (spec 3.6)."""
        lines = [s for s in self.sounds() if s.get("synth") == synth]
        order = [a[0] for a in self.arrangement()]

        def first(s):
            idx = [order.index(x) for x in s.get("plays_in", []) if x in order]
            return min(idx) if idx else len(order)
        return sorted(lines, key=lambda s: (first(s), self.sounds().index(s)))

    def copy_name(self, line: dict) -> str:
        """PG04 for the only sound on its synth; PG04A, PG04B … when there are more."""
        synth = line.get("synth")
        if not genres.SYNTHS.get(synth, {}).get("copies"):
            return ""
        lines = self.copy_sounds(synth)
        if len(lines) <= 1:
            return self.sid
        return self.sid + "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[lines.index(line)]

    def refresh_names(self):
        for s in self.sounds():
            n = self.copy_name(s)
            if n:
                s["name"] = n

    # ---------------------------------------------------------------- run sheet (spec 4.4)
    def run_sheet(self) -> tuple[list[dict], list[str]]:
        """→ (rows, warnings). Rows: {where, bar, synth, name, program, sent_by}."""
        rows, warns = [], []
        order = self.arrangement()
        bar = 1
        current = {}
        for synth in ("sub37", "take5"):
            lines = self.copy_sounds(synth)
            if lines:
                current[synth] = lines[0]
                rows.append({"where": "Song opened", "bar": 1, "synth": synth, "name": self.copy_name(lines[0]),
                             "program": program_text(synth, lines[0].get("slot")),
                             "sent_by": f"{genres.SYNTHS[synth]['clip']} clip"})
        for sec, bars in order:
            for synth in ("sub37", "take5"):
                here = [s for s in self.copy_sounds(synth) if sec in s.get("plays_in", [])]
                if len(here) > 1:
                    warns.append(f"{genres.synth_label(synth)} has {len(here)} sounds in {self.section_label(sec)} "
                                 f"({', '.join(self.copy_name(s) for s in here)}) but can play only one at a time. "
                                 "Move one part to the Deluge or another synth.")
                if here and current.get(synth) is not here[0]:
                    current[synth] = here[0]
                    rows.append({"where": self.section_label(sec), "bar": bar, "synth": synth,
                                 "name": self.copy_name(here[0]), "program": program_text(synth, here[0].get("slot")),
                                 "sent_by": f"a {genres.SYNTHS[synth]['clip']} clip starting at bar {bar}"})
            try:
                bar += int(bars)
            except (TypeError, ValueError):
                pass
        if self.kit:
            rows.append({"where": "By hand", "bar": 0, "synth": "syntakt", "name": f"pattern {genres.kit_label(self.kit)}",
                         "program": "", "sent_by": "You"})
        return rows, warns

    def setup_line(self) -> str:
        parts = []
        dl = (self.d.get("deluge") or {}).get("file", "")
        parts.append(f"open Deluge song {os.path.splitext(os.path.basename(dl))[0] if dl else self.sid}")
        for synth in ("sub37", "take5"):
            lines = self.copy_sounds(synth)
            if lines:
                parts.append(f"{genres.synth_label(synth)} {self.copy_name(lines[0])}")
        if self.kit:
            parts.append(f"Syntakt pattern {genres.kit_label(self.kit)} by hand")
        return " · ".join(parts)

    # ---------------------------------------------------------------- file
    def to_json(self) -> str:
        d = dict(self.d)
        d["format"], d["schema"] = FORMAT, d.get("schema", 1)
        return json.dumps(d, indent=1, ensure_ascii=False)

    def save(self, path: str | None = None):
        path = path or self.path
        if not path:
            raise SongError("The song has no file yet")
        self.d["changed"] = time.strftime("%Y-%m-%dT%H:%M")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(self.to_json())
        os.replace(tmp, path)
        self.path = path

    def clone(self) -> "Song":
        return Song(copy.deepcopy(self.d), "")


def load(path: str) -> Song:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError) as e:
        raise SongError(f"Can't read {os.path.basename(path)}: {e}") from e
    if not isinstance(d, dict) or d.get("format") != FORMAT:
        raise SongError(f"{os.path.basename(path)} is not a Studio Manager song file")
    if not split_id(d.get("id", ""))[0]:
        raise SongError(f"{os.path.basename(path)} has no song ID")
    return Song(d, path)


def new(sid: str, name: str, genre: str) -> Song:
    return Song({"format": FORMAT, "schema": 1, "id": sid, "name": name, "genre": genre, "status": "in-progress",
                 "set": None, "bpm": None, "key": {}, "swing": None, "arrangement": [], "section_names": {},
                 "syntakt": {"kit": genres.kit_for(genre), "played_by": "SYNTAKT"}, "sounds": [],
                 "deluge": {}, "samples": [], "mix": {"cq_scene": "", "notes": ""}, "recordings": [],
                 "from": None, "rating": 0, "tags": [], "notes": "", "started": time.strftime("%Y-%m-%d")})


def from_set(pset: dict, sid: str | None = None) -> Song:
    """A new card from a pattern set's JSON (spec 11.2 Make song): ID, name, key, tempo, swing, arrangement, kit."""
    s = new(sid or pset["id"], pset.get("name", ""), pset.get("genre", ""))
    s.d["set"] = {"id": pset["id"], "revision": pset.get("revision", 1)}
    s.d["bpm"] = pset.get("bpm")
    s.d["key"] = dict(pset.get("key") or {})
    s.d["swing"] = pset.get("swing")
    s.d["arrangement"] = [list(a) for a in pset.get("arrangement") or []]
    s.d["section_names"] = {x["id"]: x.get("name", x["id"]) for x in pset.get("sections") or [] if "id" in x}
    kit = pset.get("drum_kit") or genres.kit_for(pset.get("genre", ""))
    s.d["syntakt"] = {"kit": kit, "played_by": "SYNTAKT"}
    return s


# ---------------------------------------------------------------- slots and programs
def slot_text(synth: str, slot) -> str:
    if not slot:
        return ""
    b, n = slot
    if synth == "take5":
        return f"U{b}-{n:02d}"
    return f"{b}-{n:02d}"


def parse_slot(synth: str, text: str):
    m = re.match(r"^\s*U?(\d{1,2})\s*-\s*(\d{1,2})\s*$", (text or "").upper())
    if not m:
        return None
    b, n = int(m.group(1)), int(m.group(2))
    if not (1 <= b <= 16 and 1 <= n <= 16):
        return None
    if synth == "sub37" and b < 10:          # banks 1–9 are the Sub 37's factory presets
        return None
    return [b, n]


def program_for(synth: str, slot):
    """What the Deluge's MIDI clip must send to select a slot: (bank, sub-bank, program) as the Deluge's menu shows
    them, None for NONE.
    Take 5: user bank U1–U16 is Sub 0–15, program 0–15 (proven 27 Nov 2026).
    Sub 37: the 256 presets count straight through in two halves of 128 — Sub 0 for 1-01 … 8-16, Sub 1 for 9-01 …
    16-16, program 0–127 within the half (proven 28 Nov 2026: Sub 1 Pgm 127 = 16-16, Sub 12 Pgm 3 = 9-04)."""
    if not slot:
        return None
    b, n = slot
    if synth == "take5":
        return (None, b - 1, n - 1)
    if synth == "sub37":
        i = (b - 1) * 16 + (n - 1)                     # 0–255
        return (None, i // 128, i % 128)
    return None


def program_text(synth: str, slot) -> str:
    p = program_for(synth, slot)
    if p is None:
        return ""
    bank, sub, pgm = p
    return f"Bank {'NONE' if bank is None else bank} · Sub {sub} · Pgm {pgm}"


def slot_order(synth: str, lowest=None):
    """Song slots from the top down (spec 5.2). Take 5: U16-15 down, never U16-16 (the init). Sub 37: 16-16 down."""
    if synth == "take5":
        low = lowest or [9, 1]
        for b in range(16, 0, -1):
            for n in range(16, 0, -1):
                if [b, n] == [16, 16]:
                    continue
                if [b, n] < low:
                    return
                yield [b, n]
    elif synth == "sub37":
        low = lowest or [13, 1]
        for b in range(16, 9, -1):
            for n in range(16, 0, -1):
                if [b, n] < low:
                    return
                yield [b, n]


def plan_slot(synth: str, taken: set, occupied: dict, sid: str):
    """The next free song slot: not used by another card (taken = {(b, n)}) and not holding a sound of yours per the
    Patch Manager's last read (occupied = {(b, n): name}); a blank or this song's own copy counts as free."""
    for b, n in slot_order(synth):
        if (b, n) in taken:
            continue
        name = (occupied.get((b, n)) or "").strip()
        if name and name.lower() not in BLANK_NAMES and id_in(name) != sid:
            continue
        return [b, n]
    return None
