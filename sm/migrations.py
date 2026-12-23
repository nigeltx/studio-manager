"""Every one-time move, in one place, run once (1.19.1).

Each release that changed a folder on Drive left behind a move to bring an older Studio up to date, and each
was wired in wherever it happened to be convenient. By 1.19 there were five, and every launch walked Drive
five times over to find there was nothing to do. Worse, three of them lived in the Patterns window's own
start-up, so on a PC that already had a Studio they did not run until the Patterns section was opened for the
first time — while Songs reads Patterns\\AI\\Claude the moment it starts.

So: all of them here, in the order they must happen, run from MainWindow.rescan before anything reads a
library, and skipped entirely once `settings["migrations_done"]` says this Studio is up to date.

Each step is still idempotent on its own, which is what makes the whole thing safe: if the level is ever lost
or a Studio is opened on an older app and then on this one, running them again does nothing. A step that
fails does NOT mark the work done, so it is tried again next time rather than quietly skipped for ever — a
Drive that was offline or syncing must not cost Nigel a migration.

Not here: samples `reorganize`, which asks before it moves anything and so belongs to the Samples section;
and `make_folders`, which makes a missing library and is not a one-time move at all.
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger("sm.migrations")

KEY = "migrations_done"


def _marker(root: str) -> list[str]:
    from sm import marker
    out = []
    for lib in ("Patterns", "Patches", "Samples", "Kits", "Songs"):
        out += [f"{lib}: {line}" for line in marker.adopt(os.path.join(root, lib))]
    return out


def _kits(root: str) -> list[str]:
    """1.14 moved the Syntakt kits out of the patch library and into Studio\\Kits. 1.26 removed the Syntakt
    side altogether, so moving any left behind would put back exactly what was taken out. The step stays in
    the list and does nothing, because dropping it would renumber the migrations that follow it. (1.46 took
    the instrument out of the rest of the app; this step is still a no-op and still has to stay.)"""
    return []


def _patterns_to_ai(root: str) -> list[str]:
    from sm.patterns import library as L
    return list(L.move_to_ai(os.path.join(root, "Patterns")) or [])


def _patterns_genres(root: str) -> list[str]:
    from sm.patterns import library as L
    return list(L.split_genre_folders(os.path.join(root, "Patterns")) or [])


def _patterns_sets(root: str) -> list[str]:
    from sm.patterns import library as L
    return list(L.retire_sets(os.path.join(root, "Patterns")) or [])


def _patterns_trig(root: str) -> list[str]:
    """1.50: TRIG left DRUMS-2 (the library's layout then), so a note on row 15 addressed a row it had not got."""
    from sm.patterns import library as L
    return list(L.drop_trig_rows(os.path.join(root, "Patterns")) or [])


def _mpc_packs(root: str) -> list[str]:
    """1.43: a pack's kept MPC originals follow its placement, and the record follows them.

    `mpcsources.DEFAULTS` was rewritten from Akai's own published lists of what ships with an MPC, which
    moved fourteen of Nigel's twenty-one packs to `factory` - six that he had placed `free`, F9 Apollo that he
    had placed `paid`, and seven he had never been asked about. So seven folders under
    `Kits\\MPC\\Sources` are in the wrong tier, and this puts them right.

    **The move and the record have to travel together, or Revert dies.** Each entry's `original` is the path
    of Akai's untouched file, stored relative to the Kits root since 1.38, and `original_for`'s only fallback
    builds a path from the kit's CURRENT name while the kept original still carries Akai's - which misses for
    every one of the 453 renamed kits. So a moved folder with a stale record is 236 kits whose original cannot
    be found, which is the whole of Revert for them. That is why this is a migration and not a batch job: one
    pass, on one machine, in an order that cannot leave the two disagreeing for long.

    **It is driven by the record, not by what is on disk.** Where each pack's originals sit NOW comes from the
    stored paths themselves rather than from a guess at the old tier, so a pack someone has already moved by
    hand is simply seen where it is.

    **And it heals an interrupted run.** A whole-folder rename then a save is two steps, so a crash between
    them leaves files moved and paths stale. Every run therefore repoints any entry whose original is missing
    from where the record says and present where the table says - which is also what makes it idempotent, so
    re-running it on a Studio that is already right does nothing at all.
    """
    from sm.kits.library import mpcrecord, mpcsources
    kits = os.path.join(root, "Kits")
    if not os.path.isdir(kits):
        return []
    rec = mpcrecord.Record(kits)
    if not rec.entries:
        return []
    table = mpcsources.read(kits)

    titles = {}                                       # identifier -> title, for the originals folder's name
    for ent in rec.entries.values():
        pid = ent.get("pack_id") or ""
        if pid and ent.get("pack"):
            titles.setdefault(pid, ent["pack"])

    groups = {}                                       # the folder each pack's originals sit in now
    for key, ent in rec.entries.items():
        stored = (ent.get("original") or "").replace("\\", "/")
        if stored:
            groups.setdefault(stored.rpartition("/")[0], []).append(key)

    out = []
    for old_rel, keys in sorted(groups.items()):
        pid = rec.entries[keys[0]].get("pack_id") or ""
        want_dir = mpcsources.originals_dir(kits, pid, titles.get(pid, ""), table, titles)
        if not want_dir:
            continue                                  # not placed: `keep_original`'s own fallback still stands
        want_rel = mpcsources.rel_to_root(kits, want_dir).replace("\\", "/")
        if want_rel.lower() == old_rel.lower():
            continue
        old_dir = mpcsources.abs_from_root(kits, old_rel.replace("/", os.sep))
        try:
            if os.path.isdir(old_dir) and not os.path.exists(want_dir):
                os.makedirs(os.path.dirname(want_dir), exist_ok=True)
                os.replace(old_dir, want_dir)         # one rename: nothing is left half-moved and no leftovers
            else:
                os.makedirs(want_dir, exist_ok=True)  # a part-done run, or someone moved some of them by hand
                for key in keys:
                    name = os.path.basename((rec.entries[key].get("original") or "").replace("\\", "/"))
                    src = os.path.join(old_dir, name)
                    dst = os.path.join(want_dir, name)
                    if name and os.path.isfile(src) and not os.path.exists(dst):
                        os.replace(src, dst)
                if os.path.isdir(old_dir) and not os.listdir(old_dir):
                    os.rmdir(old_dir)                 # the folder this step just emptied, never a kept file
        except OSError as err:
            out.append(f"Kits: MPC originals {old_rel} -> {want_rel} failed ({err})")
            continue

        fixed = 0
        for key in keys:
            ent = rec.entries[key]
            name = os.path.basename((ent.get("original") or "").replace("\\", "/"))
            if name and os.path.isfile(os.path.join(want_dir, name)):
                ent["original"] = mpcsources.rel_to_root(kits, os.path.join(want_dir, name))
                fixed += 1
        if fixed:
            rec.save()                                # per pack, so at most one pack is ever out of step
            was, now = old_rel.split("/"), want_rel.split("/")
            out.append(f"Kits: {titles.get(pid) or pid} originals {was[2] if len(was) > 2 else old_rel} -> "
                       f"{now[2] if len(now) > 2 else want_rel} ({fixed} kits)")
    return out


def _syntakt_sound_lines(root: str) -> list[str]:
    """1.46: take the Syntakt's sound lines out of every song card (Nigel, 10 Dec 2026, asked for them to be
    stripped rather than left in place).

    This is the one migration that edits a song card, so it is the one that has to be careful. **What it
    removes is written down first**, to `Songs\\_Studio Manager\\syntakt-sounds-removed.json`, before any
    card is saved - a card is the only record of which sound a song used on which synth, and the instrument
    leaving the app is no reason for that to stop being recoverable. The file is keyed by song ID and holds
    the lines exactly as they were, so a line can be put back by hand.

    It does not touch the card's old `syntakt` KIT block. That key has been left in the file unread since
    1.26 on purpose (`sm/song.py`), and a kit is not a sound line.

    Idempotent: a card with no Syntakt sound line is not rewritten, so a second run saves nothing and adds
    nothing to the record. A card that cannot be read is left alone and said so in the log, never
    half-written - the same rule the rest of the app follows for a file it does not understand.
    """
    import json
    from sm import marker, song as S
    songs = os.path.join(root, "Songs")
    if not os.path.isdir(songs):
        return []
    out, taken = [], {}
    for name in sorted(os.listdir(songs)):
        folder = os.path.join(songs, name)
        if not os.path.isdir(folder) or name.lower() in marker.SKIP:
            continue
        for f in sorted(os.listdir(folder)):
            if not f.lower().endswith(".song"):
                continue
            path = os.path.join(folder, f)
            try:
                card = S.load(path)
            except S.SongError as e:
                out.append(f"{f} left alone ({e})")
                continue
            lines = card.sounds()
            gone = [x for x in lines if (x.get("synth") or "").lower() == "syntakt"]
            if not gone:
                continue
            taken[card.sid] = gone
            lines[:] = [x for x in lines if (x.get("synth") or "").lower() != "syntakt"]
            card.save()
            out.append(f"{card.label}: {len(gone)} sound line{'' if len(gone) == 1 else 's'} removed")
    if taken:
        own = os.path.join(songs, marker.NAME)
        os.makedirs(own, exist_ok=True)
        rec = os.path.join(own, "syntakt-sounds-removed.json")
        was = {}
        if os.path.isfile(rec):
            try:
                was = json.load(open(rec, encoding="utf-8")) or {}
            except (OSError, ValueError):
                was = {}
        was.update(taken)
        tmp = rec + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(was, fh, indent=1, ensure_ascii=False)
        os.replace(tmp, rec)
        out.append(f"what was removed is in Songs\\{marker.NAME}\\syntakt-sounds-removed.json")
    return out


def _drums3_send(root: str) -> list[str]:
    """1.57: the pattern send moves from MPC to DRUMS-3 with the kits (Nigel, 12 Dec 2026: *Migrate to the
    drums-3 standard*). A saved `send_standards` wins over `DEFAULT_SENDS`, and every PC that has ever opened
    the mapping card has one saying ["MPC"] - so without this the new default would only ever reach a new
    install, and his sends would go on writing MPC rows at kits whose pads had moved.

    Only a choice that is exactly the old default is changed: a list he ticked by hand (DRUMS-2, two
    standards) is his and is left alone. It runs ONCE per PC, recorded in ui.json beside the setting it
    changes, so ticking MPC again later is never undone by a Studio whose level was lost."""
    from sm.patterns import standards as S
    from sm.ui import style
    if style.ui_get("drums3_send_moved"):
        return []
    v = style.ui_get("send_standards")
    old = style.ui_get("send_standard")
    was = ([S.resolve(x) for x in v if isinstance(x, str)] if isinstance(v, list)
           else [S.resolve(old)] if old else None)
    out: list[str] = []
    if was == ["MPC"]:
        style.ui_set("send_standards", ["DRUMS-3"])
        out.append("patterns are now sent in DRUMS-3 (were MPC)")
    style.ui_set("drums3_send_moved", True)
    return out


def _patterns_drums3(root: str) -> list[str]:
    """1.58: the library is written in DRUMS-3 (Nigel, 12 Dec 2026: *make sure that they are now DRUMS-3*).
    Every kit .pmpat outside Archive is rewritten, its DRUMS-2 hash written down first. See
    `library.to_drums3`."""
    from sm.patterns import library as L
    return list(L.to_drums3(os.path.join(root, "Patterns")) or [])


def _drums2_send(root: str) -> list[str]:
    """1.58: DRUMS-2 is retired, so it cannot be sent any more. A send list he ticked with DRUMS-2 in it has
    that tick moved to DRUMS-3, which is what a DRUMS-2 tick now means (the library's own standard); the
    rest of his ticks are his and are kept. `mapping.chosen_standards` also skips a retired name, so a second
    PC is safe before this has run there."""
    from sm.ui import style
    v = style.ui_get("send_standards")
    if not isinstance(v, list) or "DRUMS-2" not in v:
        return []
    now: list = []
    for x in v:
        x = "DRUMS-3" if x == "DRUMS-2" else x
        if x not in now:
            now.append(x)
    style.ui_set("send_standards", now)
    return [f"the DRUMS-2 tick is now DRUMS-3 ({', '.join(n or 'own' for n in now)})"]


def _unletter_sections(root: str) -> list[str]:
    """1.61: sections lose their letters (Nigel, 13 Dec 2026: *no more A, B, C*), keeping the latest of each
    lettered section. See `library.unletter_sections`."""
    from sm.patterns import library as L
    return list(L.unletter_sections(root) or [])


def _song_duplicates(root: str) -> list[str]:
    """1.61.1: the same tidy again, now also clearing a song's duplicate patterns (Nigel, 13 Dec 2026: *I
    still have a ton of duplicate patterns in Glass Choir*). A PC that ran 1.61.0 has the step above marked
    done, and 1.61.0 left IM02's leftovers alone, so this is a step of its own rather than a fix to that
    one. `library.unletter_sections` is idempotent, so on a PC that skips straight here it simply runs
    once."""
    from sm.patterns import library as L
    return list(L.unletter_sections(root) or [])


# What 1.62 wrote as Julianna's studio default, when it was a send loop on OUT 1+2 and so fully wet.
JULIANNA_LOOP = {"Rate": "9:00", "Depth": "10:00", "Lag": "12:00", "D-C-V": "5:00", "Shape": "Sine", "Div": "♩",
                 "Rate from": "Knob", "Expression assigned to": "None"}


def _julianna_in_line(root: str) -> list[str]:
    """1.72: Julianna went in line on the Sub 37 on 21 Dec 2026 and the Mercury X took its loop, so its default is the
    Setup Guide's in-line one (D-C-V at 12:00, Depth 9:00). Only a default nobody has touched is changed."""
    from sm.effects import devices as DV
    from sm.effects import library as L
    if not os.path.isdir(L.effects_root(root)):
        return []
    lib = L.Library(root)
    s = lib.defaults.get("JU")
    if s is None or s.values != JULIANNA_LOOP:
        return []
    s.d["values"] = dict(next(d for d in DV.builtin() if d.code == "JU").defaults)
    s.save()
    return ["Julianna's studio default is the in-line one now"]


def _cq_channels(root: str) -> list[str]:
    """1.72.1: the mixer's channels and sends to Setup Guide v3.5's names, every value kept under its socket's new
    name (library._setting does the carrying). A studio default nobody has touched takes the guide's new levels."""
    from sm.effects import devices as DV
    from sm.effects import library as L
    if not os.path.isdir(L.effects_root(root)):
        return []
    lib, said = L.Library(root), []
    dev = lib.device("CQ")
    if dev is None:
        return []
    for s in lib.every("CQ"):
        if not s.d.get("carried"):
            continue
        if s.kind == "default" and s.values == DV.cq_carry(DV.CQ_OLD_DEFAULT):
            s.d["values"] = dict(dev.defaults)
            said.append("the mixer's studio default is Setup Guide v3.5's now")
        else:
            said.append(f"{s.label}: the mixer's channels have their new names")
        s.save()
    return said


# (what it is called in the log, the function). Order matters: the marker folders are renamed first, because
# everything after it writes into one, and the kits move must happen before any kit is read.
STEPS = (
    ("the library folders' one name", _marker),
    ("the kits into the Kits library", _kits),
    ("the Claude folder into AI", _patterns_to_ai),
    ("the genre folders into genre and sub-genre", _patterns_genres),
    ("the pattern sets retired", _patterns_sets),
    ("the MPC originals into the right tier", _mpc_packs),
    ("the Syntakt's sound lines out of the song cards", _syntakt_sound_lines),
    ("the TRIG notes out of the pattern library", _patterns_trig),
    ("the pattern send onto DRUMS-3", _drums3_send),
    ("the pattern library into DRUMS-3", _patterns_drums3),
    ("a DRUMS-2 send tick onto DRUMS-3", _drums2_send),
    ("the lettered sections down to one each", _unletter_sections),
    ("a song's duplicate patterns down to one", _song_duplicates),
    ("Julianna in line on the Sub 37", _julianna_in_line),
    ("the mixer's channels renamed for Setup Guide v3.5", _cq_channels),
)

LEVEL = len(STEPS)


def done(settings) -> bool:
    try:
        return int(settings.get(KEY) or 0) >= LEVEL
    except (TypeError, ValueError):
        return False


def run(settings, root: str) -> list[str]:
    """Bring one Studio up to date. -> what changed, for the log. Silent and free once there is nothing to do."""
    if not root or not os.path.isdir(root) or done(settings):
        return []
    said: list[str] = []
    ok = True
    for what, fn in STEPS:
        try:
            for line in fn(root) or []:
                said.append(f"{what}: {line}")
        except OSError as e:
            ok = False
            log.warning("Couldn't finish %s: %s", what, e)
    if ok:
        settings[KEY] = LEVEL          # only when every step got through; otherwise try again next time
    for line in said:
        log.info("%s", line)
    return said
