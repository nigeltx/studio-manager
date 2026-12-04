"""Syntakt kits (1.3; their own section since 1.14): one folder per kit under Studio\\Kits\\Syntakt,

    Sources\\AI\\Claude\\A02 Psybient\\kit.json    the kit: its ID, pattern slot, genre, and each track's machine
                                                 and values
    Sources\\AI\\Claude\\A02 Psybient\\A02 Psybient.pdf    its guide, opened from the app
    Sources\\AI\\Claude\\A02 Psybient\\Read\\<date time> kit.syx    as read from the Syntakt (Get from Syntakt)

Where the folder sits says where the kit came from, the same as in Patches: Sources\\AI\\Claude for the genre kits
Claude designed, Sources\\User for ones you made on the synth and saved, Songs\\<song> for a song's own
(sm/kits/library/layout.py). Before 1.14 they all lived in Patches\\Syntakt\\Kits; move.py does that move once.

All kits live in one Syntakt project, "Kits": bank A (A01–A16) is psy, B is IDM, C is techno. A pattern's program
number is its position counted from 0 (A01 = 0, B01 = 16, C16 = 47).

Reading: the Syntakt answers a request for the kit of the pattern that is selected (classic Elektron SysEx,
F0 00 20 3C 16 00, request 6A for the kit and 68 for the whole pattern). The position byte is ignored — the reply is
always the selected pattern — so the app sends a program change and waits first (Syntakt Kit Bench Test, 30 Nov 2026).

Sending (1.4, same bench test): a whole pattern sent back as message id 0x50 — the id the Syntakt itself uses for
SYSEX SEND — is accepted, and lands as the twelve machines, every value, the track relations, the FX track and the
pattern's name in one message. Sound dumps (5B) are still ignored, and CC 15 does not pick machines, so a kit the app
has read is the thing it sends. The dumps nest: a 263-byte sound block sits inside the 5,632-byte kit, which sits
inside the 31,744-byte pattern at the first sound marker less 46. So a kit can be written into the pattern that is
already in a slot, leaving that pattern's trigs alone.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
import logging
from dataclasses import dataclass, field

from sm import genres as _genres

from . import ids as kids
from . import layout as L
from . import syntaktkits as sk

log = logging.getLogger("sm.kits")

FORMAT = "studio-manager-syntakt-kit"
# 1.25: a Deluge kit is a different thing on disk — rows, not tracks — so it gets a format string of its
# own rather than a change to the Syntakt one. See the Pattern files rule in CLAUDE.md: a format string is
# the FILE's name for itself and every kit Nigel owns carries one, so they are never renamed.
from .delugekit import FORMAT as DELUGE_FORMAT, SCHEMA as DELUGE_SCHEMA
SYNTH = "syntakt"
BANKS = {"A": "Psy", "B": "IDM", "C": "Techno"}          # the Kits project's banks as they started (30 Nov 2026)
LETTERS = "ABCDEFGH"
SLOT_RX = re.compile(r"^([A-H])(0[1-9]|1[0-6])$")
YOU_ALSO = {1: "TUNE = the kick's, per song", 5: "Pick the shaker sample (SMP1)", 6: "Pick the ride sample (SMP1)",
            9: "TUNE to the song's root, per song"}


# ---------------------------------------------------------------- slots
def program(slot: str) -> int:
    """A01 -> 0, A16 -> 15, B01 -> 16 … H16 -> 127."""
    m = SLOT_RX.match(slot or "")
    if not m:
        raise ValueError(f"'{slot}' isn't a pattern slot (A01–H16)")
    return (ord(m.group(1)) - 65) * 16 + int(m.group(2)) - 1


def bank_name(slot: str) -> str:
    return BANKS.get((slot or " ")[0], "Other")


# ---------------------------------------------------------------- the kit
@dataclass
class Kit:
    slot: str
    name: str
    genre: str = ""            # the whole genre whose songs play on it, lower case ("psy chill"), or ""
    bpm: str = ""
    swing: str = ""
    feel: str = ""
    fx: str = ""
    tracks: list = field(default_factory=list)   # [{"track", "voice", "machine", "rows", "values": {label: n}, "you"}]
    folder: str = ""
    problem: str = ""
    kid: str = ""              # 1.14: its kit ID, PCSY001 — written into its kit.json and never changed
    synth: str = SYNTH         # 1.14: which instrument it plays on
    kind: str = ""             # 1.14: where it came from — factory | paid | free | user | ai | songs
    who: str = ""              # 1.14: the pack, the AI, or the song, where its source has one
    # 1.25, a Deluge kit: its delugekit.Row list, bottom row first. LAST on purpose — Kit is built
    # positionally in from_dict and the tests, so a new field in the middle silently shifts folder.
    rows: list = field(default_factory=list)

    @property
    def label(self) -> str:
        """What the kit is called in the list and what its folder is named. A Syntakt kit leads with its
        slot, because that is how it is selected; a Deluge kit has no slot, so it is just the name (1.25)."""
        return f"{self.slot} {self.name}" if self.slot else self.name

    @property
    def is_ai(self) -> bool:
        return self.kind == "ai"

    @property
    def source_label(self) -> str:
        """'AI › Claude', 'User', 'Song PG04' — where the kit came from, for the list and the details."""
        if not self.kind:
            return ""
        if self.kind == "songs":
            return f"Song {self.who}" if self.who else "Song"
        base = L.TYPE_LABEL.get(self.kind, self.kind.title())
        return f"{base} › {self.who}" if self.who else base

    @property
    def pgm(self) -> int:
        return program(self.slot)

    @property
    def pdf(self) -> str:
        """The kit's guide: the PDF named after the kit, else the newest PDF in its folder, else ''."""
        if not self.folder or not os.path.isdir(self.folder):
            return ""
        own = os.path.join(self.folder, self.label + ".pdf")
        if os.path.isfile(own):
            return own
        pdfs = [os.path.join(self.folder, n) for n in os.listdir(self.folder) if n.lower().endswith(".pdf")]
        return max(pdfs, key=os.path.getmtime) if pdfs else ""

    @property
    def code(self) -> str:
        """The genre's two letters, or '' when its genre isn't one the list knows."""
        return _genres.code_for(self.genre)

    @property
    def family(self) -> str:
        """1.12: the genre on its own — 'Psy'. A kit is a sub-genre's, and the genre is what groups them."""
        return _genres.family_of(self.code)

    @property
    def sub(self) -> str:
        """1.12: the sub-genre on its own — 'Chill'."""
        return _genres.sub_of(self.code)

    def to_dict(self) -> dict:
        """1.12 (Nigel: "The Syntakt kits need both"): the genre and the sub-genre are written out as their own
        fields beside the whole name, so a kit says which genre it belongs to without anything having to look
        its code up."""
        d = {"format": FORMAT, "schema": 2, "id": self.kid, "synth": self.synth,
             "slot": self.slot, "name": self.name, "genre": self.genre,
             "family": self.family, "sub": self.sub, "code": self.code,
             "bpm": self.bpm, "swing": self.swing, "feel": self.feel, "fx": self.fx, "tracks": self.tracks}
        if self.synth == "deluge":                 # 1.25: rows, and a format string of its own
            d.update({"format": DELUGE_FORMAT, "schema": DELUGE_SCHEMA,
                      "rows": [r.to_dict() if hasattr(r, "to_dict") else r for r in self.rows]})
            for gone in ("slot", "tracks", "swing", "feel"):
                d.pop(gone, None)
        return d


