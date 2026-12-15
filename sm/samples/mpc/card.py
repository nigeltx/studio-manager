"""The MPC's SD card (1.31), as a third target for Samples.

Nigel, 7 December 2026: *would it be possible to add mpc samples and kits to sample manager.* This is the samples
half. Spec v1.30 Section 28 is the plan it follows.

The MPC One cannot be written to directly. Its internal drive never appears on a computer, and of the two kinds
of removable storage it takes, only an SD card mounts when the instrument is in controller mode — a USB stick
does not. So the route is: card in the MPC, MPC in controller mode, card appears on the PC as a drive. There is
no protocol here at all, unlike the Deluge's SysEx file commands. It is a
drive with folders on it, which makes this the simplest target the app has.

Three things this module is careful about.

**A drive letter is never proof.** Controller mode means the card appears and disappears with the cable, and
Windows will hand the same letter to a phone, a camera or the Deluge's card next time. So a drive is only ours
once it carries our own marker file, and `open()` refuses one that does not. `claim()` writes it, and the user
is asked before that happens. This is the same lesson as `link.connect()` asking the Deluge for its root folder
before keeping a port: a thing that answers is not the thing you wanted.

**Everything the app writes lives under one folder**, `Samples/` (`HOME`). The card is also the MPC's own,
with Akai's
projects and expansions on it, and nothing here may ever touch those. One folder means a removal can be bounded
by a prefix check rather than by care.

**Nothing is deleted.** A removal moves to `Samples/_Studio Manager/Trash/<date time>/`, the same rule as the
Deluge's card trash and the library's own (`sm/deletion.py`).

Samples are matched to the library **by the ID in the file name**, not by hashing the card's bytes. The app
writes the file and names it after the sample's ID — `KK0046 Fun Kick.wav` — so the ID is already there to read
back, it costs nothing on a card of tens of thousands of files, and it still works if the MPC rewrites a file
when it loads one, which is bench check 38 and not yet answered.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
from dataclasses import dataclass

from sm import marker
from sm.samples.card import card as deluge_card
from sm.samples.importer import naming

log = logging.getLogger("sm.samples.mpc")

# Where samples go, and the difference that decides it (Nigel, 7 Dec 2026: *where is the right place to put
# samples on the sd card where the mpc can find them?*). The MPC's INTERNAL drive has Akai's own fixed layout —
# MPC Documents\Samples, Programs, Tracks — because that is where the instrument saves by default, and on an
# MPC One it holds about 2 GB, which a sample library would fill. An SD CARD has no required layout at all: the
# browser shows the card as a storage device and you navigate it from its root. So the app writes one top-level
# folder there, and Nigel asked for a generic name (*I want to keep the samples folder generic, so just a top
# level samples folder will do*): Browse › SD › Samples. It still bounds everything the app may touch —
# Akai's Expansions and the rest of the card are outside it and are only ever listed.
HOME = "Samples"
SAMPLES = HOME                                # type folders go straight under it: DRUMS/KICK/KK0046 Fun Kick.wav
OLD_HOME = "MPC"                              # where 1.31.0-1.31.1 put its marker; adopted on open
APPDIR = HOME + "/" + marker.NAME
MARKER = APPDIR + "/card.json"
TRASH = APPDIR + "/Trash"
BUILT_KITS = "Kits"                            # 1.63: kits/library/mpcbuild.CARD_DIR, never scanned as samples

AUDIO = (".wav", ".aif", ".aiff", ".flac")    # what the MPC imports, of the kinds the library holds
ID_RX = re.compile(r"^([A-Z]{2}\d{3,})\b")    # "KK0046 Fun Kick.wav" -> KK0046; `{3,}`, so no width to outgrow

# Never walked when listing what is on the card: Windows' own, Akai's artwork previews, and scratch space.
SKIP_DIRS = {"$recycle.bin", "system volume information", "[previews]", "temporary files", marker.NAME.lower()}


# --------------------------------------------------------------------------------- what is on the card
@dataclass
class Found:
    """One audio file on the card: either one the app put there, or one of the MPC's own."""
    rel: str                                  # card-relative, with "/"
    name: str
    size: int = 0
    mtime: float = 0.0
    sid: str = ""                             # the sample ID read off the name, when it has one
    factory: bool = False                     # the MPC's own content: listed, never written to, never removed

    @property
    def type_rel(self) -> str:
        """Its folder under the app's own area — "DRUMS/KICK" — which is what the tree groups by. Empty for a
        factory file, which is sorted by what its name says instead."""
        if not self.rel.startswith(SAMPLES + "/"):
            return ""
        return "/".join(self.rel[len(SAMPLES) + 1:].split("/")[:-1])

    @property
    def where(self) -> str:
        """Where it came from, for the Pack column."""
        return "/".join(self.rel.split("/")[:-1])


BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')          # what exFAT and FAT32 refuse
MAX_NAME = 96                                      # Akai publishes no limit; this is well inside any of them


def safe_name(label: str) -> str:
    """A sample's ID label as a file name the card can hold. Spaces are kept — this is not the Deluge."""
    n = BAD.sub("-", (label or "").strip()).rstrip(". ")
    return (n[:MAX_NAME].rstrip(". ") or "SAMPLE")


def sid_of(name: str) -> str:
    m = ID_RX.match(os.path.basename(name or ""))
    return m.group(1) if m else ""


# --------------------------------------------------------------------------------- finding one
def _old_marker(root: str) -> str:
    return os.path.join(root, OLD_HOME, marker.NAME, "card.json")


def is_ours(root: str) -> bool:
    """True when this drive carries our marker, and is therefore a card the app has set up. A card set up by
    1.31.0 or 1.31.1 put the marker under MPC/ (`OLD_HOME`) instead; it still counts, and `open()` moves it."""
    try:
        return os.path.isfile(os.path.join(root, *MARKER.split("/"))) or os.path.isfile(_old_marker(root))
    except OSError:
        return False


def looks_like_mpc(root: str) -> bool:
    """True when the drive looks like an MPC's own card even though the app has never written to it. Akai imposes
    no layout, but a card that has been used by an MPC carries its projects and expansions, so these are a hint
    worth offering — never proof, which is why claiming is still asked for."""
    for n in ("MPC Documents", "Expansions", "Projects", "Programs", "Samples"):
        try:
            if os.path.isdir(os.path.join(root, n)):
                return True
        except OSError:
            pass
    return False


def drives() -> list[str]:
    """Every mounted drive root.

    1.33.5: this used to be `deluge_card.find_cards()`, which returns only drives carrying BOTH a SAMPLES and
    a KITS folder - the Deluge card's signature. An MPC card has neither: Akai imposes no layout, the app's
    own samples live in `Samples/` and there is no KITS folder at all. So Nigel's claimed card could never be
    a candidate, `is_ours` was never even asked, and Kits' MPC kits… reported "No MPC found" with the card
    mounted, claimed and in daily use from Samples (9 December 2026). Samples itself survived only because
    `_mpc_open` tries the remembered `mpc_card` setting before falling back to this.

    An MPC card is identified by our marker, so there is nothing to pre-filter on and nothing to gain by
    trying: every drive is cheap to ask (`is_ours` is one `isfile`).
    """
    try:
        import psutil
        return [p.mountpoint for p in psutil.disk_partitions(all=False)]
    except Exception:  # noqa: BLE001                       # no psutil, or the platform will not say
        return []


def candidates() -> list[str]:
    """Drives that might be the MPC's card: ours first, then anything that looks like an MPC's."""
    ours, maybe = [], []
    for root in drives():
        (ours if is_ours(root) else maybe).append(root)
    return ours + [r for r in maybe if looks_like_mpc(r)]


def claim(root: str) -> str:
    """Write our marker, so this drive is recognised next time. Asked for, never done on the app's own initiative.
    -> the card id."""
    cid = f"{int(time.time()):x}"
    d = os.path.join(root, *APPDIR.split("/"))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(root, *MARKER.split("/")), "w", encoding="utf-8") as f:
        json.dump({"card": cid, "claimed": time.time(), "what": "Studio Manager — MPC card"}, f, indent=1)
    log.info("claimed %s as an MPC card (%s)", root, cid)
    return cid


# --------------------------------------------------------------------------------- the card
class MpcCard:
    """One MPC card, open for reading and writing. Build it with `open()`, which does the checking."""

    def __init__(self, root: str, cid: str = ""):
        self.root = root
        self.cid = cid
        self.facts = deluge_card.volume_facts(root)
        self.found: list[Found] = []

    # ------------------------------------------------------------------ opening
    @classmethod
    def open(cls, root: str) -> "MpcCard":
        """-> the card. Raises when the drive is not there, or is not one of ours (`claim()` it first)."""
        if not root or not os.path.isdir(root):
            raise FileNotFoundError(f"{root or 'The MPC card'} isn't there. Is the MPC in controller mode?")
        if not is_ours(root):
            raise ValueError(f"{root} has no Studio Manager marker on it, so it may not be the MPC's card.")
        here = os.path.join(root, *MARKER.split("/"))
        if not os.path.isfile(here) and os.path.isfile(_old_marker(root)):
            os.makedirs(os.path.dirname(here), exist_ok=True)       # a card set up before the folder moved
            try:
                shutil.move(_old_marker(root), here)
                log.info("moved the marker on %s from %s to %s", root, OLD_HOME, HOME)
            except OSError as e:
                log.warning("couldn't move the old marker on %s: %s", root, e)
        cid = ""
        try:
            with open(here, encoding="utf-8") as f:
                cid = (json.load(f) or {}).get("card") or ""
        except (OSError, ValueError):
            pass
        c = cls(root, cid)
        c.scan()
        return c

    def abs(self, rel: str) -> str:
        return os.path.join(self.root, *rel.split("/"))

    # ------------------------------------------------------------------ reading
    def scan(self, limit: int = 200000) -> list[Found]:
        """Every audio file on the card: the app's own first, then the MPC's.

        1.31.2, after Nigel said *the MPC says there are zero on the card*: the first version walked only the
        app's own folder, so a card full of Akai's factory content counted as empty, which reads as broken
        rather than as "nothing sent yet". The MPC's own samples are now listed too — as factory, which here
        means exactly what it means in the library: shown, never written to, never removed."""
        ours = self.abs(SAMPLES)
        out = []
        for here, dirs, files in os.walk(self.root):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            if here == self.root:
                # 1.63: the built kits' WAVs are copies of library samples inside a kit, not the MPC's own
                # content - listed as factory they would be "Akai's" samples the app had written itself.
                dirs[:] = [d for d in dirs if d.lower() != BUILT_KITS.lower()]
            mine = here == ours or here.startswith(ours + os.sep)
            for n in files:
                if os.path.splitext(n)[1].lower() not in AUDIO:
                    continue
                p = os.path.join(here, n)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                rel = os.path.relpath(p, self.root).replace("\\", "/")
                out.append(Found(rel=rel, name=n, size=st.st_size, mtime=st.st_mtime,
                                 sid=sid_of(n) if mine else "", factory=not mine))
                if len(out) >= limit:
                    log.warning("stopped listing the card at %s files", limit)
                    break
            else:
                continue
            break
        self.found = sorted(out, key=lambda f: (f.factory, f.rel.lower()))
        return self.found

    @property
    def mine(self) -> list:
        return [f for f in self.found if not f.factory]

    @property
    def theirs(self) -> list:
        return [f for f in self.found if f.factory]

    def by_sid(self) -> dict:
        """sample ID -> the file on the card, for the green-bold "on the card" mark. The app's own only — a
        factory file has no ID and is nobody's copy."""
        return {f.sid: f for f in self.found if f.sid and not f.factory}

    def free_bytes(self):
        try:
            return shutil.disk_usage(self.root).free
        except OSError:
            return None

    # ------------------------------------------------------------------ where a sample goes
    def dest_for(self, type_folder: str, label: str, ext: str = ".wav") -> str:
        """Card-relative destination for one sample: Samples/DRUMS/KICK/KK0046 Fun Kick.wav. The folders are
        the Deluge card's layout, so one habit covers both; the file name is not. The Deluge's `card_name` cuts a
        name short and forces it uppercase for the Deluge's own sake, and the MPC has no such limit — so the ID
        label is kept as it reads, which is also what makes the ID readable back off the card."""
        inner = naming.type_dir(type_folder)                   # "SAMPLES/DRUMS/KICK"
        inner = inner[len("SAMPLES/"):] if inner.startswith("SAMPLES/") else inner
        return f"{SAMPLES}/{inner}/{safe_name(label)}{ext.lower()}"

    def free_name(self, rel: str) -> str:
        """`rel`, or the next name beside it that is not taken."""
        if not os.path.exists(self.abs(rel)):
            return rel
        stem, ext = os.path.splitext(rel)
        for n in range(2, 1000):
            cand = f"{stem} ({n}){ext}"
            if not os.path.exists(self.abs(cand)):
                return cand
        return f"{stem} ({int(time.time())}){ext}"

    # ------------------------------------------------------------------ writing
    def send(self, local: str, rel: str, replace: bool = False) -> str:
        """Copy one sample onto the card, written beside its destination and renamed into place, so a cable pulled
        mid-copy leaves no half file where the MPC would find it. -> the rel it went to."""
        if not rel.startswith(HOME + "/"):
            raise ValueError(f"{rel} is outside {HOME}, which is the only part of the card the app writes.")
        if not replace:
            rel = self.free_name(rel)
        dest = self.abs(rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".~sm"
        shutil.copyfile(local, tmp)
        os.replace(tmp, dest)
        log.info("sent %s -> %s", os.path.basename(local), rel)
        return rel

    def remove(self, rel: str, stamp: str = "") -> str:
        """Move a file the app put there into the card's own trash. Never deletes, and never touches one of the
        MPC's own. -> where it went."""
        if not rel.startswith(HOME + "/"):
            raise ValueError(f"{os.path.basename(rel)} is one of the MPC's own samples, which the app never "
                             f"changes — only what it put in {HOME} can be removed.")
        stamp = stamp or time.strftime("%Y-%m-%d %H%M%S")
        inner = rel[len(HOME) + 1:]
        to = f"{TRASH}/{stamp}/{inner}"
        src, dest = self.abs(rel), self.abs(to)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.move(src, dest)
        log.info("removed %s -> %s", rel, to)
        return to

    def put_back(self, trashed: str) -> str:
        """Undo one removal. Never writes over something that is there again."""
        inner = trashed[len(TRASH) + 1:].split("/", 1)[1]
        rel = f"{HOME}/{inner}"
        if os.path.exists(self.abs(rel)):
            raise FileExistsError(f"{rel} is there again, so it was left in the trash.")
        os.makedirs(os.path.dirname(self.abs(rel)), exist_ok=True)
        shutil.move(self.abs(trashed), self.abs(rel))
        return rel


# --------------------------------------------------------------------------------- the journal, for Undo
def journal_path(app_dir: str) -> str:
    return os.path.join(app_dir, "mpc-journal.json")


def load_journal(app_dir: str) -> list:
    try:
        with open(journal_path(app_dir), encoding="utf-8") as f:
            return list(json.load(f) or [])
    except (OSError, ValueError):
        return []


def add_journal(app_dir: str, entry: dict):
    j = load_journal(app_dir)[-200:]
    j.append(entry)
    tmp = journal_path(app_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(j, f, indent=1)
    os.replace(tmp, journal_path(app_dir))


def pop_journal(app_dir: str) -> dict | None:
    j = load_journal(app_dir)
    if not j:
        return None
    last = j.pop()
    tmp = journal_path(app_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(j, f, indent=1)
    os.replace(tmp, journal_path(app_dir))
    return last
