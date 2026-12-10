"""The TR-8S's SD card (1.45), as a fourth target for Samples.

Nigel, 10 December 2026, the day the machine arrived: *i also want to manage patches, kits, and samples*. This
is the samples half. Its kits are a separate job and a harder one — they live in `.t8p` export files, whose
format is being read from the Roland Cloud packs rather than guessed.

The route is the same shape as the MPC's and the differences are all that matter.

**The card is normally ABSENT.** The MPC mounts its card whenever it is in controller mode, which is most of
the time it is plugged in. The TR-8S has a deliberate storage mode instead — Nigel: *It has a storage mode by
holding shift before i plug the usb cable into the computer* — so the drive appears only when he has chosen to
put it there, and it is gone again the moment he boots the machine normally. Not finding it is therefore the
ordinary case and never an error, which is the lesson 1.42.2 cost: a target that is looked for only under some
other condition reports "not looked for yet" for ever.

**In storage mode the TR-8S is a disk and not an instrument.** It is not answering MIDI while its card is
mounted, so a pattern send and a sample write cannot happen at once. That is what `MainWindow.take_device`
exists for, and the TR-8S is a device like the others.

**Roland's own layout IS the proof here**, which is new. `MpcCard.open` refuses a drive without our marker
because Akai impose no layout and a drive letter is no proof — the same reasoning as `link.connect()` asking
the Deluge for its root folder. The TR-8S formats its own card and creates `ROLAND\\TR-8S\\SAMPLE` when it does,
and Roland require that the card be formatted by the instrument. So a drive carrying that path is a TR-8S card,
not a phone or a camera. `claim()` is still asked for, because writing to someone's card is a thing to opt into
and because the marker is where the journal and the trash live — but `looks_like_tr8s()` is evidence, where
`looks_like_mpc()` was only a hint.

**The app's own folder sits BESIDE `SAMPLE`, never inside it.** The TR-8S reads one level down from `SAMPLE`
and no further, so any folder placed in there is read by the instrument as a folder of samples to import. A
`Trash` or `_Studio Manager` folder in there would be offered to Nigel on the machine as if it held sounds.
Everything of ours is therefore under `ROLAND\\TR-8S\\_Studio Manager\\`, which the instrument does not look in.

**One level, and 256 files to a folder.** Roland: a folder inside a folder is not recognised, and a folder
holds up to 256 files. The Deluge and the MPC both get `SAMPLES/DRUMS/KICK/...`; this card can only have
`SAMPLE/KICK/...`. `type_folder()` is what flattens it, and it is lossless because all 41 of the library's type
folders have a distinct last segment — `tests/samples/test_tr8s_card.py` freezes that, since a type added later
whose leaf collided with another's would silently merge two types into one folder here.

**The app never formats a card**, because only the TR-8S may: a card formatted by Windows is one the instrument
will not read. And nothing is deleted — a removal moves to our own Trash, as everywhere else.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass

from sm import marker
from sm.samples.card import card as deluge_card
from sm.samples.importer import naming

log = logging.getLogger("sm.samples.tr8s")

# Roland's own, created when the TR-8S formats the card. `SAMPLE` is singular - that is Roland's spelling and
# the instrument looks for exactly this path.
ROOT = "ROLAND/TR-8S"
SAMPLES = ROOT + "/SAMPLE"
APPDIR = ROOT + "/" + marker.NAME          # beside SAMPLE: a folder inside it would be read as samples
MARKER = APPDIR + "/card.json"
TRASH = APPDIR + "/Trash"

AUDIO = (".wav", ".aif", ".aiff")          # Roland: WAV and AIFF. No FLAC, unlike the library.
MAX_PER_FOLDER = 256                       # Roland's limit, per folder under SAMPLE
ID_RX = re.compile(r"^([A-Z]{2}\d{3,})\b")  # "KK0046 Fun Kick.wav" -> KK0046; `{3,}`, so no width to outgrow

SKIP_DIRS = {"$recycle.bin", "system volume information", "temporary files", marker.NAME.lower()}


@dataclass
class Found:
    """One audio file on the card: one the app put there, or one of the TR-8S's own."""
    rel: str                               # card-relative, with "/"
    name: str
    size: int = 0
    mtime: float = 0.0
    sid: str = ""
    factory: bool = False                  # imported by hand or shipped: listed, never written to or removed

    @property
    def type_rel(self) -> str:
        """Its folder under SAMPLE — "KICK" — which is what the tree groups by. One segment, never two."""
        if not self.rel.startswith(SAMPLES + "/"):
            return ""
        return "/".join(self.rel[len(SAMPLES) + 1:].split("/")[:-1])

    @property
    def where(self) -> str:
        return "/".join(self.rel.split("/")[:-1])


BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_NAME = 96


def safe_name(label: str) -> str:
    """A sample's ID label as a file name the card can hold. Spaces are kept, as on the MPC."""
    n = BAD.sub("-", (label or "").strip()).rstrip(". ")
    return (n[:MAX_NAME].rstrip(". ") or "SAMPLE")


def sid_of(name: str) -> str:
    m = ID_RX.match(os.path.basename(name or ""))
    return m.group(1) if m else ""


def type_folder(type_name: str | None) -> str:
    """'Kick' -> 'KICK'. The library's folder for a type is `DRUMS/KICK`; this card can only hold one level, so
    the last segment is what is used. Lossless while every leaf is distinct, which a test asserts."""
    return (naming.TYPE_DIRS.get(type_name or "Unknown", "UNKNOWN")).split("/")[-1]


# ------------------------------------------------------------------------------- finding one
def looks_like_tr8s(root: str) -> bool:
    """True when this drive is a TR-8S's card. Unlike `looks_like_mpc`, this is evidence rather than a hint:
    Roland require the card to be formatted by the instrument, and that is what creates this path."""
    try:
        return os.path.isdir(os.path.join(root, *SAMPLES.split("/")))
    except OSError:
        return False


def is_ours(root: str) -> bool:
    """True when the app has been given this card. Claiming is still asked for even though the layout above is
    proof of what the drive is — what it is and whether we may write to it are different questions."""
    try:
        return os.path.isfile(os.path.join(root, *MARKER.split("/")))
    except OSError:
        return False


def drives() -> list[str]:
    """Every mounted drive root — the MPC's own, deliberately not a second copy.

    `mpc/card.py` already answers this, and its docstring carries the 1.33.5 story of why it is every
    mountpoint rather than `deluge_card.find_cards()`. Writing a second one here would mean the next fix to
    drive enumeration lands in one of them, which is the drift `mpcnorm.find_programs` exists to prevent.
    """
    from sm.samples.mpc.card import drives as mpc_drives
    return mpc_drives()


def candidates() -> list[str]:
    """Every mounted drive that looks like a TR-8S card. Cheap: one `isdir` per mountpoint, so this can run on
    every refresh whether or not the machine is in storage mode."""
    return [d for d in drives() if looks_like_tr8s(d)]


def claim(root: str) -> str:
    """Mark a drive as the TR-8S's card. Always asked for; never done on the app's own initiative."""
    if not looks_like_tr8s(root):
        raise ValueError(f"{root} has no {SAMPLES} folder, so it is not a card the TR-8S has formatted.")
    here = os.path.join(root, *MARKER.split("/"))
    os.makedirs(os.path.dirname(here), exist_ok=True)
    cid = f"TR8S-{int(time.time())}"
    with open(here, "w", encoding="utf-8") as f:
        json.dump({"card": cid, "made": time.strftime("%Y-%m-%d %H:%M"), "device": "tr8s"}, f, indent=1)
    log.info("claimed %s as the TR-8S card (%s)", root, cid)
    return cid