def from_dict(d: dict, folder: str = "") -> Kit:
    """Read a kit.json. Either format: the Syntakt's, which has a slot and tracks, or the Deluge's (1.25),
    which has neither and carries rows instead."""
    fmt = d.get("format")
    if fmt not in (FORMAT, DELUGE_FORMAT):
        raise ValueError("not a kit file")
    deluge = fmt == DELUGE_FORMAT
    slot = str(d.get("slot", ""))
    if not deluge:
        program(slot)
    tracks = d.get("tracks") or []
    for t in tracks:
        if not 1 <= int(t.get("track", 0)) <= 12:
            raise ValueError(f"track {t.get('track')} isn't 1–12")
    genre = str(d.get("genre", "")).strip().lower()
    fam, sub_name = str(d.get("family", "")).strip(), str(d.get("sub", "")).strip()
    if fam and sub_name:                       # 1.12: written split; the two parts are what counts
        genre = f"{fam} {sub_name}".lower()
    elif genre:                                # before 1.12, or a kit.json Claude wrote with one name
        code = _genres.code_for(genre)
        genre = _genres.GENRES.get(code, "").lower() or genre
    kit = Kit(slot, str(d.get("name", "")).strip() or slot, genre,
              str(d.get("bpm", "")), str(d.get("swing", "")), str(d.get("feel", "")), str(d.get("fx", "")),
              tracks, folder)
    kit.kid = str(d.get("id", "")).strip().upper() if kids.is_id(str(d.get("id", "")).strip().upper()) else ""
    kit.synth = str(d.get("synth", "")).strip().lower() or ("deluge" if deluge else SYNTH)
    if deluge:
        from .delugekit import row_from_dict
        kit.rows = [row_from_dict(r) for r in (d.get("rows") or [])]
    return kit


