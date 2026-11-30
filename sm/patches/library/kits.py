"""Syntakt genre kits as a library (1.3, Nigel 30 Nov 2026): one folder per kit in Studio\\Patches\\Syntakt\\Kits,

    Kits\\A02 Psybient\\kit.json            the kit: its pattern slot, genre, and each track's machine and values
    Kits\\A02 Psybient\\A02 Psybient.pdf    its guide, opened from the app
    Kits\\A02 Psybient\\Read\\<date time> kit.syx     the kit as read from the Syntakt (Get from Syntakt)

All kits live in one Syntakt project, "Kits": bank A (A01–A16) is psy, B is IDM, C is techno. A pattern's program
number is its position counted from 0 (A01 = 0, B01 = 16, C16 = 47).

Sending: the values in kit.json go to the selected pattern as control changes (syntaktkits.track_messages); machines
are picked by hand and the pattern is saved on the Syntakt. Reading: the Syntakt answers a request for the kit of the
pattern that is selected (classic Elektron SysEx, F0 00 20 3C 16 00, request 6A at position 0 — Syntakt Track Bench
Test, 19 Nov 2026): twelve sounds of 263 bytes with their names. The Syntakt ignores sound dumps sent to it (same
test), so a kit that was read is kept as a record and can't be sent back as it is.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field

from . import syntaktkits as sk

FORMAT = "studio-manager-syntakt-kit"
FOLDER = os.path.join("Syntakt", "Kits")
BANKS = {"A": "Psy", "B": "IDM", "C": "Techno"}          # the Kits project's banks (Nigel, 30 Nov 2026)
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
    genre: str = ""            # the genre whose songs play on it (lower case), or ""
    bpm: str = ""
    swing: str = ""
    feel: str = ""
    fx: str = ""
    tracks: list = field(default_factory=list)   # [{"track", "voice", "machine", "rows", "values": {label: n}, "you"}]
    folder: str = ""
    problem: str = ""

    @property
    def label(self) -> str:
        return f"{self.slot} {self.name}"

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

    def to_dict(self) -> dict:
        return {"format": FORMAT, "schema": 1, "slot": self.slot, "name": self.name, "genre": self.genre,
                "bpm": self.bpm, "swing": self.swing, "feel": self.feel, "fx": self.fx, "tracks": self.tracks}


def from_dict(d: dict, folder: str = "") -> Kit:
    if d.get("format") != FORMAT:
        raise ValueError("not a Syntakt kit file")
    slot = str(d.get("slot", ""))
    program(slot)
    tracks = d.get("tracks") or []
    for t in tracks:
        if not 1 <= int(t.get("track", 0)) <= 12:
            raise ValueError(f"track {t.get('track')} isn't 1–12")
    return Kit(slot, str(d.get("name", "")).strip() or slot, str(d.get("genre", "")).strip().lower(),
               str(d.get("bpm", "")), str(d.get("swing", "")), str(d.get("feel", "")), str(d.get("fx", "")),
               tracks, folder)


def builtin() -> list[Kit]:
    """The kits the app knows from the DRUMS-2 guide: the six psy kits in A01–A06 and IDM Ambient in B01."""
    out = []
    for g in sk.BASE:
        vals = [sk.parse(t) for t in sk.derive(g)]
        crash = dict(vals[3]); crash.update(vals[6]); vals[6] = crash       # the crash starts from the open hat
        tracks = [{"track": t[0], "voice": t[1], "machine": t[2], "rows": t[4], "values": v, "you": YOU_ALSO.get(t[0], "")}
                  for t, v in zip(sk.TRACKS, vals)]
        out.append(Kit(g["slot"], g["name"], g["name"].lower(), g["bpm"], g["swing"], g["feel"], g["fx"], tracks))
    return out


def messages(kit: Kit, only=None) -> list:
    """[(channel, cc, value)] for the kit's values, track 1 first. Raises KeyError/ValueError with a plain reason when
    a track names a machine or a value the app has no control change for."""
    msgs = []
    for t in kit.tracks:
        if only and t["track"] != only:
            continue
        if t["machine"] not in sk.SYN:
            raise KeyError(f"track {t['track']}: the app can't send values for the machine {t['machine']} yet")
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
def kits_dir(patches_root: str) -> str:
    return os.path.join(patches_root, FOLDER)


def _safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "-", name).strip()


def save(kit: Kit, patches_root: str) -> str:
    """Write the kit's kit.json into its folder (made if need be). -> the folder."""
    folder = kit.folder or os.path.join(kits_dir(patches_root), _safe(kit.label))
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, "kit.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(kit.to_dict(), f, indent=1, ensure_ascii=False)
    os.replace(tmp, os.path.join(folder, "kit.json"))
    kit.folder = folder
    return folder


def seed(patches_root: str, pdf_dir: str = "") -> list[str]:
    """Make the folders for the built-in kits that aren't in the library yet, each with its kit.json and its guide
    from pdf_dir (the PDFs that ship with the app). A slot that already has a folder is left alone. -> what was added."""
    have = {k.slot for k in scan(patches_root)}
    added = []
    for kit in builtin():
        if kit.slot in have:
            continue
        folder = save(kit, patches_root)
        src = os.path.join(pdf_dir, kit.label + ".pdf") if pdf_dir else ""
        if src and os.path.isfile(src):
            shutil.copyfile(src, os.path.join(folder, kit.label + ".pdf"))
        added.append(kit.label)
    return added


def scan(patches_root: str) -> list[Kit]:
    """Every kit folder under Syntakt\\Kits, by slot. A folder whose kit.json can't be read is listed with its problem."""
    base = kits_dir(patches_root) if patches_root else ""
    out = []
    if not base or not os.path.isdir(base):
        return out
    for n in sorted(os.listdir(base)):
        folder = os.path.join(base, n)
        path = os.path.join(folder, "kit.json")
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                out.append(from_dict(json.load(f), folder))
        except (OSError, ValueError, TypeError, KeyError) as e:
            m = re.match(r"^([A-H]\d\d) (.+)$", n)
            out.append(Kit(m.group(1) if m else "", m.group(2) if m else n, folder=folder, problem=str(e)))
    out.sort(key=lambda k: (k.slot or "ZZZ", k.name.lower()))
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
            "kit_name": name, "sounds": sounds}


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
