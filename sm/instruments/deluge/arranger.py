"""The arrangement inside a Deluge song file (1.70, spec 34.2 and 34.7), read and never written.

Each track in <instruments> carries `clipInstances`: 24 hex digits a block - start tick, length, and which clip,
counted from 0 in <sessionClips>. Bit 31 set means the clip is one of <arrangementOnlyTracks> instead. A bar is
`96 << inputTickMagnitude` ticks (384 in ER01 and PT01). Proven on Nigel's ER01, 19 Dec 2026.

Everything here is in whole bars, counted from 1, because the grid is. A block that starts or ends inside a bar
counts for a bar when it is the one playing for most of it."""
from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET

_DECL = re.compile(rb"<\?xml[^>]*\?>")
KINDS = {"midi": "midi", "midiChannel": "midi", "mpeZone": "midi", "kit": "kit", "sound": "synth",
         "audioTrack": "audio", "cvChannel": "cv", "cv": "cv"}


def was_read(card) -> bool:
    """Has this card ever been filled from a song file?"""
    return bool(card is not None and (card.d.get("deluge") or {}).get("file"))


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _track(el, n: int) -> dict:
    kind = KINDS.get(el.tag, el.tag)
    name = (el.get("presetName") or el.get("name") or "").strip()
    ch = None
    if kind == "midi":
        ch = _int(el.get("channel"), -1) + 1 or None
        suffix = _int(el.get("suffix"), -1)
        key = f"midi{ch}" + (chr(ord("a") + suffix) if 0 <= suffix < 26 else "")
    elif kind == "cv":
        key = f"cv{_int(el.get('channel')) + 1}"
    else:
        # a kit, synth or audio track is found by its name, the way the Deluge itself finds it
        key = f"{kind}:{name.lower() or n}"
    return {"key": key, "kind": kind, "channel": ch, "deluge_name": name, "blocks": []}


def _clip(el) -> dict:
    """A clip's identity is what it PLAYS, so it is still the same clip after the song is saved again and its
    place in the list has moved."""
    h = hashlib.sha1()
    notes = 0
    for row in el.iter("noteRow"):
        data = next((v for k, v in sorted(row.attrib.items()) if k.startswith("noteData")), "")
        if len(data) > 2:
            notes += 1
            h.update(f"{row.get('drumIndex') or row.get('y') or row.get('yNote')}:{data};".encode())
    if el.tag == "audioClip":
        notes = 1
        h.update((el.get("filePath") or "").encode())
    h.update(str(el.get("length")).encode())
    return {"id": h.hexdigest()[:10] if notes else "silent", "name": (el.get("clipName") or "").strip(),
            "section": _int(el.get("section")), "owner": _owner(el)}


def _owner(el) -> str:
    if el.get("midiChannel") is not None:
        s = _int(el.get("midiChannelSuffix"), -1)
        return f"midi{_int(el.get('midiChannel')) + 1}" + (chr(ord("a") + s) if 0 <= s < 26 else "")
    kind = ("audio" if el.tag == "audioClip" else
            "kit" if el.find("kitParams") is not None or el.get("instrumentPresetFolder", "").upper() == "KITS"
            else "synth")
    return f"{kind}:{(el.get('trackName') or el.get('instrumentPresetName') or '').lower()}"


def _blocks(hexes: str, clips: list, only: list, bar: int) -> dict:
    """-> {bar number: clip}, each bar given to the block that plays most of it."""
    hexes = (hexes or "").strip()
    hexes = hexes[2:] if hexes[:2].lower() == "0x" else hexes
    best: dict = {}
    for i in range(0, len(hexes) - 23, 24):
        try:
            pos, length, code = (int(hexes[i + j:i + j + 8], 16) for j in (0, 8, 16))
        except ValueError:
            continue
        pool, at = (only, code & 0x7FFFFFFF) if code >> 31 else (clips, code)
        if length <= 0 or at >= len(pool):                 # 0xFFFFFFFF is a block with no clip in it
            continue
        for b in range(pos // bar, (pos + length - 1) // bar + 1):
            share = min(pos + length, (b + 1) * bar) - max(pos, b * bar)
            if share > best.get(b + 1, (0, None))[0]:
                best[b + 1] = (share, pool[at])
    return {b: c for b, (_s, c) in best.items()}


def all_names(song) -> dict:
    """Every name in the song that Sync can write: {track/clip: name, MIDI track: name}, empty ones too."""
    out = {}
    for el in song.iter():
        if el.tag in ("instrumentClip", "audioClip"):
            c = _clip(el)
            out.setdefault(f"{c['owner']}/{c['id']}", c["name"])
    inst = song.find("instruments")
    for el in inst if inst is not None else []:
        if KINDS.get(el.tag) == "midi":
            t = _track(el, 0)
            out[t["key"]] = t["deluge_name"]
    return out


def read(data: bytes) -> dict | None:
    """-> {"view": "arranger" | "song" | "none", "bars", "tracks", "clips"}, or None when it can't be read.

    Tracks come in the order the Deluge shows them, top row first: its file lists them from the bottom up.
    A song with nothing in its arranger is shown by its song-view sections instead, one column each."""
    try:
        root = ET.fromstring(b"<deluge-file>" + _DECL.sub(b"", data or b"") + b"</deluge-file>")
    except ET.ParseError:
        return None
    song = root.find("song")
    if song is None:
        return None
    bar = 96 << min(8, max(0, _int(song.get("inputTickMagnitude"), 2)))
    session = [_clip(c) for c in (song.find("sessionClips") if song.find("sessionClips") is not None else [])]
    extra = song.find("arrangementOnlyTracks")
    only = [_clip(c) for c in (extra if extra is not None else [])]
    inst = song.find("instruments")
    tracks, names, end = [], {}, 0

    def put(track, by_bar):
        for b in sorted(by_bar):
            c = by_bar[b]
            if c["name"]:
                names.setdefault(f"{track['key']}/{c['id']}", c["name"])
            last = track["blocks"][-1] if track["blocks"] else None
            if last and last[1] == b - 1 and last[2] == c["id"]:
                last[1] = b
            else:
                track["blocks"].append([b, b, c["id"]])

    els = list(inst) if inst is not None else []
    for n, el in enumerate(els):
        t = _track(el, n)
        put(t, _blocks(el.get("clipInstances") or el.get("trackInstances") or "", session, only, bar))
        end = max([end] + [b[1] for b in t["blocks"]])
        tracks.append(t)
    view = "arranger" if end else "none"
    if not end and session:
        order = sorted({c["section"] for c in session})
        for t in tracks:
            col = {}
            for c in session:
                if c["owner"] == t["key"]:
                    col.setdefault(order.index(c["section"]) + 1, c)
            put(t, col)
        end = len(order) if any(t["blocks"] for t in tracks) else 0
        view = "song" if end else "none"
    return {"hash": hashlib.sha1(data).hexdigest(), "view": view, "bars": end, "tracks": [t for t in reversed(tracks) if t["blocks"]], "clips": names,
            "names": all_names(song),
            # by the same count as `patterns.model.clips_in_song`, so a matched pattern finds its clip here
            "at": [f"{o}/{i}" for o, i in ((_owner(c), _clip(c)["id"]) for c in song.iter("instrumentClip"))]}