def builtin() -> list[Kit]:
    """The kits the app knows from the DRUMS-2 guide: the six psy kits in A01–A06 and IDM Ambient in B01."""
    out = []
    for g in sk.BASE:
        vals = [sk.parse(t) for t in sk.derive(g)]
        crash = dict(vals[3]); crash.update(vals[6]); vals[6] = crash       # the crash starts from the open hat
        tracks = [{"track": t[0], "voice": t[1], "machine": t[2], "rows": t[4], "values": v, "you": YOU_ALSO.get(t[0], "")}
                  for t, v in zip(sk.TRACKS, vals)]
        # 1.12: a kit keeps its own name — it is the folder on Drive and the guide PDF beside it — and what
        # changed is that its genre is now recorded split, as Psy › Chill rather than one word.
        code = _genres.code_for(g["name"])
        genre = _genres.GENRES.get(code, "").lower() or g["name"].lower()
        out.append(Kit(g["slot"], g["name"], genre, g["bpm"], g["swing"], g["feel"], g["fx"], tracks))
    return out


def messages(kit: Kit, only=None) -> list:
    """[(channel, cc, value)] for the kit's values, track 1 first. Raises KeyError/ValueError with a plain reason when
    a track names a machine or a value the app has no control change for."""
    msgs = []
    for t in kit.tracks:
        if only and t.get("track") != only:
            continue
        if t.get("machine") not in sk.SYN:
            raise KeyError(f"track {t.get('track')}: the app can't send values for the machine "
                           f"{t.get('machine') or '(none named)'} yet")
        msgs += sk.track_messages(t["track"], t["machine"], t.get("values") or {})
    return msgs


def values_text(values: dict) -> str:
    """{'TUNE': -3, 'FTYPE': 0, 'FREQ': 40} -> 'TUNE −3 · FLTR Lowpass · FREQ 40' for the kit's table."""
    out = []
    for k, x in values.items():
        if k == "FTYPE":
            out.append("FLTR " + {0: "Lowpass", 1: "Highpass"}.get(x, str(x)))
        elif k == "FDEC":
            out.append(f"FLTR env DEC {x}")
        elif k == "LEVEL":
            out.append(f"AMP VOL {x}")
        elif k == "MIX":
            out.append("MIX fully to sample 1" if x == -64 else f"MIX {x}")
        elif k == "PNCH":
            out.append("PNCH " + ("On" if x else "Off"))
        elif k == "WAV":
            out.append("WAV " + {0: "sine", 1: "asymmetric", 2: "triangle"}.get(x, str(x)))
        elif k in ("DEL", "REV"):
            out.append(f"{k} send {x}")
        elif k in ("TUNE", "ENV", "FLT1", "TUN1"):
            out.append(f"{k} {'+' if x > 0 else ''}{str(x).replace('-', '−')}")
        else:
            out.append(f"{k} {x}")
    return " · ".join(out)


# ---------------------------------------------------------------- the folder
def _safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "-", name).strip()


def folder_for(root: str, kit: Kit, kind: str = "", who: str = "") -> str:
    """Where a kit's folder goes: Sources\\<Kind>\\[who]\\<slot> <name>, or Songs\\<song>\\<slot> <name>."""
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


def seed(root: str, pdf_dir: str = "") -> list[str]:
    """Make the folders for the built-in kits that aren't in the library yet, each with its kit.json and its guide
    from pdf_dir (the PDFs that ship with the app). They are Claude's, so they go in Sources › AI › Claude
    (Nigel, 1 Dec 2026). A slot that already has a folder anywhere is left alone. -> what was added."""
    have = {k.slot for k in scan(root)}
    added = []
    for kit in builtin():
        if kit.slot in have:
            continue
        folder = save(kit, root, kind="ai", who=L.AI_WHO)
        src = os.path.join(pdf_dir, kit.label + ".pdf") if pdf_dir else ""
        if src and os.path.isfile(src):
            shutil.copyfile(src, os.path.join(folder, kit.label + ".pdf"))
        added.append(kit.label)
    return added


def _read_folder(root: str, folder: str) -> Kit | None:
    path = os.path.join(folder, "kit.json")
    if not os.path.isfile(path):
        return None
    synth, kind, who = L.where(root, folder)
    try:
        with open(path, encoding="utf-8") as f:
            kit = from_dict(json.load(f), folder)
    except (OSError, ValueError, TypeError, KeyError) as e:
        m = re.match(r"^([A-H]\d\d) (.+)$", os.path.basename(folder))
        kit = Kit(m.group(1) if m else "", m.group(2) if m else os.path.basename(folder),
                  folder=folder, problem=str(e))
    kit.kind, kit.who = kind, who
    if synth:
        kit.synth = synth
    return kit


