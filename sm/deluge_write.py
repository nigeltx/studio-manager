"""Set programs in the Deluge song (0.1.2, Nigel 28 Nov 2026): Studio Manager writes the bank / sub-bank / program
each MIDI clip must send, so loading the song selects the song's copies on the synths with nothing set by hand.

Only the TAKE 5 clip is set for now — the Sub 37's numbering isn't proven yet (bench test 3) — and only when the song
has exactly one clip on that synth's channel; a song with more is listed, and left for you.

How a song file is changed (the Pattern Manager's safe write, pm/send.py):
1. The song is read from the Deluge again; the plan is made against that fresh copy, and shown first.
2. Only the clip's start tag changes: midiBank / midiSub / midiPGM attributes are put in or changed, laid out like the
   Deluge's own; every other byte of the file stays exactly as the Deluge wrote it.
3. The old file is kept in the song's Deluge folder on Drive, and moved to SM_TRASH/<date time>/SONGS on the card.
4. The new file is written to a temporary name, read back and compared byte for byte, then given the song's name.
"""
from __future__ import annotations

import os
import re
import shutil
import time
from dataclasses import dataclass, field

from sm import deluge as D
from sm import genres
from sm import song as S

TRASH = "SM_TRASH"
SYNTHS = ("take5",)                 # synths whose program numbers are proven; add "sub37" after bench test 3
_TAG = re.compile(rb"<instrumentClip\b[^>]*>", re.S)
_CH = re.compile(rb'(\s+)midiChannel="(\d+)"')


class WriteError(RuntimeError):
    pass


@dataclass
class Change:
    synth: str
    channel: int
    want: tuple | None            # (bank, sub, pgm); None = leave the clip alone
    name: str = ""                 # the copy it selects, PT01A
    slot: str = ""
    now: str = ""                  # what the clip sends today
    action: str = "set"            # set | ok | skip
    reason: str = ""

    @property
    def label(self) -> str:
        clip = genres.SYNTHS[self.synth]["clip"]
        if self.action == "set":
            return f"{clip} clip (channel {self.channel}): {self.now} → {fmt(self.want)} — selects {self.name} ({self.slot})"
        if self.action == "ok":
            return f"{clip} clip (channel {self.channel}): already {fmt(self.want)} — {self.name}"
        return f"{clip} clip (channel {self.channel}): left alone — {self.reason}"


@dataclass
class Plan:
    path: str                      # SONGS/Pt01.XML
    data: bytes                    # the song as read just now
    changes: list = field(default_factory=list)
    new: bytes = b""

    @property
    def todo(self) -> list:
        return [c for c in self.changes if c.action == "set"]


def fmt(p) -> str:
    if not p:
        return "no program"
    b, s, g = p
    return f"Bank {'NONE' if b is None else b} · Sub {'NONE' if s is None else s} · Pgm {'NONE' if g is None else g}"


# ---------------------------------------------------------------- the plan
def make_plan(card, path: str, data: bytes) -> Plan:
    ds = D.parse(data, path)
    if ds.problem:
        raise WriteError(ds.problem)
    plan = Plan(path, data)
    for synth in ("sub37", "take5"):
        lines = card.copy_sounds(synth)
        if not lines:
            continue
        ch = genres.SYNTHS[synth]["channel"]
        clips = [m for m in ds.midi if m["channel"] == ch]
        first = lines[0]
        want = S.program_for(synth, first.get("slot"))
        c = Change(synth, ch, want, card.copy_name(first), S.slot_text(synth, first.get("slot")))
        if clips:
            m = clips[0]
            c.now = fmt((m["bank"], m["sub"], m["pgm"]) if any(m[k] is not None for k in ("bank", "sub", "pgm")) else None)
        if synth not in SYNTHS:
            c.action, c.reason = "skip", "the Sub 37's program numbers come after bench test 3"
        elif not first.get("slot"):
            c.action, c.reason = "skip", f"{c.name} has no song slot yet"
        elif not clips:
            c.action, c.reason = "skip", "the song has no clip on this channel"
        elif len(clips) > 1:
            c.action, c.reason = "skip", f"the song has {len(clips)} clips on this channel — set them by hand"
        elif (clips[0]["bank"], clips[0]["sub"], clips[0]["pgm"]) == want:
            c.action = "ok"
        plan.changes.append(c)
    plan.new = set_programs(data, {c.channel: c.want for c in plan.todo})
    return plan


def set_programs(data: bytes, wants: dict) -> bytes:
    """Change only the start tags of the MIDI clips on these channels (1–16): midiBank / midiSub / midiPGM."""
    if not wants:
        return data
    out, last = [], 0
    for m in _TAG.finditer(data):
        tag = m.group(0)
        ch = _CH.search(tag)
        if not ch or int(ch.group(2)) + 1 not in wants:
            continue
        out.append(data[last:m.start()])
        out.append(_edit_tag(tag, ch, wants[int(ch.group(2)) + 1]))
        last = m.end()
    out.append(data[last:])
    return b"".join(out)


