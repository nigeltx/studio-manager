"""A song card (spec section 4) and its file, PG04.song (spec section 8).

The card is kept as the JSON dict it was read from, so fields this version doesn't know are written back unchanged
(spec 8.3). 0.3 (Nigel, 28 Nov 2026): you make the song's sounds on the synths yourself — saved there under the song's
name (PT01, PT01A …) — the Patch Manager picks them up, and the card points to them. The card shows the slot each
sound is in (from the Patch Manager's last read) and the program a Deluge clip sends to select it.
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
STATUS_LABELS = {"in-progress": "In progress", "playable": "Playable", "finished": "Finished",
                 "shelved": "Shelved"}
ROLES = ["bass", "sub", "pad", "chords", "lead", "arp", "FX", "drone", "drums"]
ID_RX = re.compile(r"^([A-Z]{2})(\d{2,3})$")
ID_AT_START = re.compile(r"^([A-Z]{2}\d{2,3})(?![0-9])")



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
        """The whole genre, "Psy Chill" (1.12). A card written before the split says "psychill"; it means the
        same thing, and the card shows what the app calls it today (spec 3.2)."""
        code = self.genre_code
        return genres.GENRES.get(code, "") or self.d.get("genre", "")

    @property
    def genre_code(self) -> str:
        """1.12: every song has a genre and a sub-genre, and the two letters of its own ID are them. The ID is
        the truth — PC04 is Psy › Chill whatever the card's own fields say — and the fields are what a song
        with no ID yet, or one of an older series like PS01, falls back on."""
        code = (self.sid or "")[:2].upper()
        if code in genres.SUBS:
            return code
        fam, sub = self.d.get("genre", ""), self.d.get("subgenre", "")
        return genres.code_for(f"{fam} {sub}".strip() or fam)

    @property
    def genre_family(self) -> str:
        """The genre on its own: "Psy"."""
        return genres.family_of(self.genre_code) or self.d.get("genre", "")

    @property
    def subgenre(self) -> str:
        """The sub-genre on its own: "Chill"."""
        return genres.sub_of(self.genre_code) or self.d.get("subgenre", "")

    def set_genre(self, code: str):
        """Give the song a genre and a sub-genre, and write both into the card so it says so in words as well
        as in its ID (1.12, Nigel: "Every song needs to be able to have a genre and sub-genre")."""
        self.d["genre"] = genres.family_of(code) or self.d.get("genre", "")
        self.d["subgenre"] = genres.sub_of(code)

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

    def patterns(self) -> list[dict]:
        """1.1 (spec 4.3, 8.3): the patterns the song uses, by ID: [{"id": "PG04 DR", "from": "PGDR007"},
        {"id": "PGBS012"}]. Song copies first."""
        return self.d.setdefault("patterns", [])

    def add_pattern(self, pid: str, origin: str = "") -> bool:
        if any(x.get("id") == pid for x in self.patterns()):
            return False
        line = {"id": pid}
        if origin:
            line["from"] = origin
        ps = self.patterns()
        if is_copy_id(pid):                         # song copies first
            k = sum(1 for x in ps if is_copy_id(x.get("id", "")))
            ps.insert(k, line)
        else:
            ps.append(line)
        return True

    def remove_pattern(self, pid: str) -> bool:
        before = len(self.patterns())
        self.d["patterns"] = [x for x in self.patterns() if x.get("id") != pid]
        return len(self.d["patterns"]) != before

    def arrangement(self) -> list[list]:
        return self.d.setdefault("arrangement", [])

    def section_names(self) -> dict:
        return self.d.setdefault("section_names", {})

    def section_label(self, sec: str) -> str:
        return self.section_names().get(sec, sec)

    @property
    def kit(self) -> str:
        """The song's kit, as a Deluge kit ID — PGDL001 (1.26, Nigel: *the kit will now reference a Deluge
        kit*). Before 1.26 this was another machine's pattern slot under a `syntakt` key; that key is left in the
        file untouched and unread, the way every unknown field on a card is."""
        return str((self.d.get("kit") or {}).get("id", "") or "").strip().upper()

    def set_kit(self, kid: str):
        self.d["kit"] = {"id": (kid or "").strip().upper()} if kid else {}

    def key_text(self) -> str:
        k = self.d.get("key") or {}
        return f"{k.get('root', '')} {k.get('scale', '')}".strip()

    def uses(self) -> set[str]:
        """Every library ID on the card: patches, samples, patterns (and the 'from' of song copies)."""
        out = {s.get("origin", "") for s in self.sounds()} | {s.get("id", "") for s in self.samples()}
        out |= {x.get("id", "") for x in self.patterns()} | {x.get("from", "") for x in self.patterns()}
        out |= {s.get("from", "") for s in self.samples()} | {s.get("from", "") for s in self.sounds()}
        return {x for x in out if x}

    def setup_line(self) -> str:
        """What to do before playing: the Deluge song, and the MPC kit it plays. The synths follow the Deluge
        song's program changes, which you set on its MIDI clips from the numbers on the card.

        1.48: the kit's NAME when the MPC project has been read, because "MPC kit TPMP019 Glory D#m 126" can
        be found on the instrument by eye and "TPMP019" has to be looked up. The bare ID is the fallback.
        """
        dl = (self.d.get("deluge") or {}).get("file", "")
        parts = [f"open Deluge song {os.path.splitext(os.path.basename(dl))[0] if dl else self.sid}"]
        named = ((self.d.get("mpc") or {}).get("kit") or {}).get("name")
        if named or self.kit:
            parts.append(f"MPC kit {named or self.kit}")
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
    """A new card. `genre` may be the whole name ("Psy Chill") or a code; the card keeps the genre and the
    sub-genre as two fields of its own (1.12), and its ID carries the same two letters."""
    code = genre if genre in genres.SUBS else genres.code_for(genre)
    code = code or (sid or "")[:2].upper()
    fam, sub = genres.family_of(code), genres.sub_of(code)
    return Song({"format": FORMAT, "schema": 1, "id": sid, "name": name,
                 "genre": fam or genre, "subgenre": sub, "status": "in-progress",
                 "patterns": [], "bpm": None, "key": {}, "swing": None, "arrangement": [], "section_names": {},
                 "kit": {},                    # 1.26: a Deluge kit's ID, once one has been read for this song
                 "sounds": [],
                 "deluge": {}, "samples": [], "mix": {"cq_scene": "", "notes": ""}, "recordings": [],
                 "from": None, "rating": 0, "tags": [], "notes": "", "started": time.strftime("%Y-%m-%d")})


def is_copy_id(pid: str) -> bool:
    """'PG04 DR', 'PG04 DR2' — a song copy of a pattern (1.1)."""
    return bool(re.match(r"^[A-Z]{2}\d{2} [A-Z]{2}\d*$", pid or ""))


def from_set(pset: dict, sid: str | None = None) -> Song:
    """A new card from a pattern set's JSON (spec 11.2 Make song): ID, name, key, tempo, swing, arrangement, kit."""
    s = new(sid or pset["id"], pset.get("name", ""), pset.get("genre", ""))
    s.d["set"] = {"id": pset["id"], "revision": pset.get("revision", 1)}
    s.d["bpm"] = pset.get("bpm")
    s.d["key"] = dict(pset.get("key") or {})
    s.d["swing"] = pset.get("swing")
    s.d["arrangement"] = [list(a) for a in pset.get("arrangement") or []]
    s.d["section_names"] = {x["id"]: x.get("name", x["id"]) for x in pset.get("sections") or [] if "id" in x}
    return s


