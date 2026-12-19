"""Names written into a Deluge song file (1.71, spec 34.4 and 34.6): `clipName` on clips, `presetName` on MIDI tracks,
and nothing else in the file.

The start tag is changed in place, byte for byte, and everything around it is left exactly as the Deluge wrote it.
`build` then reads both versions back and refuses unless the names are the only difference, so a mistake here can stop
a Sync but never spoil a song.

From the firmware (Community 1.3.0): a name goes into the file as it is, with no escaping, so a quote, an ampersand or
an accent would break the song or the name (`clean`). Two clips of one track may not share a name: the Deluge's own
rename screen refuses it. A MIDI track is found by its channel, so naming it is safe; a kit or a synth is found by its
NAME, so those are never touched."""
from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET
from xml.parsers import expat

from sm.instruments.deluge import arranger as A

CLIPS = ("instrumentClip", "audioClip")
_TAG = re.compile(rb'<[^\s/>]+(?:\s+[^\s=>]+\s*=\s*"[^"]*")*\s*/?>')
LONGEST = 40


class NamesError(ValueError):
    """The names can't be written safely; the message says why."""


def clean(name: str) -> str:
    """A name the Deluge can hold: plain letters, with nothing that means something in its file."""
    s = (name or "").replace("&", " and ").replace("–", "-").replace("—", "-").replace("’", "'")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if 32 <= ord(c) < 127 and c not in '<>"')
    return re.sub(r"\s+", " ", s).strip()[:LONGEST].strip()


def _wrapped(data: bytes) -> tuple[bytes, int]:
    """Older files have several top elements, so they are read inside one. The declaration is blanked rather than
    cut, so a place in the result is the same place in the file plus the second number."""
    head = b"<deluge-file>"
    return head + A._DECL.sub(lambda m: b" " * len(m.group()), data) + b"</deluge-file>", len(head)


def scan(data: bytes) -> tuple[list, list]:
    """-> (clips, MIDI tracks), each {"key", "owner", "name", "at"}: `at` is where its start tag is in the file."""
    body, shift = _wrapped(data)
    root = ET.fromstring(body)
    places = {"clip": [], "midi": []}
    path = []
    p = expat.ParserCreate()

    def start(tag, _a):
        if tag in CLIPS:
            places["clip"].append(p.CurrentByteIndex - shift)
        elif path and path[-1] == "instruments" and A.KINDS.get(tag) == "midi":
            places["midi"].append(p.CurrentByteIndex - shift)
        path.append(tag)
    p.StartElementHandler = start
    p.EndElementHandler = lambda _t: path.pop()
    p.Parse(body, True)
    clips = []
    for el in (e for e in root.iter() if e.tag in CLIPS):
        c = A._clip(el)
        clips.append({"key": f"{c['owner']}/{c['id']}", "owner": c["owner"], "name": c["name"]})
    tracks = [{"key": t["key"], "owner": t["key"], "name": t["deluge_name"]}
              for inst in root.iter("instruments") for t in (A._track(el, 0) for el in inst) if t["kind"] == "midi"]
    for things, at in ((clips, places["clip"]), (tracks, places["midi"])):
        if len(things) != len(at):
            raise NamesError("the song's clips couldn't be matched to their places in the file")
        for x, n in zip(things, at):
            x["at"] = n
    return clips, tracks


def _set(tag: bytes, attr: bytes, value: bytes, after: bytes = b"") -> bytes:
    """The start tag with one attribute changed, or added where the Deluge itself would write it."""
    new, n = re.subn(rb'(\s' + attr + rb'=")[^"]*(")', lambda m: m.group(1) + value + m.group(2), tag, count=1)
    if n:
        return new
    if after:
        m = re.search(rb'(\s+)' + after + rb'="[^"]*"', tag)
        if m:
            return tag[:m.end()] + m.group(1) + attr + b'="' + value + b'"' + tag[m.end():]
    m = re.match(rb'<[^\s/>]+', tag)
    gap = re.match(rb'\s+', tag[m.end():])
    return tag[:m.end()] + (gap.group() if gap else b" ") + attr + b'="' + value + b'"' + tag[m.end():]