def scan(root: str) -> list[Kit]:
    """Every kit in the library, by synth then slot. A folder whose kit.json can't be read is listed with its
    problem rather than left out, so nothing goes quietly missing.

    A kit that has no ID yet is given one and its kit.json written back — the one time the app writes into a
    source, and only to fill in what wasn't there."""
    out = []
    if not root or not os.path.isdir(root):
        return out
    for synth in L.SYNTHS:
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
    out.sort(key=lambda k: (k.synth, k.slot or "ZZZ", k.name.lower()))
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


def _same(a: Kit, b: Kit) -> bool:
    """The same kit, even when it is a second reading of it. Identity is not enough: a rescan gives new objects,
    so a kit would otherwise look like a clash with itself."""
    if a is b:
        return True
    if a.kid and b.kid:
        return a.kid == b.kid
    return bool(a.folder) and os.path.normcase(a.folder) == os.path.normcase(b.folder)


def retune(kit: Kit, root: str, slot: str = "", code: str = "", name: str = "", others=()) -> list:
    """1.16 (Nigel, 1 Dec 2026: "how do i indicate to the app which syntakt slots are assigned to which genre");
    1.17.1 (Nigel: "how do i rename a kit"): give a kit a different name, slot, genre, or any of them, and write
    it back.

    All three live in the kit's own kit.json, and the name and slot are its folder name as well, so the folder is
    renamed to match — they can never disagree. The guide PDF is named after the kit too, so it comes along.
    -> what to tell the user; raises ValueError if the slot is already another kit's, isn't a slot at all, or a
    folder of the new name is in the way."""
    # Everything is worked out and checked before the kit is touched, so a refusal leaves it exactly as it was —
    # in the file, in its folder, and in the object the window is still showing.
    slot = (slot or kit.slot or "").strip().upper()
    program(slot)                                       # raises ValueError when it isn't A01–H16
    code = (code or "").strip().upper()
    name = (name or "").strip()
    if name and not _safe(name).strip("-. "):
        raise ValueError("That name is nothing but characters a folder can't have.")
    clash = next((k for k in others if not _same(k, kit) and k.slot == slot and k.synth == kit.synth), None)
    if clash:
        raise ValueError(f"{slot} is already {clash.name}. Move that kit first, or pick another slot.")

    was_label = kit.label
    new_name = name or kit.name                         # an empty name or code means "leave that as it is"
    new_genre = (_genres.GENRES.get(code, "") or "").lower() if (code and code != kit.code) else kit.genre
    want = os.path.join(os.path.dirname(kit.folder), _safe(f"{slot} {new_name}".strip())) if kit.folder else ""
    moving = bool(want) and os.path.normcase(want) != os.path.normcase(kit.folder)
    if moving and os.path.exists(want):
        raise ValueError(f"There is already a folder called “{os.path.basename(want)}”.")

    said = []
    if new_name != kit.name:
        said.append(f"renamed to {new_name}")
    if slot != kit.slot:
        said.append(f"moved to {slot}")
    if new_genre != kit.genre:
        said.append(f"set to {_genres.label(code)}")
    kit.name, kit.slot, kit.genre = new_name, slot, new_genre
    if moving:
        _rename_guide(kit.folder, was_label, kit.label)
        shutil.move(kit.folder, want)
        kit.folder = want
    save(kit, root)
    log.info("%s: %s", kit.label, "; ".join(said) or "written back")
    return said


def _rename_guide(folder: str, was: str, now: str):
    """The kit's guide is named after the kit, so a rename takes it along. A PDF by any other name is left alone —
    the page finds it either way, and it isn't ours to rename."""
    old = os.path.join(folder, _safe(was) + ".pdf")
    new = os.path.join(folder, _safe(now) + ".pdf")
    if os.path.isfile(old) and not os.path.exists(new):
        try:
            os.replace(old, new)
        except OSError as e:
            log.warning("Couldn't rename the guide beside %s: %s", was, e)


def genre_clash(kit: Kit, code: str, others) -> str:
    """The kit that already has this genre, if another one does — the first by slot is the one the song cards
    use, so it is worth saying rather than leaving you to wonder which won."""
    code = (code or "").strip().upper()
    if not code:
        return ""
    mine = sorted((k for k in others if not _same(k, kit) and k.code == code and not k.problem),
                  key=lambda k: k.slot or "ZZZ")
    return mine[0].label if mine else ""


