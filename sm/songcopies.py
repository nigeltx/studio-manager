"""Make a song copy of a song (spec 15.2): the old song's patch and sample copies copied as the new song's own.
The pattern copies are copied by Studio.make_song_copy; these two need the Patches and Samples libraries."""
from __future__ import annotations

import os
import shutil


def copy_patch_copies(win, old, new) -> list[str]:
    """Every patch song copy of the old song (in <Synth>\\Songs\\<old song>) copied into the new song's folder, the
    name's song ID changed (PG04A → PG05A). Take 5 and Syntakt copies are renamed inside; a Sub 37 copy can't be, so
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