def _edit_tag(tag: bytes, ch, want) -> bytes:
    sep = ch.group(1)                                  # the Deluge's own line break and tabs before each attribute
    add = b""
    for name, v in zip((b"midiBank", b"midiSub", b"midiPGM"), want):
        rx = re.compile(rb'\s+' + name + rb'="\d+"')
        if v is None:
            tag = rx.sub(b"", tag)
        elif rx.search(tag):
            tag = re.sub(name + rb'="\d+"', name + b'="' + str(v).encode() + b'"', tag)
        else:
            add += sep + name + b'="' + str(v).encode() + b'"'
    if add:
        at = _CH.search(tag).end()
        tag = tag[:at] + add + tag[at:]
    return tag


# ---------------------------------------------------------------- reaching the Deluge (as pm/send.py)
class CardTarget:
    def __init__(self, root: str):
        self.root = root
        self.how = f"card {root}"
        if not os.path.isdir(root):
            raise WriteError(f"The card isn't at {root}. Put it in the reader, or choose USB in Settings.")

    def _p(self, rel):
        return os.path.join(self.root, *rel.split("/"))

    def exists(self, rel):
        return os.path.exists(self._p(rel))

    def read(self, rel) -> bytes:
        with open(self._p(rel), "rb") as f:
            return f.read()

    def write(self, rel, data: bytes):
        os.makedirs(os.path.dirname(self._p(rel)), exist_ok=True)
        with open(self._p(rel), "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())

    def move(self, src, dst):
        if self.exists(dst):
            raise WriteError(f"{dst} is already there")
        os.makedirs(os.path.dirname(self._p(dst)), exist_ok=True)
        shutil.move(self._p(src), self._p(dst))

    def close(self):
        pass


class UsbTarget:
    def __init__(self, link=None):
        from sm.usb.link import connect
        self.link = link or connect()
        self.how = "USB"

    def exists(self, rel):
        folder, name = rel.rsplit("/", 1)
        try:
            return any(i.get("name", "").lower() == name.lower() for i in self.link.listdir("/" + folder))
        except FileNotFoundError:
            return False

    def read(self, rel) -> bytes:
        return self.link.read("/" + rel)

    def _mkdirs(self, folder):
        path = ""
        for part in folder.split("/"):
            path += "/" + part
            self.link.mkdir(path)

    def write(self, rel, data: bytes):
        self._mkdirs(rel.rsplit("/", 1)[0])
        self.link.write("/" + rel, data)

    def move(self, src, dst):
        if self.exists(dst):
            raise WriteError(f"{dst} is already there")
        self._mkdirs(dst.rsplit("/", 1)[0])
        if src.rsplit("/", 1)[0].lower() == dst.rsplit("/", 1)[0].lower():
            self.link.rename("/" + src, "/" + dst)
        else:
            self.link.move("/" + src, "/" + dst)

    def close(self):
        try:
            self.link.close_link()
        except Exception:  # noqa: BLE001
            pass


def open_target(source: str):
    return UsbTarget() if source == "usb" else CardTarget(source)


def free_name(t, rel: str) -> str:
    if not t.exists(rel):
        return rel
    stem, ext = os.path.splitext(rel)
    n = 2
    while t.exists(f"{stem} ({n}){ext}"):
        n += 1
    return f"{stem} ({n}){ext}"


# ---------------------------------------------------------------- doing it
def prepare(source: str, card, path: str, target=None):
    """Read the song again and make the plan. → (plan, target) — the target stays open for apply()."""
    t = target or open_target(source)
    try:
        data = t.read(path)
    except Exception:
        t.close()
        raise
    return make_plan(card, path, data), t


def apply(plan: Plan, t, card, stamp: str | None = None) -> str:
    """Write the changed song safely. Returns the trash path of the old file on the Deluge."""
    if not plan.todo or plan.new == plan.data:
        return ""
    stamp = stamp or time.strftime("%Y-%m-%d %H%M%S")
    old = D.parse(plan.data, plan.path, mtime=time.time())
    D.keep_copy(card, old)                                      # the song as it was, on Drive
    now = t.read(plan.path)
    if now != plan.data:
        raise WriteError("The song on the Deluge changed since it was read. Nothing was written — try again.")
    folder, name = plan.path.rsplit("/", 1)
    tmp = f"{folder}/~SM0001.TMP"
    if t.exists(tmp):
        t.move(tmp, free_name(t, f"{TRASH}/{stamp}/{folder}/~SM0001 old.TMP"))
    t.write(tmp, plan.new)
    if t.read(tmp) != plan.new:
        t.move(tmp, free_name(t, f"{TRASH}/{stamp}/{folder}/failed.TMP"))
        raise WriteError("The copy read back from the Deluge didn't match; the song was not changed.")
    trash = free_name(t, f"{TRASH}/{stamp}/{plan.path}")
    t.move(plan.path, trash)
    t.move(tmp, plan.path)
    return trash