# ---------------------------------------------------------------- slots and programs
def tidy_bpm(bpm):
    """A tempo as the card should hold it: 143 stays a whole number, 143.75 keeps its decimals (1.47).

    The Deluge keeps its tempo as a tick length, so reading one gives a float even when the song is at a
    round 143 - and "143.0 BPM" on a song sheet reads like a measurement rather than a tempo. Both the card's
    own field and Read Deluge go through here, so the file never holds one shape in one case and the other in
    the other. 0 and None come back as None: the card has no tempo, rather than a tempo of nothing."""
    try:
        v = float(bpm or 0)
    except (TypeError, ValueError):
        return None
    if not v:
        return None
    return int(v) if v.is_integer() else round(v, 2)


def slot_text(synth: str, slot) -> str:
    if not slot:
        return ""
    b, n = slot
    if synth == "take5":
        return f"U{b}-{n:02d}"
    if synth == "iridium":                           # 1.67: one run of numbered slots, as the Load page shows them
        return str(n)
    return f"{b}-{n:02d}"


def parse_slot(synth: str, text: str):
    if synth == "iridium":                           # 1.67: Patches records an Iridium slot as its plain number
        m = re.match(r"^\s*(\d{1,4})\s*$", text or "")
        n = int(m.group(1)) if m else 0
        return [0, n] if 1 <= n <= 9999 else None
    m = re.match(r"^\s*U?(\d{1,2})\s*-\s*(\d{1,2})\s*$", (text or "").upper())
    if not m:
        return None
    b, n = int(m.group(1)), int(m.group(2))
    if not (1 <= b <= 16 and 1 <= n <= 16):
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


def remove_section(card: "Song", section: str, pids=()) -> bool:
    """Take a section out of a card (1.61): the pattern lines for `pids` and every arrangement entry whose
    name is the section (`Intro`, or 1.60's `Intro A`). -> whether anything changed. A line for a clip that
    matched nothing stays: the clips are still in the Deluge song, so the next Read Deluge would only put it
    back. The card's other sections, and its sounds' "plays in", are left alone."""
    want = (section or "").strip().lower()
    if not want:
        return False
    pids = set(pids or ())
    changed = False
    keep = []
    for x in card.patterns():
        if x.get("id") in pids:
            changed = True
            continue
        keep.append(x)
    if changed:
        card.d["patterns"] = keep
    names = card.section_names()
    def is_it(sec_id):
        name = (names.get(sec_id) or sec_id or "").strip().lower()
        bits = name.split()
        return name == want or (len(bits) == 2 and bits[0] == want and len(bits[1]) <= 2 and bits[1].isalpha())
    arr = card.arrangement()
    left = [a for a in arr if not is_it(a[0])]
    if len(left) != len(arr):
        gone = {a[0] for a in arr if is_it(a[0])}
        card.d["arrangement"] = left
        for k in gone:
            names.pop(k, None)
        changed = True
    return changed
