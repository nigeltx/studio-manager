"""Make a song copy of a song (spec 15.2): the old song's patch and sample copies copied as the new song's own.
The pattern copies are copied by Studio.make_song_copy; these two need the Patches and Samples libraries."""
from __future__ import annotations

import os
import re
import shutil


def copy_patch_copies(win, old, new) -> list[str]:
    """Every patch song copy of the old song (in <Synth>\\Songs\\<old song>) copied into the new song's folder, the
    name's song ID changed (PG04A → PG05A). A Take 5 copy is renamed inside; a Sub 37 copy can't be, so
    it is copied as it is and you save it on the synth under the new name. -> the new file names."""
    db = win._open_patch_db()
    if db is None:
        return []
    from sm.patches.library import songcopy
    from sm.patches.library.scanner import Scanner
    root = db.setting("library_root") or ""
    rows = db.q("SELECT DISTINCT p.hash, p.synth, p.name, p.data, sf.rel FROM patch p JOIN live_origin po "
                "ON po.patch_id=p.id JOIN source_file sf ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id "
                "WHERE s.type='songs'")
    made = []
    for r in rows:
        parts = r["rel"].replace("\\", "/").split("/")
        if len(parts) < 4 or not parts[2].upper().startswith(old.sid.upper()):
            continue
        name = (r["name"] or "").upper()
        new_name = new.sid + name[len(old.sid):] if name.startswith(old.sid.upper()) else name
        try:
            path = songcopy.make_copy(root, r["synth"], r["data"], new.sid, new.label, new_name)
        except ValueError:                           # the Sub 37: the file as it is
            folder = songcopy.folder_for(root, r["synth"], new.sid, new.label)
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, songcopy.file_name(r["synth"], new_name))
            shutil.copy2(os.path.join(root, r["rel"]), path)
        made.append(os.path.basename(path))
    if made:
        Scanner(db.path, [(root, "library")]).run()
        win.link_patch_copies(only=new.sid)
    return made


def copy_sample_copies(win, old, new) -> list[tuple[str, str]]:
    from sm.samples.library import songcopies
    root = os.path.join(win.settings.get("studio_root", ""), "Samples")
    if not os.path.isdir(root):
        return []
    made = songcopies.copy_for_new_song(root, old.sid, new.sid, new.label)
    for cid, origin in made:
        c = songcopies.find(root, cid)
        if c is not None:
            win.add_sample_to_song(new.sid, cid, songcopies.card_rel(c), origin)
    return made


def copy_effect_copies(studio_root, old, new) -> list[str]:
    """1.62: each device's copy of the old song, copied as the new song's own. The card already says `song`
    for those devices (the card is copied whole), so the copies are what makes that true."""
    from sm.effects import library as EL
    if not studio_root or not os.path.isdir(EL.effects_root(studio_root)):
        return []
    lib = EL.Library(studio_root)
    made = []
    for dev in lib.all_devices:                 # a retired device's copy is the song's too (1.69)
        c = lib.song_copy(dev.code, old.sid)
        if c is None:
            continue
        try:
            lib.make_song_copy(c, new.sid, new.label)
            made.append(dev.name)
        except FileExistsError:
            pass
    return made


# --------------------------------------------------------------------- where a song's copies live
# 1.30: the one place that knows where a song's copies are kept. Was private to sm/regenre.py, which looked for
# them under the song's bare ID ("Patterns\\Songs\\PG04") while every library actually names the folder after the
# song ("Patterns\\Songs\\PG04 Ember Gate") — see songcopy.folder_for, samples.songcopies.folder_for and
# patterns.library.song_folder, which all keep an existing folder whose name merely STARTS with the ID. So Change
# genre found nothing to rename in any library. Its tests built bare-ID folders, so they passed on broken code.
COPY_DIRS = (("Patterns", os.path.join("Patterns", "Songs")),
             ("Samples", os.path.join("Samples", "Songs")),
             ("Kits", os.path.join("Kits", "{synth}", "Songs")),
             ("Patches", os.path.join("Patches", "{synth}", "Songs")),
             ("Effects", os.path.join("Effects", "{synth}", "Songs")))    # 1.62: one folder per DEVICE
# 1.46: "Syntakt" was in this list. His Syntakt folders on Drive are left alone by his instruction, so a
# song-copy folder under Patches\Syntakt\Songs keeps the ID it has when that song's genre changes, instead
# of being renamed with the rest. That leaves an orphan, not an ambiguity: an ID is never freed anywhere in
# the app, so PG04 can never come to mean a second song, and nothing reads Patches\Syntakt any more.
from sm import instruments as _instruments     # noqa: E402 - 1.69: every installed instrument's folder (spec 33)
SYNTHS = tuple(i.dir_name for i in _instruments.all())


def names_song(name: str, sid: str) -> bool:
    """True when a folder called `name` is song `sid`'s. The ID is matched at the start, case ignored, and what
    follows must end the name or separate from it — so 'PG04' and 'PG04 Ember Gate' match and 'PG041 Other' does
    not."""
    return bool(re.match(re.escape(sid) + r"(?=$|[ _.\-])", name or "", re.I))


def find_dir(base: str, sid: str) -> str | None:
    """The folder under `base` that is this song's, however it is named. -> its path, or None."""
    try:
        for n in sorted(os.listdir(base)):
            if names_song(n, sid) and os.path.isdir(os.path.join(base, n)):
                return os.path.join(base, n)
    except OSError:
        pass
    return None


def copy_dirs(studio_root: str, sid: str) -> list[tuple[str, str]]:
    """Every library folder that holds this song's own copies, with what it is called. -> [(what, folder)]."""
    out = []
    for what, pattern in COPY_DIRS:
        names = _effect_devices(studio_root) if what == "Effects" else SYNTHS
        for synth in (names if "{synth}" in pattern else (None,)):
            base = os.path.join(studio_root, pattern.format(synth=synth) if synth else pattern)
            d = find_dir(base, sid)
            if d is not None:
                out.append((f"{what} ({synth})" if synth else what, d))
    return out


def _effect_devices(studio_root: str) -> list[str]:
    """1.62: Effects has a folder per device, and a device is Nigel's to add (sm/effects/devices.py), so the list
    is read off the disk rather than written here — a fixed list would leave a new pedal's copies behind when a
    song is renamed, the 1.46 Syntakt orphan again."""
    base = os.path.join(studio_root, "Effects")
    try:
        return sorted(n for n in os.listdir(base) if not n.startswith("_") and os.path.isdir(os.path.join(base, n)))
    except OSError:
        return []
