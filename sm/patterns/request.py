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
        out.append("Already tried and thrown away for this song — don't write these again: "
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
    """f: genre, part, count, key, scale, bars, bpm, style, ids (list), revise (pattern ID), revise_what,
    extra; song (1.51) and feedback (1.53, the song's feedback.json as read)."""
    lines = []
    if f.get("vary"):
        # 1.52 (Nigel, 12 Dec 2026: *I might ask for a drum pattern for a song and i like it, then i can ask
        # for variations on that pattern for scenes like intro, break, rise, chorus, verse*). A variation is
        # a NEW pattern that keeps the one he liked: the request names the parent so Claude reads it, and
        # names each section so one request covers the whole set of them.
        secs = [x for x in (f.get("sections") or []) if x]
        song = f.get("song") or {}
        what = song.get("label") or song.get("id") or ""
        lines.append(f"Studio Manager — variations of {f['vary']}"
                     + (f" for {what}" if what else "") + ".")
        if secs:
            lines.append("One for each of these sections, each on its own: " + ", ".join(secs) + ".")
        else:
            lines.append(f"{int(f.get('count') or 1)} of them, each on its own.")
        lines.append("Keep what makes it that pattern — its feel, its kit, its key and its tempo. Change "
                     "what the section needs: an intro is thinner, a break drops the kick, a rise builds, "
                     "a fill goes at the end of a phrase.")
        if f.get("ids"):
            ids = f["ids"]
            lines.append(f"Use ID {ids[0]}." if len(ids) == 1 else "Use IDs " + ", ".join(ids) + ".")
        lines.append(f'Set "section" in each file to the section it is for, and "from" to {f["vary"]}.')
        if f.get("vary_what"):
            lines.append(f"What to change: {f['vary_what'].strip()}")
    elif f.get("revise"):
        lines.append(f"Studio Manager — revise {f['revise']}.")
        if f.get("revise_what"):
            lines.append(f"What to change: {f['revise_what'].strip()}")
        lines.append("Keep its ID; the older revision goes to the folder's Archive.")
    else:
        g = f.get("genre") or "Psy Chill"
        part = f.get("part") or "Drums"
        secs = [x for x in (f.get("sections") or []) if x]
        n = len(secs) or int(f.get("count") or 1)
        song = f.get("song") or {}
        if song:
            # 1.51 (Nigel, 12 Dec 2026: *I want to move away from generic genre-based patterns to
            # song-specific patterns*). The song is the subject, so it is named first and its own key, scale
            # and tempo are the defaults — a pattern written for a song that is in a different key is a
            # misfit the card would then report.
            what = song.get("label") or song.get("id") or ""
            each = ", each on its own" if n > 1 and MAIN not in secs else ""
            lines.append(f"Studio Manager — {n} new {part.lower()} pattern{'s' if n != 1 else ''} for "
                         f"{what}{each}.")
            if song.get("sketch"):
                lines.append("This song is a sketch: its ID changes when it becomes a real song, and the app "
                             "renames the patterns with it, so write them for the song as it is now.")
        else:
            each = ", each on its own," if n > 1 and MAIN not in secs else ""
            lines.append(f"Studio Manager — {n} new {g.lower()} {part.lower()} pattern{'s' if n != 1 else ''}"
                         f"{each} for any song.")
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
        lines.append(f"Plays on {PLAYS_ON.get(part, part)}.")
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
        # 1.20: say which standards each pattern has to suit, so they arrive declaring them (Nigel, 3 Dec 2026)
        if part in ("Drums", "Perc"):
            want = [x for x in (f.get("standards") or []) if x]
            if want:
                lines.append(f'Set "standards": {json.dumps(want)} in each file, '
                             "so each one is checked against those too. Leave a standard out of that list for any "
                             "pattern it can't take — the checker names the voices it would lose.")
    if f.get("extra"):
        lines.append(f["extra"].strip())
    song = f.get("song") or {}
    if song:
        folder = "Studio › Patterns › Songs › " + (song.get("label") or song.get("id") or "")
        lines += verdict_lines(f.get("feedback") or {})
        lines.append("Please read the feedback.json in that song's folder first, check each pattern, and save each "
                     f"one as its own .pmpat file in {folder}.")
    else:
        g = f.get("genre") or "Psy Chill"
        folder = ("Studio › Patterns › AI › Claude › " + m.genre_folder(g).replace(os.sep, " › ")
                  + f" › {f.get('part') or 'Drums'}")
        lines.append("Please read the feedback.json in that genre and part first, check each pattern, and save each "
                     f"one as its own .pmpat file in {folder}.")
    return "\n".join(lines)


MAIN = "Chorus"


def section_lines(secs: list, ids: list) -> list:
    """1.59 (Nigel, 12 Dec 2026: *The chorus will always default as the main pattern, with variations
    usually built off of that*). One pattern per ticked section. With Chorus among them it is written FIRST
    as the main pattern and every other section is a variation of it, pointing back with "from"; without
    it each section is a pattern of its own. The IDs are paired with their sections so none is mixed up."""
    out = []
    if not secs:
        if ids:
            out.append(f"Use ID {ids[0]}." if len(ids) == 1 else f"Use IDs {ids[0]} to {ids[-1]}.")
        return out
    named = [f"{s} — {i}" if i else s for s, i in zip(secs, list(ids) + [""] * len(secs))]
    if MAIN in secs:
        main_id = ids[secs.index(MAIN)] if len(ids) == len(secs) else ""
        rest = [s for s in secs if s != MAIN]
        out.append("Write the Chorus first: it is the main pattern."
                   + (f" Then one variation of it for each of: {', '.join(rest)}." if rest else ""))
        if rest:
            out.append("A variation keeps what makes the Chorus that pattern — its feel, its kit, its key and its "
                       "tempo — and changes what its section needs: an intro is thinner, a break drops the kick, "
                       "a rise builds, a fill goes at the end of a phrase.")
            parent = main_id or "the Chorus pattern's ID"
            out.append(f'Set "from" to {parent} in each variation.')
    else:
        out.append("One pattern for each of these sections, each on its own: " + ", ".join(secs) + ".")
    if ids:
        out.append("Use these IDs: " + "; ".join(named) + ".")
    out.append('Set "section" in each file to the section it is for.')
    return out


def genre_names() -> list[str]:
    return list(GENRES)