def bank_label(letter: str, kits) -> str:
    """What a bank of the Kits project is, taken from the kits in it (1.17.2, Nigel 1 Dec 2026: "Other slots
    under syntakt in kits should also be under their genres").

    BANKS started as a fixed A=Psy, B=IDM, C=Techno, which stopped being the whole story the moment a kit went
    into D or E — those fell into one "Other slots" heap. A bank is now named after the genres of the kits
    actually in it, so a new bank names itself and nothing is left over. A bank whose kits have no genre keeps
    the name it started with, and failing that is just its letter."""
    here = [k for k in kits if (k.slot or "")[:1] == letter]
    names = []
    for k in here:
        # the genre's family when the genre list knows it; failing that the kit's own genre words, so a kit
        # whose genre hasn't been added to the list yet still says what it is rather than nothing
        words = (k.genre or "").split()
        fam = k.family or (words[0].title() if words else "")
        if fam and fam not in names:
            names.append(fam)
    if names:
        return ", ".join(names)
    return BANKS.get(letter, letter)


def banks_in_use(kits) -> list:
    """[(letter, label, [kits])] for every bank that has kits, A to H."""
    out = []
    for letter in LETTERS:
        here = [k for k in kits if (k.slot or "")[:1] == letter]
        if here:
            out.append((letter, bank_label(letter, kits), here))
    return out


def genre_kits(kits) -> tuple[dict, dict]:
    """({slot: name}, {genre: slot}) from the kits, for the song cards (the first kit of a genre counts)."""
    names, by_genre = {}, {}
    for k in kits:
        if k.problem or not k.slot:
            continue
        names[k.slot] = k.name
        if k.genre:
            by_genre.setdefault(k.genre, k.slot)
    return names, by_genre


# ---------------------------------------------------------------- reading the Syntakt (classic Elektron SysEx)
DUMP = bytes([0xF0, 0x00, 0x20, 0x3C, 0x16, 0x00])
REQ_KIT, REQ_PATTERN = 0x6A, 0x68          # of the pattern that is selected; the reply's id is 0x10 lower
SOUND_MAGIC, SOUND_LEN = b"\xBE\xEF\xBA\xCE", 263
SEND_ID = 0x50                             # what the Syntakt's own SYSEX SEND uses, and the only id it takes back
KIT_LEN = 5632                             # a kit's decoded bytes: 46 + 12 x 263 + 26
PATTERN_LEN = 31744                        # a pattern's decoded bytes (Syntakt OS 1.41)
KIT_BEFORE_MARK = 46                       # the kit block starts this far before its first sound marker
NAME_BEFORE_KIT = 369                      # the pattern's name, 16 bytes, sits this far before the kit


class KitReadError(Exception):
    pass


def request_message(rid: int, pos: int = 0) -> bytes:
    return DUMP + bytes([rid, 0x01, 0x01, pos, 0x00, 0x00, 0x00, 0x05, 0xF7])


def valid(m: bytes) -> bool:
    """A whole dump with the right checksum and length."""
    if len(m) < 16 or not m.startswith(DUMP) or m[-1] != 0xF7:
        return False
    cs = sum(m[10:-5]) & 0x3FFF
    ln = (len(m) - 10) & 0x3FFF
    return m[-5:-3] == bytes([cs >> 7, cs & 0x7F]) and m[-3:-1] == bytes([ln >> 7, ln & 0x7F])


def unpack7(data: bytes) -> bytes:
    """Groups of 8: a byte of high bits (0x40 belongs to the first), then up to 7 data bytes."""
    out = bytearray()
    for i in range(0, len(data), 8):
        g = data[i:i + 8]
        for j, b in enumerate(g[1:]):
            out.append(b | (0x80 if g[0] & (0x40 >> j) else 0))
    return bytes(out)


def kit_sounds(m: bytes) -> tuple[str, list[str]]:
    """A kit dump -> (the kit's name, the twelve track sounds' names, track 1 first)."""
    if not valid(m):
        raise KitReadError("the Syntakt's reply was cut short or damaged")
    d = unpack7(m[10:-5])
    name = d[4:20].split(b"\0")[0].decode("latin-1").strip()
    offs = [x.start() for x in re.finditer(re.escape(SOUND_MAGIC), d)]
    if len(offs) < 12:
        raise KitReadError(f"the reply holds {len(offs)} sounds, not 12")
    return name, [d[o + 12:o + 28].split(b"\0")[0].decode("latin-1").strip() for o in offs[:12]]


