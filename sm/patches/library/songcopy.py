"""Song copies of patches (Studio Manager 1.1, spec 15.3).

A song's own sounds are kept in Patches\\<Synth>\\Songs\\<song folder>\\, outside Sources › Factory/Paid/Free/User
and outside the Patches rebuild. Two routes lead there:

- On the synth (as Nigel works): audition, tweak, save it there as PG04A; Get from synth › Keep puts every sound whose
  name starts with a song ID in that song's folder (factory.keep_in_sources, song_folder_of).
- In the app: Make a song copy… writes a copy of a patch, renamed PG04A, into the song's folder — for the Take 5 and
  the Syntakt, whose files the app can rename. The Sub 37 can't be written: its copy is made on the synth.

The folder is a source of type "songs" to the scanner, so the copy is a patch like any other, with its own ID.
"""
from __future__ import annotations

import io
import json
import os
import re
import zipfile

from .formats import T5_NAME_AT, T5_NAME_LEN, T5_PROGRAM, pack_ms, t5_payload, unpack_ms
from .layout import synth_dir

SONGS = "Songs"
SONG_ID = re.compile(r"^([A-Z]{2}\d{2})([A-Z]?)$")
RENAMEABLE = ("take5", "syntakt")


def songs_dir(root: str, synth: str) -> str:
    return os.path.join(synth_dir(root, synth), SONGS)


def song_of(name: str) -> str:
    """'PG04A' → 'PG04'; 'PG04' → 'PG04'; 'Glass Choir' → ''. A song sound is named with the song's ID and nothing
    else (Nigel's rule, 28 Nov 2026), with a letter when the song has more than one on the synth."""
    m = SONG_ID.match((name or "").strip().upper())
    return m.group(1) if m else ""


def folder_for(root: str, synth: str, sid: str, label: str = "") -> str:
    """The song's folder under <Synth>\\Songs: the one already there for the ID, else '<label>'."""
    base = songs_dir(root, synth)
    if os.path.isdir(base):
        for n in os.listdir(base):
            if n.upper().startswith(sid.upper()) and os.path.isdir(os.path.join(base, n)):
                return os.path.join(base, n)
    safe = re.sub(r'[<>:"/\\|?*]', "_", label or sid).strip().rstrip(".")
    return os.path.join(base, safe or sid)


def next_name(taken, sid: str) -> str:
    """The song's next sound name on a synth: PG04 when it has none, else the next letter — PG04A, PG04B …
    taken: names already used for the song on that synth."""
    t = {x.strip().upper() for x in taken}
    if sid.upper() not in t and not any(x.startswith(sid.upper()) for x in t):
        return sid
    for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if (sid + c).upper() not in t:
            return sid + c
    return sid + "Z"


def rename(synth: str, data: bytes, name: str) -> bytes | None:
    """The same sound under a new name, or None when the app can't rename this synth's sounds (Sub 37, Deluge)."""
    if synth == "take5":
        if data[3] == T5_PROGRAM:
            head = data[:6]
        else:
            head = b"\xF0\x01\x35\x02\x00\x00"           # an edit buffer becomes a program dump, slot 1-1
        un = bytearray(unpack_ms(t5_payload(data)))
        raw = name.encode("latin-1", "replace")[:T5_NAME_LEN]
        un[T5_NAME_AT:T5_NAME_AT + T5_NAME_LEN] = raw + bytes(T5_NAME_LEN - len(raw))
        body = pack_ms(bytes(un))
        old = len(t5_payload(data))
        body = body[:old] + bytes(max(0, old - len(body)))
        return head + body + b"\xF7"
    if synth == "syntakt":
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
            names = [n for n in sorted(z.namelist()) if n != "manifest.json"]
            body = b"".join(z.read(n) for n in names)
            man = json.loads(z.read("manifest.json").decode("utf-8-sig"))
        except (zipfile.BadZipFile, KeyError, ValueError):
            return None
        man["Payload"] = name
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as out:
            out.writestr("manifest.json", json.dumps(man, indent=1))
            out.writestr(name, body)
        return b.getvalue()
    return None


def file_name(synth: str, name: str) -> str:
    ext = {"take5": ".syx", "sub37": ".syx", "syntakt": ".stsnd", "deluge": ".XML"}[synth]
    return re.sub(r'[<>:"/\\|?*]', "_", name) + ext


def make_copy(root: str, synth: str, data: bytes, sid: str, label: str, name: str) -> str:
    """Write a renamed copy into the song's folder. -> its path. Raises ValueError for a synth the app can't rename."""
    new = rename(synth, data, name)
    if new is None:
        raise ValueError("the app can't write this synth's sounds")
    folder = folder_for(root, synth, sid, label)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, file_name(synth, name))
    k = 2
    while os.path.exists(path):
        path = os.path.join(folder, file_name(synth, f"{name} ({k})"))
        k += 1
    tmp = path + ".pmtmp"
    with open(tmp, "wb") as f:
        f.write(new)
    os.replace(tmp, path)
    return path


def song_hashes(db, synth: str) -> set[str]:
    """Sounds that already have a song copy (a source of type songs)."""
    return {r["hash"] for r in db.q(
        "SELECT DISTINCT p.hash FROM patch p JOIN live_origin po ON po.patch_id=p.id JOIN source_file sf "
        "ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id WHERE p.synth=? AND s.type='songs'", (synth,))}


def all_copy_hashes(db) -> set[str]:
    return {r["hash"] for r in db.q(
        "SELECT DISTINCT p.hash FROM patch p JOIN live_origin po ON po.patch_id=p.id JOIN source_file sf "
        "ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id WHERE s.type='songs'")}


def names_for(db, synth: str, sid: str) -> list[str]:
    """The names already used for a song on a synth: in the library, and in the synth's slots at the last read."""
    like = sid.upper() + "%"
    rows = db.q("SELECT name FROM patch WHERE synth=? AND UPPER(name) LIKE ?", (synth, like))
    rows += db.q("SELECT name FROM slot_state WHERE synth=? AND UPPER(name) LIKE ?", (synth, like))
    return [r["name"] for r in rows if r["name"] and song_of(r["name"]) == sid.upper()]