class Tr8sCard:
    """One TR-8S card, open for reading and writing. Build it with `open()`, which does the checking."""

    def __init__(self, root: str, cid: str = ""):
        self.root = root
        self.cid = cid
        self.facts = deluge_card.volume_facts(root)
        self.found: list[Found] = []

    @classmethod
    def open(cls, root: str) -> "Tr8sCard":
        if not root or not os.path.isdir(root):
            raise FileNotFoundError(
                f"{root or 'The TR-8S card'} isn't there. Hold SHIFT while plugging the USB cable in to put "
                "the TR-8S into storage mode.")
        if not looks_like_tr8s(root):
            raise ValueError(f"{root} has no {SAMPLES} folder, so it is not a card the TR-8S has formatted.")
        if not is_ours(root):
            raise ValueError(f"{root} is a TR-8S card but has not been set up in Studio Manager yet.")
        cid = ""
        try:
            with open(os.path.join(root, *MARKER.split("/")), encoding="utf-8") as f:
                cid = (json.load(f) or {}).get("card") or ""
        except (OSError, ValueError):
            pass
        c = cls(root, cid)
        c.scan()
        return c

    def abs(self, rel: str) -> str:
        return os.path.join(self.root, *rel.split("/"))

    # ------------------------------------------------------------------ reading
    def scan(self, limit: int = 100000) -> list[Found]:
        """Every audio file on the card: the app's own first, then anything else.

        A file under SAMPLE that the app did not name is **factory** here in the same sense as on the MPC —
        listed so a card full of hand-imported sounds does not read as empty, and never written to or removed.
        """
        ours = self.abs(SAMPLES)
        out = []
        for here, dirs, files in os.walk(self.root):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            under = here == ours or here.startswith(ours + os.sep)
            for n in files:
                if os.path.splitext(n)[1].lower() not in AUDIO:
                    continue
                try:
                    st = os.stat(os.path.join(here, n))
                except OSError:
                    continue
                rel = os.path.relpath(os.path.join(here, n), self.root).replace("\\", "/")
                sid = sid_of(n) if under else ""
                out.append(Found(rel=rel, name=n, size=st.st_size, mtime=st.st_mtime,
                                 sid=sid, factory=not (under and sid)))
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
        out = {}
        for f in self.mine:
            out.setdefault(f.sid, f)
        return out

    def free_bytes(self):
        return getattr(self.facts, "free", None) if self.facts else None

    def count_in(self, folder: str) -> int:
        """How many files are in one folder under SAMPLE. Roland's limit is 256 and the instrument simply does
        not see the rest, so this is checked before a send rather than discovered on the machine."""
        try:
            d = self.abs(SAMPLES + "/" + folder) if folder else self.abs(SAMPLES)
            return sum(1 for n in os.listdir(d) if os.path.isfile(os.path.join(d, n)))
        except OSError:
            return 0

    # ------------------------------------------------------------------ writing
    def dest_for(self, type_name: str, label: str, ext: str = ".wav") -> str:
        """Where one sample goes: SAMPLE/<TYPE>/<ID label><ext>, one level, as deep as the TR-8S reads."""
        return f"{SAMPLES}/{type_folder(type_name)}/{safe_name(label)}{ext.lower()}"

    def room_in(self, folder: str, adding: int = 1) -> bool:
        return self.count_in(folder) + adding <= MAX_PER_FOLDER

    def free_name(self, rel: str) -> str:
        base, ext = os.path.splitext(rel)
        n, out = 2, rel
        while os.path.exists(self.abs(out)):
            out = f"{base} {n}{ext}"
            n += 1
        return out

    def send(self, local: str, rel: str, replace: bool = False) -> str:
        """Copy one file onto the card. Written beside its destination and renamed into place, so a cable
        pulled mid-copy leaves no half file where the TR-8S would try to import it."""
        if not rel.startswith(SAMPLES + "/"):
            raise ValueError(f"refusing to write outside {SAMPLES}: {rel}")
        dst = self.abs(rel if replace else self.free_name(rel))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".smtmp"
        with open(local, "rb") as fi, open(tmp, "wb") as fo:
            while True:
                b = fi.read(1 << 20)
                if not b:
                    break
                fo.write(b)
        os.replace(tmp, dst)
        return os.path.relpath(dst, self.root).replace("\\", "/")

    def remove(self, rel: str, stamp: str = "") -> str:
        """Nothing is deleted: it moves to our own Trash, which lives OUTSIDE SAMPLE so the instrument never
        offers it as a folder of sounds."""
        if not rel.startswith(SAMPLES + "/"):
            raise ValueError(f"refusing to remove outside {SAMPLES}: {rel}")
        stamp = stamp or time.strftime("%Y-%m-%d %H%M")
        dst = self.abs(f"{TRASH}/{stamp}/{rel[len(SAMPLES) + 1:]}")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.replace(self.abs(rel), dst)
        return os.path.relpath(dst, self.root).replace("\\", "/")

    def put_back(self, trashed: str) -> str:
        """Undo a removal. Never writes over something that is there again — the newer file wins, as in
        `sm/deletion.py` and the Deluge's card."""
        rest = trashed.split("/", len(TRASH.split("/")) + 1)[-1]
        back = f"{SAMPLES}/{rest}"
        if os.path.exists(self.abs(back)):
            return ""
        os.makedirs(os.path.dirname(self.abs(back)), exist_ok=True)
        os.replace(self.abs(trashed), self.abs(back))
        return back
