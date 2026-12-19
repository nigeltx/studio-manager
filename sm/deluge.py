"""Read Deluge (spec section 7): the songs in SONGS, over USB (the Community Firmware's file commands, the same route
as the Sample Manager and Pattern Manager) or from the card in a reader. Nothing is ever written to the Deluge.

A song file lists every sample it uses (fileName / filePath), every synth and kit, and every MIDI clip with the
program it selects (midiBank / midiSub / midiPGM; 128 = NONE). Read Deluge puts these on the song's card, keeps a
dated copy of each changed song in the song's Deluge folder, and checks each MIDI clip selects the card's song copy.
"""
from __future__ import annotations

import glob
import hashlib
import html
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from sm import grid as G
from sm import song as S
from sm.instruments.deluge import arranger
from sm.patterns import model as PM

log = logging.getLogger("sm.deluge")
TOP = "SONGS"
NONE = 128
_DECL = re.compile(rb"<\?xml[^>]*\?>")


@dataclass
class DelugeSong:
    path: str                    # SONGS/PG04.XML
    size: int
    mtime: float
    data: bytes = b""
    problem: str = ""
    samples: list = field(default_factory=list)      # card paths
    synths: list = field(default_factory=list)       # preset names of the song's synths
    kits: list = field(default_factory=list)
    midi: list = field(default_factory=list)         # {channel, bank, sub, pgm, name}
    bpm: float = 0.0                                 # 1.47: the song's tempo, worked out from the timer tick
    clips: list = field(default_factory=list)        # 1.47: SongClips that have notes (sm.patterns.model)
    root: str = ""                                   # 1.48: the song's key, off <song rootNote>
    scale: str = ""                                  # 1.48: its scale, named from <modeNotes>
    mode: list = field(default_factory=list)         # 1.48: the raw intervals, when they name no scale we know

    @property
    def base(self) -> str:
        return os.path.splitext(os.path.basename(self.path))[0]

    @property
    def sid(self) -> str:
        return S.id_in(self.base)

    @property
    def hash(self) -> str:
        return hashlib.sha1(self.data).hexdigest() if self.data else ""


def bpm_of(tpt, frac, magnitude) -> float:
    """The Deluge's tempo as a BPM number. It does not store one (1.47).

    What it stores is how long a timer tick lasts, in AUDIO SAMPLES at 44,100 Hz: `timePerTimerTick` is the
    whole part and `timerTickFraction` the fraction, scaled by 2^32. `inputTickMagnitude` says how many ticks
    go to a beat, as 24 << magnitude.

        BPM = 60 x 44,100 / (samples per tick x 24 x 2^magnitude)

    **`timerTickFraction` is UNSIGNED**, which is the one thing worth proving rather than assuming: Nigel's
    PT01 holds timePerTimerTick=192, timerTickFraction=-1096267876, inputTickMagnitude=2. Read unsigned it
    gives exactly 143.0000 BPM; read as a signed negative it gives 143.7458, which is not a tempo anybody
    sets. An exact integer to ten significant figures is the proof that the unsigned reading is right.

    Returns 0.0 when the attributes are missing or nonsense, and the caller leaves the card's BPM alone."""
    try:
        tpt, frac, mag = int(tpt), int(frac), int(magnitude)
    except (TypeError, ValueError):
        return 0.0
    per_tick = tpt + (frac % 2 ** 32) / 2 ** 32
    ticks_per_beat = 24 * 2 ** mag
    if per_tick <= 0 or ticks_per_beat <= 0:
        return 0.0
    return round(60 * 44100 / (per_tick * ticks_per_beat), 2)