def first_free_slot(kits, bank: str = "H") -> str:
    """1.17: a slot no kit is in, for one grabbed off a slot that is already somebody's. Bank H first (the
    audition bank), then anywhere — '' when every one of the 128 is taken."""
    used = {k.slot for k in kits if k.synth == "syntakt"}
    for letters in (bank, "ABCDEFGH"):
        for letter in letters:
            for n in range(1, 17):
                slot = f"{letter}{n:02d}"
                if slot not in used:
                    return slot
    return ""


def kit_payload_of(read: dict) -> bytes:
    """1.17: the kit's bytes out of a read, whichever of the two dumps it came in."""
    for key in ("kit", "pattern"):
        if read.get(key):
            try:
                return kit_payload(read[key])
            except KitReadError:
                continue
    raise KitReadError("nothing readable came back from the Syntakt")


def slot_of(pgm: int) -> str:
    """0 -> 'A01', 4 -> 'A05', 127 -> 'H16'. The inverse of program()."""
    n = int(pgm)
    if not 0 <= n <= 127:
        raise ValueError(f"{pgm} isn't a pattern position")
    return f"{chr(65 + n // 16)}{n % 16 + 1:02d}"


def position_of(message: bytes) -> int:
    """Which pattern a reply is for. 1.17: the Syntakt ignores the position in a *request* — the answer is always
    the selected pattern — but it says in its *reply* which that was, in the byte after the two ones. Proven
    against Nigel's own dumps: A01 reads 0, A05 reads 4, H16 reads 127."""
    if len(message) < 10 or not message.startswith(DUMP):
        raise KitReadError("that isn't a Syntakt dump")
    return message[9]


def read_selected(dev, timeout: float = 4.0) -> dict:
    """1.17 (Nigel: "make a pattern on the Syntakt and grab it as a kit"): read whatever pattern is selected on
    the Syntakt, without selecting anything first. Nothing on the Syntakt is changed at all.

    -> the same as read_from_syntakt, plus "slot" — which pattern it turned out to be."""
    def ask(rid):
        return dev.request(request_message(rid), lambda m: m.startswith(DUMP) and len(m) > 9 and m[6] == rid - 0x10,
                           timeout)
    k = ask(REQ_KIT)
    if k is None:
        raise KitReadError("the Syntakt didn't answer — is it connected over USB and not in a menu?")
    k = bytes(k)
    name, sounds = kit_sounds(k)
    p = ask(REQ_PATTERN)
    return {"kit": k, "pattern": bytes(p) if p is not None and valid(bytes(p)) else None,
            "kit_name": name, "sounds": sounds, "slot": slot_of(position_of(k))}


def read_from_syntakt(dev, auto_channel: int, kit: Kit, wait: float = 0.4, timeout: float = 4.0) -> dict:
    """Select the kit's pattern (program change on the auto channel) and ask the Syntakt for that pattern's kit and
    the pattern itself. -> {"kit": bytes, "pattern": bytes or None, "kit_name", "sounds": [12 names]}. Nothing on
    the Syntakt is changed except which pattern is selected."""
    dev.send([0xC0 | (auto_channel - 1), kit.pgm])
    time.sleep(wait)

    def ask(rid):
        return dev.request(request_message(rid), lambda m: m.startswith(DUMP) and len(m) > 9 and m[6] == rid - 0x10,
                           timeout)
    k = ask(REQ_KIT)
    if k is None:
        raise KitReadError("the Syntakt didn't answer — is it connected over USB and not in a menu?")
    name, sounds = kit_sounds(bytes(k))
    p = ask(REQ_PATTERN)
    return {"kit": bytes(k), "pattern": bytes(p) if p is not None and valid(bytes(p)) else None,
            "kit_name": name, "sounds": sounds, "slot": slot_of(position_of(bytes(k)))}


def pack7(data: bytes) -> bytes:
    """The inverse of unpack7: groups of 7 data bytes behind a byte of their high bits (0x40 is the first's)."""
    out = bytearray()
    for i in range(0, len(data), 7):
        g = data[i:i + 7]
        hi = 0
        for j, b in enumerate(g):
            if b & 0x80:
                hi |= 0x40 >> j
        out.append(hi)
        out.extend(b & 0x7F for b in g)
    return bytes(out)


def rebuild(msg: bytes, payload: bytes, msg_id: int = None, pos: int = None) -> bytes:
    """A dump with this decoded payload, keeping the header of `msg`, with its checksum and length put right."""
    head = bytearray(msg[:10])
    if msg_id is not None:
        head[6] = msg_id
    if pos is not None:
        head[9] = pos & 0x7F
    out = bytearray(bytes(head) + pack7(payload) + b"\x00\x00\x00\x00\xF7")
    cs = sum(out[10:-5]) & 0x3FFF
    ln = (len(out) - 10) & 0x3FFF
    out[-5:-3] = bytes([cs >> 7, cs & 0x7F])
    out[-3:-1] = bytes([ln >> 7, ln & 0x7F])
    return bytes(out)