def _same_but_names(a: bytes, b: bytes) -> bool:
    """Do two song files differ in nothing but the names this module may write?"""
    def bare(data):
        root = ET.fromstring(_wrapped(data)[0])
        for el in root.iter():
            if el.tag in CLIPS:
                el.attrib.pop("clipName", None)
        for inst in root.iter("instruments"):
            for el in inst:
                if A.KINDS.get(el.tag) == "midi":
                    el.attrib.pop("presetName", None)
        return ET.tostring(root)
    return bare(a) == bare(b)


def numbered(name: str, taken: set) -> str:
    """The name, or 'Verse 2', 'Verse 3'... when another clip on the track has it."""
    n, out = 1, name
    while out.lower() in taken:
        n += 1
        out = f"{name} {n}"
    return out


def is_named(have: str, want: str) -> bool:
    """Is this clip called that already, with or without the number that keeps it apart on its track?"""
    return have.lower() == want.lower() or bool(re.fullmatch(re.escape(want) + r" \d+", have, re.I))


def build(data: bytes, clips: dict, tracks: dict) -> tuple[bytes, dict]:
    """Write names into a song. `clips` {track/clip: name}, `tracks` {track: name}.
    -> (the new file, {"clips": {key: [was, now]}, "tracks": {...}, "before": every name, "after": every name}), the same bytes when nothing needed writing."""
    try:
        have, midi = scan(data)
    except (ET.ParseError, expat.ExpatError) as e:
        raise NamesError(f"the song file can't be read: {e}") from e
    edits, did = [], {"clips": {}, "tracks": {}}
    todo = [c for c in have if c["key"] in clips and not is_named(c["name"], clips[c["key"]])]
    ids = {id(c) for c in todo}
    taken = {}
    for c in have:
        if id(c) not in ids and c["name"]:
            taken.setdefault(c["owner"], set()).add(c["name"].lower())
    for c in todo:
        mine = taken.setdefault(c["owner"], set())
        new = numbered(clean(clips[c["key"]]), mine)
        if not new:
            continue
        mine.add(new.lower())
        edits.append((c["at"], b"clipName", new, b""))
        did["clips"].setdefault(c["key"], [c["name"], new])
    for t in midi:
        new = clean(tracks.get(t["key"], ""))
        if new and new != t["name"]:
            edits.append((t["at"], b"presetName", new, b"suffix"))
            did["tracks"][t["key"]] = [t["name"], new]
    out = data
    for at, attr, new, after in sorted(edits, reverse=True):            # from the end, so earlier places hold
        m = _TAG.match(out, at)
        if not m:
            raise NamesError("a clip's start couldn't be found in the song file")
        out = out[:at] + _set(m.group(), attr, new.encode("ascii"), after) + out[m.end():]
    did["before"] = did["after"] = _names(data)
    if edits:
        check(data, out)
        did["after"] = _names(out)
    return out, did


def _names(data: bytes) -> dict:
    return A.read(data)["names"]


def check(old: bytes, new: bytes) -> None:
    """Refuse anything but the names (spec Table 34.5)."""
    try:
        same = _same_but_names(old, new)
        clips, _tracks = scan(new)
    except (ET.ParseError, expat.ExpatError) as e:
        raise NamesError(f"the new song file wouldn't read back: {e}") from e
    if not same:
        raise NamesError("something other than a name would have changed")
    before, _t = scan(old)
    if [c["key"] for c in before] != [c["key"] for c in clips]:
        raise NamesError("a clip would have changed")
    was = {(c["owner"], c["name"].lower()) for c in before
           if c["name"] and [x["owner"] + x["name"].lower() for x in before].count(c["owner"] + c["name"].lower()) > 1}
    seen = set()
    for c in clips:
        k = (c["owner"], c["name"].lower())
        if c["name"] and k in seen and k not in was:
            raise NamesError(f"two clips on one track would both be called {c['name']}")
        seen.add(k)