def key_of(song) -> tuple[str, str, list]:
    """The song's key and scale off the `<song>` element (1.48, Nigel: *Get the key and scale selections from
    the actual ones on the deluge*).

    Two attributes, and neither is a name. **`rootNote` is a MIDI note number**, not a pitch class: Nigel's
    PT01 holds 66, which is F#4 — so the key is `rootNote % 12`, and the octave it was typed in is not part
    of a key. **The scale is a list of intervals**, `<modeNotes><modeNote>` text values from the root, which
    is the Deluge's own way of storing it: PT01's are [0, 2, 3, 5, 7, 8, 10], an exact match for `minor` in
    `patterns.model.SCALES`. So the Deluge says PT01 is F# minor.

    Matching the intervals is EXACT, never nearest. The Deluge lets you switch any note of the scale on and
    off, so a set of intervals that is one note away from minor is a scale the app has no name for, not
    minor — and calling it minor would make `studio.misfits` judge every pattern against the wrong scale.
    Such a set comes back as the root, an empty scale and the intervals themselves, and the caller leaves
    the card's scale alone and says what it read.

    Returns ("", "", []) when the song does not say.
    """
    if song is None:
        return "", "", []
    pc = _int(song.get("rootNote"))
    root = PM.NAMES[pc % 12] if pc is not None else ""
    mode = []
    el = song.find("modeNotes")
    if el is not None:
        for c in el:
            if c.tag != "modeNote":
                continue
            v = _int((c.text or "").strip() or c.get("value"))
            if v is not None:
                mode.append(v % 12)
    scale = next((n for n, iv in PM.SCALES.items() if iv == mode), "") if mode else ""
    return root, scale, mode


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parse(data: bytes, path: str = "", size: int = 0, mtime: float = 0.0) -> DelugeSong:
    ds = DelugeSong(path, size or len(data), mtime, data)
    body = _DECL.sub(b"", data)
    try:
        root = ET.fromstring(b"<deluge-file>" + body + b"</deluge-file>")   # older files have several top elements
    except ET.ParseError as e:
        ds.problem = f"Can't read the song file: {e}"
        return ds
    seen = set()
    for el in root.iter():
        for a in ("fileName", "filePath"):
            v = el.get(a)
            if v:
                p = html.unescape(v).replace("\\", "/").lstrip("/")
                if p.lower() not in seen:
                    seen.add(p.lower()); ds.samples.append(p)
        if el.tag == "fileName" and (el.text or "").strip():
            p = el.text.strip().replace("\\", "/").lstrip("/")
            if p.lower() not in seen:
                seen.add(p.lower()); ds.samples.append(p)
    inst = root.find(".//instruments")
    if inst is not None:
        for el in inst:
            if el.tag == "sound":
                ds.synths.append(el.get("presetName") or el.get("name") or "")
            elif el.tag == "kit":
                ds.kits.append(el.get("presetName") or el.get("name") or "")
    # MIDI clips (checked on Nigel's PT01, 28 Nov 2026): <instrumentClip midiChannel="15"> with the channel counted
    # from 0 (15 = channel 16); the program is in midiBank / midiSub / midiPGM, left out when it is NONE.
    for el in root.iter("instrumentClip"):
        ch = _int(el.get("midiChannel"))
        if ch is None:
            continue
        vals = {k: _int(el.get(a)) for k, a in (("bank", "midiBank"), ("sub", "midiSub"), ("pgm", "midiPGM"))}
        vals = {k: (None if v is None or v == NONE else v) for k, v in vals.items()}
        ds.midi.append({"channel": ch + 1, **vals, "name": el.get("clipName") or ""})
    song = root.find("song") if root.tag != "song" else root
    if song is not None:
        ds.bpm = bpm_of(song.get("timePerTimerTick"), song.get("timerTickFraction"),
                        song.get("inputTickMagnitude", "0"))
        ds.root, ds.scale, ds.mode = key_of(song)
    try:
        ds.clips = PM.clips_in_song(data)
    except PM.PatternFileError as e:            # a clip we cannot read is not a reason to lose the whole song
        log.warning("Couldn't read the clips in %s: %s", path, e)
    return ds


# ---------------------------------------------------------------- reading
def find_cards() -> list[str]:
    roots = []
    try:
        import psutil
        for p in psutil.disk_partitions(all=False):
            r = p.mountpoint
            if os.path.isdir(os.path.join(r, TOP)) and os.path.isdir(os.path.join(r, "SAMPLES")):
                roots.append(r)
    except Exception:  # noqa: BLE001
        pass
    return roots


def read_card(root: str, progress=None, cache=None, only=None) -> list[DelugeSong]:
    base = os.path.join(root, TOP)
    if not os.path.isdir(base):
        raise FileNotFoundError(f"No SONGS folder on {root}")
    names = sorted(n for n in os.listdir(base) if n.lower().endswith(".xml") and (only is None or only(n)))
    out = []
    for i, n in enumerate(names):
        if progress:
            progress(i, len(names), n)
        p = os.path.join(base, n)
        st = os.stat(p)
        rel = f"{TOP}/{n}"
        data = (cache or {}).get((rel, st.st_size, st.st_mtime))
        if data is None:
            with open(p, "rb") as f:
                data = f.read()
        out.append(parse(data, rel, st.st_size, st.st_mtime))
    return out


def read_usb(progress=None, cache=None, link=None, only=None) -> list[DelugeSong]:
    from sm.usb.link import connect, fat_time
    own = link is None
    link = link or connect()
    try:
        found = []
        for it in link.listdir("/" + TOP):
            name = it.get("name", "")
            if name in (".", "..") or it.get("attr", 0) & 0x10 or not name.lower().endswith(".xml"):
                continue
            if only is not None and not only(name):
                continue
            found.append((f"{TOP}/{name}", int(it.get("size", 0)), fat_time(it.get("date", 0), it.get("time", 0))))
        out = []
        for i, (rel, size, mtime) in enumerate(sorted(found)):
            if progress:
                progress(i, len(found), rel)
            data = (cache or {}).get((rel, size, mtime))
            if data is None:
                data = link.read("/" + rel)
            out.append(parse(data, rel, size, mtime))
        return out
    finally:
        if own:
            link.close_link()


def read(source: str, progress=None, cache=None, only=None):
    """→ (songs, how). source: 'usb' or a card's drive / folder. `only(file name)` reads just some of them."""
    if source == "usb":
        return read_usb(progress, cache, only=only), "USB"
    return read_card(source, progress, cache, only), f"card {source}"


def read_song(source: str, sid: str, progress=None):
    """One song's files, for Sync (1.70): never from the cache, because over USB the Deluge gives no date and a
    song saved again at the same size would look unchanged - and the Deluge is the truth."""
    return read(source, progress, only=lambda n: S.id_in(os.path.splitext(n)[0]) == sid)


class SongMoved(RuntimeError):
    """The song on the Deluge is not the one that was just read: it was saved again in between."""


def write_song(source: str, ds: DelugeSong, data: bytes, label: str, progress=None, target=None):
    """Put a song file back on the Deluge in place of the one just read (1.71, spec 34.6). -> the send's Plan.

    Through Patterns' own `send.apply`: written under another name, read back, and only an exact copy takes the
    song's name; the old one goes to SM_TRASH. Refuses (`SongMoved`) unless the file there is still byte for byte
    the one that was read."""
    from sm.patterns import send
    t = target or send.open_target(source)
    try:
        if not t.exists(ds.path) or t.read(ds.path) != ds.data:
            raise SongMoved(f"{ds.base} was saved again on the Deluge")
        plan = send.Plan(how=t.how)
        plan.lines.append(send.Line("replace", "", label, ds.path, old=ds.path, data=data,
                                    hash=send.file_hash(data), note="names from the song card"))
        return send.apply(plan, t, progress)
    finally:
        if target is None:
            t.close()


def undo_song(source: str, rec: dict, target=None) -> list[dict]:
    """Take a Sync's write back, unless the song has been saved on the Deluge since. -> the steps, with results."""
    from sm.patterns import send
    t = target or send.open_target(source)
    try:
        steps = send.undo_plan(rec)
        return send.apply_undo(steps, t, send.song_entries(t, [s["src"] for s in steps]))
    finally:
        if target is None:
            t.close()


# ---------------------------------------------------------------- matching and filling cards
def songs_for(files: list[DelugeSong], sid: str) -> list[DelugeSong]:
    """The Deluge songs that belong to a card: named with its ID (PG04, PG04A, PG04 anything); newest first."""
    return sorted([f for f in files if f.sid == sid], key=lambda f: (f.mtime, f.path), reverse=True)


def sample_id_for(path: str, index: list) -> str:
    """A card path → its Sample Manager ID: from the ID the card's file name starts with, else by library path."""
    from sm.studio import SAMPLE_ID
    base = os.path.basename(path)
    parts = path.replace("\\", "/").upper().split("/")
    if len(parts) >= 4 and parts[0] == "SAMPLES" and parts[1] == "SONGS":       # 1.1: a song copy, PG04 KK
        return os.path.splitext(base)[0].upper().replace("_", " ")
    m = SAMPLE_ID.match(base.upper())
    if m:
        return m.group(1)
    low = base.lower()
    for s in index:
        if os.path.basename(s.get("file", "")).lower() == low:
            return s["id"]
    return ""


def apply(card, ds: DelugeSong, studio) -> list[str]:
    """Put what the Deluge song uses on the card; keep a dated copy. Returns what changed, in words."""
    said = []
    old = {s.get("path", "").lower(): s for s in card.samples()}
    audio_of = {s.get("id"): s.get("audio") for s in studio.samples if s.get("id")}   # 1.19.2
    new = []
    for p in ds.samples:
        line = dict(old.get(p.lower(), {}))
        sid = sample_id_for(p, studio.samples)
        line.update({"path": p, "id": sid})
        # 1.19.2: keep the sample's audio identity on the line, so a line can follow its ID when Set type changes
        # it (Studio.follow_sample_ids), the way a sound line follows its patch by hash
        if audio_of.get(sid):
            line["audio"] = audio_of[sid]
        new.append(line)
    new.sort(key=lambda x: not x.get("path", "").upper().startswith("SAMPLES/SONGS/"))     # song copies first
    if [s["path"] for s in new] != [s.get("path") for s in card.samples()]:
        said.append(f"{len(new)} samples")
    card.d["samples"] = new
    # the song's Deluge synths (spec 4.2): a line each, keeping what you typed (role, plays in)
    lines = [x for x in card.sounds() if x.get("synth") == "deluge"]
    have = {x.get("name", "").lower(): x for x in lines}
    for name in ds.synths:
        if not name or name.lower() in have:
            continue
        origin = next((p["id"] for p in studio.patches if p.get("synth") == "deluge"
                       and p.get("name", "").lower() == name.lower()), "")
        card.sounds().append({"synth": "deluge", "name": name, "origin": origin, "role": "", "plays_in": []})
        said.append(f"Deluge sound {name}")
    # 1.47: the tempo (Nigel: *the song sheet should also pull bpm from the deluge*). The instrument wins, so
    # the sheet always says what actually plays; a reading of 0 means the file did not say, and the card keeps
    # what it had rather than being blanked.
    if ds.bpm:
        now, was = S.tidy_bpm(ds.bpm), card.d.get("bpm")
        if was != now:
            said.append(f"BPM {now}" + (f" (was {was})" if was else ""))
        card.d["bpm"] = now
    said += _apply_key(card, ds)
    said += _apply_patterns(card, ds, studio)
    said += G.apply(card, arranger.read(ds.data), studio)            # 1.70: after the patterns, which name sections
    card.d["deluge"] = {"file": ds.path, "read": time.strftime("%Y-%m-%dT%H:%M"), "size": ds.size,
                        "hash": ds.hash, "midi": ds.midi, "kits": ds.kits}
    keep_copy(card, ds)
    return said


def _apply_key(card, ds: DelugeSong) -> list[str]:
    """Put the Deluge's key and scale on the card (1.48). The instrument wins, as it does for the tempo.

    Two things are deliberately NOT blanked. A song that does not say its root leaves the card's key alone,
    the same rule the tempo follows. And a scale whose intervals name nothing in `model.SCALES` leaves the
    card's SCALE alone while still taking the root: the Deluge can hold a seven-note set the app has no name
    for, and overwriting a scale Nigel typed with "" would lose it to a reading that had nothing to offer in
    its place. What it reads is said either way, so a scale the app cannot name is visible rather than silent.
    """
    said = []
    if not ds.root:
        return said
    k = dict(card.d.get("key") or {})
    was = f"{k.get('root', '')} {k.get('scale', '')}".strip()
    k["root"] = ds.root
    if ds.scale:
        k["scale"] = ds.scale
    card.d["key"] = k
    now = f"{k.get('root', '')} {k.get('scale', '')}".strip()
    if now != was:
        said.append(f"Key {now}" + (f" (was {was})" if was else ""))
    if ds.mode and not ds.scale:
        said.append("the Deluge's scale is " + ", ".join(str(i) for i in ds.mode)
                    + " from the root, which is no scale the app knows - its own scale is kept")
    return said


def _apply_patterns(card, ds: DelugeSong, studio) -> list[str]:
    """Put the song's own clips on the card (1.47, Nigel: *populate the pattern based on what is actually in
    the deluge*).

    A clip carries its notes and nothing else - no name, no link to the pattern file it came from - so each
    one is hashed and looked up in the library (`Studio.pattern_hashes`). What the card gets is one line per
    clip, in the song's own order:

      * a clip that matches a library pattern is that pattern, `from` "deluge";
      * **a clip that matches nothing is still listed** (Nigel's choice), with what is known about it - which
        section it is in, how many bars, which kit it plays. A clip edited on the Deluge after it was loaded
        matches nothing, and hiding it would make the card claim the song has fewer parts than it has.

    A line already on the card that no clip matches is **kept, not dropped**, and marked `not_in_song`: it is
    something Nigel added by hand, often a pattern he means to use, and Read Deluge is not a reason to throw
    away what he typed. So the card can say three things - in the song, in the song but not in the library,
    and on the card but not in the song - and all three are true at once."""
    want = studio.pattern_hashes() if ds.clips else {}
    near_to = studio.pattern_notes() if ds.clips else {}
    lines, matched = [], set()
    at = (arranger.read(ds.data) or {}).get("at") or [] if ds.clips and ds.data else []
    # Numbered 1..n among the clips that HAVE notes, not by their raw position in the file: PT01's two are
    # the 5th and 6th instrumentClips, and a card that said "Clip 4" and "Clip 5" with no 1-3 anywhere would
    # be pointing at something Nigel cannot see. `SongClip.index` keeps the real position for a log.
    # 1.70: a transition's clips are the grid's, not patterns: ER01 has 21 of them, and every one would have been
    # listed as "not in the library".
    for n, c in enumerate([c for c in ds.clips if not c.transition], 1):
        pid, how, score = match_clip(c.pattern, want, near_to)
        line = {"id": pid if how in ("hash", "notes") else "", "from": "deluge",
                "clip": {"n": n, "at": c.index, "section": c.section, "bars": c.pattern.bars,
                         "notes": len(c.pattern.notes), "kit": c.kit_name, "kind": c.pattern.kind}}
        if c.index < len(at):                     # 1.70.1: which of the grid's clips this is
            line["clip"]["play"] = at[c.index]
        if how == "notes":
            # The same hits, played with the instrument's own velocities. Said on the card, because "the
            # same pattern" and "the same pattern exactly" are different things to know.
            line["clip"]["how"] = "same notes"
        if how == "near":
            line["near"] = {"id": pid, "score": score}
            pid = ""
        if pid:
            matched.add(pid)
            old = next((x for x in card.patterns() if x.get("id") == pid), None)
            if old:                               # keep whatever was typed against it
                line = {**old, **line}
        lines.append(line)
    kept = [{**x, "not_in_song": True} for x in card.patterns()
            if x.get("id") and x.get("id") not in matched]
    card.d["patterns"] = lines + kept
    said = []
    if ds.clips:
        n_matched = sum(1 for x in lines if x.get("id"))
        said.append(f"{len(lines)} clip{'' if len(lines) == 1 else 's'}" + (f", {n_matched} from patterns" if n_matched else ""))
    if kept:
        said.append(f"{len(kept)} pattern{'' if len(kept) == 1 else 's'} on the card the song doesn't use")
    return said


NEAR = 0.5          # below this, "closest to" says nothing useful and the clip is simply not in the library


def match_clip(clip, want: dict, notes_by_id: dict) -> tuple:
    """Which library pattern a clip is, and how that was decided. `(pattern ID, how, score)` (1.48.1).

    Three steps, strictest first:

    1. **the same in every field** - the content hash, trigger rows set aside (`model.song_hashes`);
    2. **the same hits** - the same rows at the same times for the same lengths, which is `how` = "notes";
    3. **the closest thing to it** - `how` = "near", with the score, and only above `NEAR`.

    **Step 1 with the trigger rows out is what fixes his library.** 1.47 hashed the full tuple, TRIG
    included, and every drum pattern he owned carried 16 notes on that row - DRUMS-2's row 15, which
    triggered the Syntakt. His Deluge clips no longer have it, so nothing matched and the card called his
    whole library "not in the library" (what he called poor on 12 Dec 2026). With TRIG set aside his two
    PT01 clips are their patterns EXACTLY, in every field.

    **Step 2 is a safety net, not what his files needed.** Editing velocity on the instrument is a real
    thing to do, and then the hits are still the pattern while the tuple is not. It is tried only after the
    exact hash and is said on the card, because "the same pattern" and "the same pattern exactly" are
    different things to know. Velocity and probability stay part of `content_hash`, which answers a
    different question - *is this card file the one we wrote?* - and is left exactly as it was.

    A first pass at this reported velocity and probability drift on his own files. That was wrong: it
    compared a clip against the wrong pattern. The step stays because it is cheap and sound, not because
    his library needed it.

    Step 3 does not guess: under half the notes in common, the nearest pattern is not evidence of anything.
    """
    for h in PM.song_hashes(clip):
        if h in want:
            return want[h], "hash", 1.0
    mine = PM.note_positions(clip)
    if not mine:
        return "", "", 0.0
    best, score = "", 0.0
    for pid, theirs in notes_by_id.items():
        # 1.58: a pattern may be measured in more than one set of rows - its own, DRUMS-3, and the retired
        # DRUMS-2 that every song saved before 1.57 holds its clips in - so `theirs` can be a tuple of them.
        for one in (theirs if isinstance(theirs, (list, tuple)) else (theirs,)):
            if one == mine:
                return pid, "notes", 1.0
            s = PM.closeness(mine, one)
            if s > score:
                best, score = pid, s
    return (best, "near", round(score, 3)) if best and score >= NEAR else ("", "", 0.0)


def keep_copy(card, ds: DelugeSong) -> str:
    """A dated copy of the song file in the song's Deluge folder, when it differs from the last one kept."""
    if not card.folder or not ds.data:
        return ""
    d = os.path.join(card.folder, "Deluge")
    os.makedirs(d, exist_ok=True)
    for n in sorted(os.listdir(d), reverse=True):
        if n.lower().startswith(ds.base.lower()) and n.lower().endswith(".xml"):
            try:
                with open(os.path.join(d, n), "rb") as f:
                    if f.read() == ds.data:
                        return ""
            except OSError:
                pass
            break
    when = ds.mtime if ds.mtime and ds.mtime > 631152000 else time.time()   # over USB the Deluge gives no date
    stamp = time.strftime("%Y-%m-%d %H%M", time.localtime(when))
    path = os.path.join(d, f"{ds.base} {stamp}.XML")
    if os.path.exists(path):                    # 1.71: a Sync keeps the song before and after it writes, in one minute
        n = 0
        while os.path.exists(path):             # digits sort after the "." so `newest_kept` still finds the newest
            n += 1
            path = os.path.join(d, f"{ds.base} {stamp}{n:02d}.XML")
    with open(path, "wb") as f:
        f.write(ds.data)
    return path


def newest_kept(folder: str) -> str:
    """The newest song file kept for a song, or "". The one finder for what `keep_copy` writes (1.56.1).

    `takeback.song_xml` is the other caller and goes through this rather than globbing the folder itself,
    because the name is this module's own convention and two readers of it would drift."""
    d = os.path.join(folder or "", "Deluge")
    files = sorted(glob.glob(os.path.join(d, "*.XML")) + glob.glob(os.path.join(d, "*.xml")))
    return files[-1] if files else ""


def rematch(card, studio, path: str = "") -> list[str]:
    """Work out the song's pattern lines again from the song file already on the PC (1.56.1).

    **Why this exists.** A card's pattern lines are written by a READ, and a read was the only thing that
    ever asked which pattern a clip is. So when 1.56 took the Deluge's version of a pattern in, the pattern
    on disk became exactly what the clip plays and the card went on saying "closest to IM02 DR (93%)" - the
    one place Nigel would look to see that the two are in sync, still reporting the drift. His words: *when
    i take them in, nothing changes on the song card.*

    It needs no device: `keep_copy` keeps a dated copy of every song file read, which is also where the
    take-back read its clips from, so the clips are already on the PC. **A song with no kept copy is left
    alone rather than blanked** - never having read a song is not the same as a song with no clips.

    The caller must re-read the patterns first (`Studio.read_patterns`), because `pattern_hashes` is cached
    and the whole point is that the patterns on disk have changed under it."""
    if not card.folder:
        return []
    p = path or newest_kept(card.folder)
    if not p:
        return []
    try:
        with open(p, "rb") as f:
            ds = parse(f.read(), p)
    except OSError:
        return []
    if ds.problem:                        # `parse` never raises on bad XML - it says so here
        return []
    return _apply_patterns(card, ds, studio)


def _t(v):
    return "NONE" if v is None else v


def when_text(t: float) -> str:
    return time.strftime("%d %b %H:%M", time.localtime(t)) if t else "never"