def kit_at(payload: bytes) -> int:
    """Where the kit block starts in a decoded pattern (or 0 in a decoded kit). -1 when there is no kit in it."""
    at = payload.find(SOUND_MAGIC)
    return at - KIT_BEFORE_MARK if at >= KIT_BEFORE_MARK else (-1 if at < 0 else 0)


def kit_payload(msg: bytes) -> bytes:
    """The kit's 5,632 bytes, from either a kit dump (6A/5A) or a whole pattern (68/58/50)."""
    if not valid(msg):
        raise KitReadError("that dump is cut short or damaged")
    d = unpack7(msg[10:-5])
    at = kit_at(d)
    if at < 0:
        raise KitReadError("there is no kit in that dump")
    block = d[at:at + KIT_LEN]
    if len(block) < KIT_LEN:
        raise KitReadError(f"the kit block is {len(block)} bytes, not {KIT_LEN}")
    return block


def with_kit(pattern: bytes, source: bytes) -> bytes:
    """`pattern` carrying `source`'s kit, everything else (its trigs, its name) left as it is."""
    if not valid(pattern):
        raise KitReadError("the pattern read back from the Syntakt is cut short or damaged")
    d = bytearray(unpack7(pattern[10:-5]))
    at = kit_at(bytes(d))
    if at < 0:
        raise KitReadError("there is no kit in the pattern that is in that slot")
    d[at:at + KIT_LEN] = kit_payload(source)
    return rebuild(pattern, bytes(d), SEND_ID)


def name_in(msg: bytes) -> str:
    """The pattern's name as the dump carries it."""
    d = unpack7(msg[10:-5])
    at = kit_at(d)
    if at < NAME_BEFORE_KIT:
        return ""
    return d[at - NAME_BEFORE_KIT:at - NAME_BEFORE_KIT + 16].split(b"\0")[0].decode("latin-1", "replace").strip()


def named(pattern: bytes, name: str) -> bytes:
    """The same pattern, renamed. The name sits 369 bytes before the kit block, 16 bytes, NUL padded."""
    if not name:
        return pattern
    d = bytearray(unpack7(pattern[10:-5]))
    at = kit_at(bytes(d))
    if at < NAME_BEFORE_KIT:
        raise KitReadError("there is no name in that pattern")
    s = at - NAME_BEFORE_KIT
    d[s:s + 16] = name.encode("latin-1", "replace")[:16].ljust(16, b"\0")
    return rebuild(pattern, bytes(d), SEND_ID)


def select(dev, auto_channel: int, pgm: int, wait: float = 0.45):
    """Put the Syntakt on a pattern. Every read and write needs this first: the position byte in a dump request is
    ignored, so the Syntakt always answers with the pattern that is selected (bench test, 30 Nov 2026)."""
    dev.send([0xC0 | (auto_channel - 1), pgm])
    time.sleep(wait)


def read_pattern(dev, timeout: float = 6.0):
    """The selected pattern, or None if the Syntakt didn't answer with a whole one."""
    m = dev.request(request_message(REQ_PATTERN),
                    lambda x: x.startswith(DUMP) and len(x) > 9 and x[6] == REQ_PATTERN - 0x10, timeout)
    return bytes(m) if m is not None and valid(bytes(m)) else None


def send_pattern(dev, auto_channel: int, kit: Kit, make, check, arrived: str,
                 wait: float = 0.45, settle: float = 2.0, timeout: float = 6.0) -> dict:
    """The one way anything is written to the Syntakt. Both Send kit (1.4) and Send demo (1.5) go through here, so
    the safe steps are written once: select the slot, read what is in it, build the message from what was read,
    send, select again (a send may leave another pattern selected), read back and compare.

    make(before)          -> the message to send, built from the pattern that is in the slot
    check(sent, read)     -> (ok, how many bytes differ) — what counts as arrived for this kind of send
    arrived               -> what to say when it did
    -> {"backup", "sent", "read", "ok", "note"}. Nothing is written until the slot has been read, so the caller
    always has a backup to keep."""
    select(dev, auto_channel, kit.pgm, wait)
    before = read_pattern(dev, timeout)
    if before is None:
        raise KitReadError("the Syntakt didn't answer — is it connected over USB and not in a menu?")
    msg = make(before)
    dev.send(msg)
    time.sleep(settle)
    select(dev, auto_channel, kit.pgm, wait)
    after = read_pattern(dev, timeout)
    if after is None:
        return {"backup": before, "sent": msg, "ok": False,
                "note": "the Syntakt stopped answering after the send; nothing was lost — the pattern it had is kept "
                        "in the kit's Read folder"}
    ok, differ = check(msg, after)
    if ok:
        note = arrived
    elif unpack7(after[10:-5]) == unpack7(before[10:-5]):
        note = ("the Syntakt ignored it and the slot is unchanged — is SYSEX RECEIVE waiting "
                "(SETTINGS › SYSEX DUMP › SYSEX RECEIVE)?")
    else:
        note = f"the slot changed but is not what was sent ({differ} bytes differ)"
    return {"backup": before, "sent": msg, "read": after, "ok": ok, "note": note}


