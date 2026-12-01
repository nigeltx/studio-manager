"""AI as a source, in every library (1.10, spec 19).

What an AI writes is original material, so it goes where original material goes: into Sources, under an AI
heading with a folder per AI. One rule in all four libraries instead of a different side door in each.
"""
from __future__ import annotations

import json
import os

import pytest

from sm.patches.library import layout as PL
from sm.patches.library import scanner as PS
from sm.patches.library import search as psearch
from sm.patches.ui.models import TYPE_LABEL, is_ai
from sm.patterns import library as L
from sm.samples.library import layout as SL


# ---------------------------------------------------------------- the shape, in every library

def test_every_library_has_an_ai_source():
    assert PL.SOURCE_TYPES[0] == "AI" and "ai" in PL.LIB_TYPES
    assert SL.SOURCE_TYPES[0] == "AI"
    assert L.SOURCES[0] == L.CLAUDE == os.path.join("AI", "Claude")


def test_an_ai_folder_is_named_for_its_ai():
    assert PL.ai_dir("/lib", "sub37") == os.path.join("/lib", "Sub 37", "Sources", "AI", "Claude")
    assert PL.ai_dir("/lib", "sub37", "Somebody Else").endswith(os.path.join("AI", "Somebody Else"))
    assert SL.ai_dir("/lib").endswith(os.path.join("AI", "Claude"))


def test_the_scanner_reads_an_ai_patch_as_a_source_with_the_ai_as_its_pack():
    assert PS.classify(["Sub 37", "Sources", "AI", "Claude", "BS219 Tar Pit.syx"]) == ("sub37", "ai", "Claude")
    assert PS.classify(["Sub 37", "Sources", "User", "x.syx"]) == ("sub37", "user", None)
    assert PS.TYPES["ai"] == "ai"


def test_the_app_may_add_to_an_ai_source_without_it_counting_as_the_library_changing():
    """Factory, Paid and Free are other people's; User and AI are added to by the app itself."""
    assert set(PL.ADDED_TO) == {"user", "ai"}
    assert all(t in PL.LOCKED_TYPES for t in PL.ADDED_TO)


# ---------------------------------------------------------------- the mark

def test_an_ai_patch_is_marked():
    assert is_ai({"types": "ai"}) and is_ai({"types": "ai,user"})
    assert not is_ai({"types": "user,factory"}) and not is_ai({"types": ""}) and not is_ai({})
    assert TYPE_LABEL["ai"] == "AI"


def test_search_finds_an_ai_source_and_one_ai_by_name():
    sql, args = psearch.build("source:ai")
    assert "s.type=?" in sql and args == ["ai"]
    sql, args = psearch.build("source:claude")
    assert "s.type='ai'" in sql and args == ["claude"]
    with pytest.raises(psearch.QueryError):
        psearch.build("source:nonesuch")


# ---------------------------------------------------------------- the one-time move

def pattern(folder, pid, name):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{pid} {name}.pmpat"), "w", encoding="utf-8") as fh:
        json.dump({"format": "pattern-manager-pattern", "schema": 1, "id": pid, "name": name, "revision": 1,
                   "genre": "psy chill", "part": "bass", "kind": "melodic", "bars": 4,
                   "key": {"root": "D", "scale": "phrygian"}, "bpm": [95, 110], "notes": []}, fh)


def test_the_claude_folder_moves_into_the_ai_source(tmp_path):
    root = str(tmp_path)
    pattern(os.path.join(root, "Claude", "Psy Chill", "Bass"), "PCBS014", "Velvet Roll")
    os.makedirs(os.path.join(root, "Claude", "Archive", "Sets", "PC01 Velvet Dusk"))
    assert L.is_library(root)                                   # an old library is still a library

    moved = L.move_to_ai(root)

    assert moved == ["Claude"]
    assert not os.path.exists(os.path.join(root, "Claude"))
    assert os.path.isfile(os.path.join(root, "AI", "Claude", "Psy Chill", "Bass", "PCBS014 Velvet Roll.pmpat"))
    assert os.path.isdir(os.path.join(root, "AI", "Claude", "Archive", "Sets", "PC01 Velvet Dusk"))
    assert L.is_library(root)


