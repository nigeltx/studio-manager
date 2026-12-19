"""Request patterns (spec 11.4, Table 11.4): the form's answers written out as one message to paste into the Music
Studio chat, so requests are consistent and nothing is forgotten. The app sends nothing anywhere."""
from __future__ import annotations

import json
import os

from sm import genres as _genres
from sm.patterns import model as m
from sm.patterns.model import PART_TITLES

GENRES = list(_genres.GENRES.values())        # in the list's order (Settings › Genres); remade when it changes


def _refresh_genres():
    GENRES[:] = list(_genres.GENRES.values())


_genres.LISTENERS.append(_refresh_genres)
PARTS = list(PART_TITLES.values())             # Drums, Bass, Chords, Lead, Perc, Arp, FX
PLAYS_ON = {"Drums": "the MPC, DRUMS-3 rows", "Perc": "the MPC, DRUMS-3 rows",
            "Bass": "the SUB 37", "Chords": "the TAKE 5", "Lead": "the Deluge LEAD synth or the Take 5",
            "Arp": "the Take 5 or the Deluge", "FX": "the Deluge"}


def verdict_lines(fb: dict) -> list:
    """1.53: what the song's feedback.json already says, as lines for the request. The DELETED ones are named
    with his reason and the KEPT ones with theirs, because a request that repeats a pattern he has already
    thrown away is the one failure this cycle exists to prevent — and "read the feedback.json" is a step that
    can be done loosely, while a line in the request itself cannot be missed."""
    if not fb:
        return []
    out = []
    gone = [(k, (v or {}).get("why") or "") for k, v in sorted((fb.get("gone") or {}).items())]
    if gone:
        # A section's ID is the same for every pattern it ever has (1.61: PT02 DR Intro, no letters), so it
        # is the old pattern that is not wanted, never the name
        out.append("Already tried and thrown away for this song — don't write these again (an ID here may be "
                   "reused; it is the old pattern that isn't wanted): "
                   + "; ".join(f"{k}" + (f" ({w})" if w else "") for k, w in gone) + ".")
    kept = []
    for k, v in sorted((fb.get("patterns") or {}).items()):
        if not isinstance(v, dict) or v.get("verdict") != "kept":
            continue
        why = v.get("why") or v.get("notes") or ""
        kept.append(f"{k}" + (f" ({why})" if why else ""))
    if kept:
        out.append("Kept for this song, so these are the feel to stay with: " + "; ".join(kept) + ".")
    return out


def build(f: dict) -> str:
    """f: mode ("new" or "replace"), replace (the pattern ID being replaced), replace_section, replace_what,
    sections (one, for a song: ["Intro"]), ids, genre, part, key, scale, bars, bpm, style, extra;
    song (1.51) and feedback (1.53, the song's feedback.json as read).

    1.61 (Nigel, 13 Dec 2026: *I just want the request to nail a section ... So no more A, B, C* and *I can
    only request one part at a time*). A request is ONE pattern: one part of one section. NEW writes a section
    the song hasn't got; REPLACE writes over one it has, keeping its ID and leaving no copy of the old one
    (1.60, his choice). There is no main pattern and no "from": 1.59 made every ticked section a variation of
    the Chorus, which is how a request for an Intro came back with a second Chorus.
    """
    lines = []
    song = f.get("song") or {}
    what = song.get("label") or song.get("id") or ""
    part = f.get("part") or "Drums"
    if f.get("mode") == "replace" or f.get("replace"):
        pid = f.get("replace") or ""
        sec = f.get("replace_section") or ""
        lines.append(f"Studio Manager — replace {pid}" + (f" for {what}" if what else "") + ".")
        lines.append(f"Write a new {part.lower()} pattern in its place"
                     + (f" for the {sec} section" if sec else "") + f", with the same ID, {pid}.")
        if sec:
            lines.append(f'Set "section" and "name" to "{sec}".')
        lines.append(f"Overwrite {pid}.pmpat and don't keep the old one — no Archive copy. "
                     'Set "revision" one higher than the old file\'s.')
        if f.get("replace_what"):
            lines.append(f"What to change: {f['replace_what'].strip()}")
    else:
        g = f.get("genre") or "Psy Chill"
        secs = [x for x in (f.get("sections") or []) if x]
        n = len(secs) or int(f.get("count") or 1)
        each = ", each on its own" if n > 1 else ""
        if song:
            # 1.51 (Nigel, 12 Dec 2026: *I want to move away from generic genre-based patterns to
            # song-specific patterns*). The song is the subject, so it is named first and its own key, scale
            # and tempo are the defaults — a pattern written for a song that is in a different key is a
            # misfit the card would then report.
            if n == 1 and secs:
                lines.append(f"Studio Manager — a new {part.lower()} pattern for the {secs[0]} section of {what}.")
            else:
                lines.append(f"Studio Manager — {n} new {part.lower()} pattern{'s' if n != 1 else ''} for "
                             f"{what}{each}.")
            if song.get("sketch"):
                lines.append("This song is a sketch: its ID changes when it becomes a real song, and the app "
                             "renames the patterns with it, so write them for the song as it is now.")
        else:
            lines.append(f"Studio Manager — {n} new {g.lower()} {part.lower()} pattern{'s' if n != 1 else ''}"
                         f"{each + ',' if each else ''} for any song.")
        lines += section_lines(secs, f.get("ids") or [])
    k, sc = f.get("key") or "", f.get("scale") or ""
    # the song's own only where nothing was typed, so a typed key is never captioned as the song's
    from_song = bool(song) and not (k or sc)
    if from_song:
        k, sc = song.get("key") or "", song.get("scale") or ""
    if k:
        key = f"{k} {sc or '(your choice of scale)'}"
    elif sc:
        key = f"your choice of key, {sc}"
    else:
        key = "your choice of key"
    if from_song and (k or sc):
        key += " — the song's own"
    if part not in ("Drums", "Perc"):
        lines.append(f"Key: {key}.")
    lines.append(f"Length: {f.get('bars') or '4 bars'}.")
    typed = f.get("bpm") or ""
    bpm = typed or song.get("bpm") or ""
    own = " — the song's own" if bpm and not typed and song else ""
    lines.append(f"Tempo: {bpm} BPM{own}." if bpm else "Tempo: a range that suits the genre.")
    if f.get("style"):
        lines.append(f"Style: {f['style'].strip()}.")
    lines.append(f"Plays on {f.get('track') or PLAYS_ON.get(part, part)}.")
    if part in ("Drums", "Perc"):
        # 1.26: drums played a genre kit on another machine, and the request asked for one to be
        # designed with the pattern. That machine is gone; kits are MPC programs now, and the Deluge
        # kit a send writes is rows in note order, which a plain Deluge MIDI kit already is.
        lines.append("Drums play on a Deluge kit built to DRUMS-3.")
        # 1.58: say the layout outright. A drum file that names no layout is read as the library's OLD
        # layout by history, so a file written without one would be read in the wrong rows.
        lines.append('Write every drum pattern in DRUMS-3 rows with "layout": "DRUMS-3" — kick, snare, '
                     "chat, ohat, rim, clap, ride, crash, shaker, toml, tomm, tomh, perc, perc2, perc3, "
                     "perc4, and kick2 for a rumble. There is no vocal row.")
    # 1.60: the "Also suits" ticks are gone (Nigel: *I don't know what the MPC checkbox does*). DRUMS-3 IS
    # the MPC's pad layout, so asking a DRUMS-3 pattern to suit MPC as well asked nothing.
    if f.get("extra"):
        lines.append(f["extra"].strip())
    if song:
        folder = "Studio › Patterns › Songs › " + what
        lines += verdict_lines(f.get("feedback") or {})
        lines.append("Please read the feedback.json in that song's folder first, check each pattern, and save each "
                     f"one as its own .pmpat file in {folder}.")
    else:
        g = f.get("genre") or "Psy Chill"
        folder = ("Studio › Patterns › AI › Claude › " + m.genre_folder(g).replace(os.sep, " › ")
                  + f" › {part}")
        lines.append("Please read the feedback.json in that genre and part first, check each pattern, and save each "
                     f"one as its own .pmpat file in {folder}.")
    return "\n".join(lines)


def section_lines(secs: list, ids: list) -> list:
    """One NEW pattern per section, each a pattern of its own, its ID paired with its section so none is
    mixed up. Since 1.61 a song request is always one section, and the section has no letter: it goes in the
    file's "section" and "name" as well as its ID, which is what stops a list showing "Intro Intro"."""
    out = []
    if not secs:
        if ids:
            out.append(f"Use ID {ids[0]}." if len(ids) == 1 else f"Use IDs {ids[0]} to {ids[-1]}.")
        return out
    pairs = list(zip(secs, list(ids) + [""] * len(secs)))
    if len(secs) == 1:
        s, i = pairs[0]
        out.append(f"Section: {s}" + (f" — ID {i}." if i else "."))
        out.append(f'Set "section" and "name" to "{s}".')
    else:
        out.append("One for each of these sections: " + "; ".join(f"{s} — {i}" if i else s for s, i in pairs) + ".")
        out.append('Set "section" and "name" in each file to its own section.')
    out.append('Each is a new pattern of its own, not a variation of another, so leave "from" empty.')
    return out


def genre_names() -> list[str]:
    return list(GENRES)