def send_to_syntakt(dev, auto_channel: int, kit: Kit, source: bytes, whole: bool = False, name: str = "",
                    wait: float = 0.45, settle: float = 2.0, timeout: float = 6.0) -> dict:
    """Put `source`'s kit into the kit's pattern on the Syntakt and check that it arrived.

    whole=False  the slot's own pattern is read, its kit replaced, and it is sent back: the trigs stay.
    whole=True   `source` is sent as it is: its kit AND its sequence land in the slot.
    -> send_pattern's result, plus named / was_named / now_named."""
    def make(before):
        msg = rebuild(source, unpack7(source[10:-5]), SEND_ID, kit.pgm) if whole else with_kit(before, source)
        return named(msg, name) if name else msg

    def check(sent, read):
        want, got = kit_payload(sent), kit_payload(read)
        return got == want, sum(a != b for a, b in zip(want, got))

    r = send_pattern(dev, auto_channel, kit, make, check,
                     "the kit is in the slot: what was read back matches what was sent, byte for byte",
                     wait, settle, timeout)
    r["was_named"] = name_in(r["backup"])
    r["now_named"] = name_in(r["read"]) if r.get("read") else ""
    r["named"] = None if not name else r["now_named"] == name
    if r["ok"] and r["named"] is False:
        r["note"] += (f". The name did not take — the slot is still called {r['now_named'] or '(no name)'}, so rename "
                      f"it on the Syntakt: SETTINGS › PATTERN › RENAME")
    return r


def keep_backup(kit: Kit, data: bytes, when=None) -> str:
    """The pattern a send replaced, kept in the kit's Read folder. Nothing there is ever overwritten."""
    stamp = time.strftime("%Y-%m-%d %H%M%S", time.localtime(when))
    folder = os.path.join(kit.folder, "Read")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{stamp} replaced pattern.syx")
    with open(path, "wb") as f:
        f.write(data)
    return path


def sendable(kit: Kit) -> dict:
    """The newest dump kept for this kit that could be sent. -> {"path", "when", "whole"} or {}."""
    folder = os.path.join(kit.folder, "Read")
    best = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return {}
    for n in sorted(names):
        if not n.endswith(".syx") or " replaced pattern" in n:
            continue
        whole = n.endswith(" pattern.syx")
        if not whole and not n.endswith(" kit.syx"):
            continue
        best = {"path": os.path.join(folder, n), "when": n[:17], "whole": whole}
    return best


def has_name(read: dict, name: str):
    """Whether what was read carries this name (the short name the kit's pattern should have), in the pattern or the
    kit. None when there is nothing to look in."""
    if not name or not read.get("kit"):
        return None
    want = name.encode("latin-1", "replace")
    return any(want in unpack7(m[10:-5]) for m in (read.get("pattern"), read.get("kit")) if m)


def keep_read(kit: Kit, read: dict, when=None) -> str:
    """Save what was read into the kit's Read folder (nothing is overwritten) and note it in reads.json. -> the folder."""
    stamp = time.strftime("%Y-%m-%d %H%M%S", time.localtime(when))
    folder = os.path.join(kit.folder, "Read")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{stamp} kit.syx"), "wb") as f:
        f.write(read["kit"])
    if read.get("pattern"):
        with open(os.path.join(folder, f"{stamp} pattern.syx"), "wb") as f:
            f.write(read["pattern"])
    log = reads(kit)
    log.append({"when": stamp, "kit_name": read.get("kit_name", ""), "sounds": read["sounds"],
                "pattern": bool(read.get("pattern")), "named": read.get("named")})
    tmp = os.path.join(folder, "reads.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=1)
    os.replace(tmp, os.path.join(folder, "reads.json"))
    return folder


def reads(kit: Kit) -> list:
    """What Get from Syntakt has kept for this kit, oldest first."""
    try:
        with open(os.path.join(kit.folder, "Read", "reads.json"), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []
