"""Song copies of samples (Studio Manager 1.1, spec 15.4).

    Samples\\Songs\\PG04 Ember Gate\\PG04 KK.wav     a copy of a library sample, the song's own; yours to tweak
    Samples\\Songs\\PG04 Ember Gate\\copies.json      {file name: {"from": "KK0012"}}

A song copy is a new file of your own, so it is kept apart from the library proper: the scanner never reads Songs (only
Factory, Paid, Free and User), it is never counted as a duplicate of its original, and its ID is its name — the song's
ID and the sample's type code, PG04 KK, PG04 KK2 for a second. On the card it goes to SAMPLES/SONGS/PG04/.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from dataclasses import dataclass

SONGS = "Songs"
AUDIO = (".wav", ".aif", ".aiff", ".flac")
SIDECAR = "copies.json"


@dataclass
class Copy:
    sid: str            # PG04 KK
    song: str           # PG04
    path: str           # absolute
    rel: str            # Songs/PG04 Ember Gate/PG04 KK.wav (library-relative, '/')
    origin: str = ""    # KK0012
    folder: str = ""    # PG04 Ember Gate

    @property
    def label(self) -> str:
        return self.sid


def songs_dir(root: str) -> str:
    return os.path.join(root, SONGS)


def song_of(folder: str) -> str:
    m = re.match(r"^([A-Z]{2}\d{2})\b", folder or "")
    return m.group(1) if m else ""


def folder_for(root: str, sid: str, label: str = "") -> str:
    base = songs_dir(root)
    if os.path.isdir(base):
        for n in os.listdir(base):
            if song_of(n) == sid and os.path.isdir(os.path.join(base, n)):
                return os.path.join(base, n)
    safe = re.sub(r'[<>:"/\\|?*]', "_", label or sid).strip().rstrip(".")
    return os.path.join(base, safe or sid)


def _sidecar(folder: str) -> dict:
    try:
        with open(os.path.join(folder, SIDECAR), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_sidecar(folder: str, d: dict):
    tmp = os.path.join(folder, SIDECAR + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, sort_keys=True)
    os.replace(tmp, os.path.join(folder, SIDECAR))


def scan(root: str) -> list[Copy]:
    out = []
    base = songs_dir(root)
    if not root or not os.path.isdir(base):
        return out
    for folder in sorted(os.listdir(base)):
        full = os.path.join(base, folder)
        sid = song_of(folder)
        if not sid or not os.path.isdir(full):
            continue
        side = _sidecar(full)
        for f in sorted(os.listdir(full)):
            if not f.lower().endswith(AUDIO):
                continue
            stem = os.path.splitext(f)[0]
            out.append(Copy(stem, sid, os.path.join(full, f), f"{SONGS}/{folder}/{f}",
                            (side.get(f) or {}).get("from", ""), folder))
    return out


def copy_id(folder: str, sid: str, code: str) -> str:
    taken = {os.path.splitext(f)[0].upper() for f in (os.listdir(folder) if os.path.isdir(folder) else [])}
    arch = os.path.join(folder, "Archive")
    if os.path.isdir(arch):
        taken |= {os.path.splitext(f)[0].upper() for f in os.listdir(arch)}
    k = 1
    while True:
        cid = f"{sid} {code}" + (str(k) if k > 1 else "")
        if cid.upper() not in taken:
            return cid
        k += 1


def make_copy(root: str, src: str, sid: str, label: str, code: str, origin: str) -> str:
    """Copy a library sample's file, as it is, into the song's folder as '<song ID> <type code>'. -> its path."""
    folder = folder_for(root, sid, label)
    os.makedirs(folder, exist_ok=True)
    cid = copy_id(folder, sid, code or "SM")
    ext = os.path.splitext(src)[1].lower() or ".wav"
    dst = os.path.join(folder, cid + ext)
    shutil.copy2(src, dst + ".tmp")
    os.replace(dst + ".tmp", dst)
    side = _sidecar(folder)
    side[os.path.basename(dst)] = {"from": origin, "made": time.strftime("%Y-%m-%d %H:%M")}
    _save_sidecar(folder, side)
    return dst


def retire(c: Copy) -> str:
    dest = os.path.join(os.path.dirname(c.path), "Archive")
    os.makedirs(dest, exist_ok=True)
    dst = os.path.join(dest, os.path.basename(c.path))
    k = 2
    while os.path.exists(dst):
        stem, ext = os.path.splitext(os.path.basename(c.path))
        dst = os.path.join(dest, f"{stem} ({k}){ext}")
        k += 1
    shutil.move(c.path, dst)
    return dst


def copy_for_new_song(root: str, old_sid: str, new_sid: str, new_label: str) -> list[tuple[str, str]]:
    """Make a song copy of a song (spec 15.2): the old song's sample copies copied for the new one. -> [(new, old)]."""
    out = []
    for c in scan(root):
        if c.song != old_sid:
            continue
        code = c.sid[len(old_sid):].strip().rstrip("0123456789") or "SM"
        p = make_copy(root, c.path, new_sid, new_label, code, c.sid)
        out.append((os.path.splitext(os.path.basename(p))[0], c.sid))
    return out


def sent_at(when: str) -> float:
    try:
        return time.mktime(time.strptime(when, "%Y-%m-%d %H:%M"))
    except (TypeError, ValueError):
        return 0.0


def changed_since_sent(c: Copy, links) -> bool:
    """True when the file changed after it was last sent to the card (links: the mapping's links for it)."""
    if not links:
        return False
    try:
        mt = os.path.getmtime(c.path)
    except OSError:
        return False
    return mt > max(sent_at(x.when) for x in links) + 60


def card_rel(c: Copy) -> str:
    """Where Send puts it: SAMPLES/SONGS/PG04/PG04_KK.WAV (the card's own naming, as every sample sent)."""
    from sm.samples.importer.naming import card_name, clean
    return f"SAMPLES/SONGS/{clean(c.song)}/{card_name(c.sid + (os.path.splitext(c.path)[1] or '.wav'))}"


def find(root: str, sid: str):
    return next((c for c in scan(root) if c.sid == sid), None)


def all_ids(root: str) -> set[str]:
    return {c.sid for c in scan(root)}