def test_moving_twice_does_nothing_the_second_time(tmp_path):
    root = str(tmp_path)
    pattern(os.path.join(root, "Claude", "Psy Chill", "Bass"), "PCBS014", "Velvet Roll")
    assert L.move_to_ai(root) == ["Claude"]
    assert L.move_to_ai(root) == []
    assert L.move_to_ai(str(tmp_path / "nothing here")) == []


def test_a_half_moved_library_is_folded_in_rather_than_overwritten(tmp_path):
    """If something has already made AI\\Claude, the old folder's genres move in beside what is there."""
    root = str(tmp_path)
    pattern(os.path.join(root, "Claude", "Psy Chill", "Bass"), "PCBS014", "Velvet Roll")
    pattern(os.path.join(root, "AI", "Claude", "Psygoa", "Drums"), "PGDR007", "Steel Gallop")

    moved = L.move_to_ai(root)

    assert moved == [os.path.join("Claude", "Psy Chill")]
    assert os.path.isfile(os.path.join(root, "AI", "Claude", "Psy Chill", "Bass", "PCBS014 Velvet Roll.pmpat"))
    assert os.path.isfile(os.path.join(root, "AI", "Claude", "Psygoa", "Drums", "PGDR007 Steel Gallop.pmpat"))
    assert not os.path.exists(os.path.join(root, "Claude"))


def test_a_moved_pattern_keeps_its_id(tmp_path):
    """IDs are the genre, the part and a number — the folder has never been part of one — so the move
    renumbers nothing. The app moves before it scans, which is why a scan only ever sees the new place."""
    from sm.patterns.db import DB
    root = str(tmp_path / "Patterns")
    pattern(os.path.join(root, "Claude", "Psy Chill", "Bass"), "PCBS014", "Velvet Roll")
    db = DB(str(tmp_path / "db"))
    assert {p.pid for p in L.scan(root, db).patterns()} == set()      # nothing is read from the old place

    L.move_to_ai(root)

    lib = L.scan(root, db)
    assert {p.pid for p in lib.patterns()} == {"PCBS014"}
    assert lib.problems == []


def test_make_folders_makes_the_ai_source(tmp_path):
    root = str(tmp_path)
    L.make_folders(root)
    assert os.path.isdir(os.path.join(root, "AI", "Claude"))


# ---------------------------------------------------------------- a song an AI wrote (spec 19.4)

def song_card(folder, sid, name):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{sid}.song"), "w", encoding="utf-8") as fh:
        json.dump({"format": "studio-manager-song", "schema": 1, "id": sid, "name": name,
                   "genre": "psy chill", "status": "in-progress"}, fh)


def test_a_song_an_ai_wrote_is_read_and_marked(tmp_path):
    from sm.studio import Studio
    root = str(tmp_path)
    os.makedirs(os.path.join(root, "Songs"), exist_ok=True)
    song_card(os.path.join(root, "Songs", "PC02 Night Tide"), "PC02", "Night Tide")
    song_card(os.path.join(root, "Songs", "AI", "Claude", "PC03 Glass Road"), "PC03", "Glass Road")

    st = Studio(root).scan()

    assert {s.sid for s in st.songs} == {"PC02", "PC03"}
    assert st.ai_songs == {"PC03"}                 # yours is not marked; the AI's is
    assert st.ai_dir().endswith(os.path.join("Songs", "AI", "Claude"))


def test_songs_of_your_own_are_untouched_by_the_ai_folder(tmp_path):
    from sm.studio import Studio
    root = str(tmp_path)
    song_card(os.path.join(root, "Songs", "PC02 Night Tide"), "PC02", "Night Tide")
    st = Studio(root).scan()
    assert {s.sid for s in st.songs} == {"PC02"} and st.ai_songs == set()
