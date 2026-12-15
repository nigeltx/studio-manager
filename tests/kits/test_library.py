"""The kit library, Deluge only (1.26).

Nigel, 3 December 2026: *Remove the syntakt kits functionality and data from app completely. Because you can't
hear, they are not turning out as expected.* These are the parts of the old library tests that still mean
something once the Syntakt side is gone — scanning, IDs, where a kit is filed — plus the two things 1.26 added:
a Syntakt kit.json left on Drive must be listed rather than half-read, and a song's kits are what its card
picks from.
"""
from __future__ import annotations

import json
import os

import pytest

from sm.kits.library import ids as kids
from sm.kits.library import kits as K
from sm.kits.library import layout as L
from sm.kits.library.delugekit import Row


@pytest.fixture()
def library(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    return root


def a_kit(name="PG04", genre="psy goa", rows=3) -> K.Kit:
    return K.Kit(name, genre, rows=[Row(index=i, kind="sound", name=f"r{i}", voice="kick" if not i else "")
                                    for i in range(rows)])


# ---------------------------------------------------------------- the library is one instrument now
def test_only_the_deluge_is_scanned():
    assert "syntakt" not in L.SYNTHS, "1.26: the Syntakt side went"
    assert L.SCANNED == ("deluge",), \
        "1.38: the MPC is in the section, but its Sources holds Akai's program FILES rather than kit " \
        "folders, so walking it for a kit.json would stat hundreds of files on Drive and find nothing"
    assert "mpc" in L.SYNTHS and L.SYNTH_DIR["mpc"] == "MPC"
    assert kids.SYNTH_CODE["deluge"] == "DL"
    assert kids.SYNTH_CODE.get("syntakt") == "SY", \
        "kept so an existing PCSY001 still reads as an ID and its number is never handed out again"


def test_the_library_folders_are_made_for_the_deluge_alone(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    assert os.path.isdir(os.path.join(root, "Deluge", "Sources", "User"))
    assert not os.path.exists(os.path.join(root, "Syntakt")), "nothing lays a Syntakt folder down again"


def test_the_mpc_gets_its_four_source_kinds_and_nothing_it_has_no_feature_for(tmp_path):
    """1.38. The MPC's originals belong in Sources, so the folders are laid down — but Claude does not design
    MPC kits, so an AI folder would be a promise. 1.63: song kits ARE a feature now, so Songs is laid down."""
    root = str(tmp_path / "Kits")
    L.make_library(root)
    for kind in ("Factory", "Paid", "Free", "User"):
        assert os.path.isdir(os.path.join(root, "MPC", "Sources", kind)), kind
    assert not os.path.exists(os.path.join(root, "MPC", "Sources", "AI"))
    assert os.path.isdir(os.path.join(root, "MPC", "Songs"))


def test_scanning_a_library_does_not_walk_the_mpcs_program_files(tmp_path):
    """The guard that keeps Rescan off 453 files on Drive. A program file is not a kit folder, so even if one
    sat beside a kit.json-shaped name there is nothing here to find."""
    root = str(tmp_path / "Kits")
    L.make_library(root)
    pack = os.path.join(root, "MPC", "Sources", "Free", "Classic Drum Machines")
    os.makedirs(pack)
    with open(os.path.join(pack, "Kit-SFM 808 Classy 124.xtd"), "wb") as f:
        f.write(b"not a kit folder")
    assert K.scan(root) == []


# ---------------------------------------------------------------- a kit, saved and read back
def test_a_kit_is_saved_with_an_id_and_read_back(library):
    kit = a_kit()
    folder = K.save(kit, library, kind="songs", who="PG04")
    assert kit.kid.startswith("PGDL") and kids.synth_of(kit.kid) == "deluge"
    assert folder == os.path.join(library, "Deluge", "Songs", "PG04", "PG04")
    back = K.scan(library)
    assert [k.name for k in back] == ["PG04"]
    assert back[0].kid == kit.kid and len(back[0].rows) == 3 and back[0].song == "PG04"


def test_a_kit_keeps_its_id_when_it_is_saved_again(library):
    kit = a_kit()
    K.save(kit, library, kind="songs", who="PG04")
    first = kit.kid
    K.save(kit, library)
    assert kit.kid == first, "an ID belongs to the kit, not to the writing of it"


def test_a_kit_with_no_slot_is_labelled_by_its_name(library):
    kit = a_kit("PG04B")
    assert kit.label == "PG04B", "a Deluge kit has no slot to lead with"
    assert kit.source_label == ""
    kit.kind, kit.who = "songs", "PG04"
    assert kit.source_label == "Song PG04" and kit.song == "PG04"


def test_a_kits_genre_splits_into_family_and_sub(library):
    kit = a_kit(genre="psy goa")
    assert (kit.code, kit.family, kit.sub) == ("PG", "Psy", "Goa")
    assert kit.to_dict()["code"] == "PG"


# ---------------------------------------------------------------- what the song card picks from
def test_by_song_groups_a_songs_kits(library):
    for name, song in (("PG04", "PG04"), ("PG04B", "PG04"), ("PT01", "PT01")):
        K.save(a_kit(name), library, kind="songs", who=song)
    found = K.by_song(K.scan(library))
    assert sorted(found) == ["PG04", "PT01"]
    assert [k.name for k in found["PG04"]] == ["PG04", "PG04B"], "in name order, for the card's list"
    assert len(found["PT01"]) == 1


def test_by_song_leaves_out_a_kit_that_is_not_a_songs(library):
    K.save(a_kit("Scratch"), library, kind="user")
    assert K.by_song(K.scan(library)) == {}


def test_a_kit_is_found_by_its_id(library):
    kit = a_kit()
    K.save(kit, library, kind="songs", who="PG04")
    all_kits = K.scan(library)
    assert K.kit_by_id(all_kits, kit.kid).name == "PG04"
    assert K.kit_by_id(all_kits, "NOPE001") is None


# ---------------------------------------------------------------- what is left of the Syntakt
def test_a_syntakt_kit_json_is_listed_with_its_reason_not_half_read(library):
    """It must not be skipped silently either: a folder that won't read is listed with the problem, so nothing
    on Drive goes quietly missing — the rule the library has always had."""
    folder = os.path.join(library, "Deluge", "Sources", "User", "F01 HT House Tech")
    os.makedirs(folder)
    with open(os.path.join(folder, "kit.json"), "w", encoding="utf-8") as f:
        json.dump({"format": "studio-manager-syntakt-kit", "schema": 2, "slot": "F01",
                   "name": "HT House Tech", "tracks": [{"track": 1, "machine": "BD MODERN"}]}, f)
    found = K.scan(library)
    assert len(found) == 1
    assert found[0].problem and "no longer reads these" in found[0].problem
    assert found[0].rows == [], "and nothing is invented from it"


def test_a_file_that_is_not_a_kit_at_all_says_so(library):
    folder = os.path.join(library, "Deluge", "Sources", "User", "Odd")
    os.makedirs(folder)
    with open(os.path.join(folder, "kit.json"), "w", encoding="utf-8") as f:
        json.dump({"format": "something-else"}, f)
    assert "not a kit file" in K.scan(library)[0].problem


def test_nothing_in_the_app_imports_the_removed_modules():
    """The Syntakt modules are gone; an import left behind would only fail at run time, in whatever window
    happened to reach it first."""
    import pathlib
    gone = ("recipe", "syntaktkits", "demo", "from .grab", "import grab")
    src = pathlib.Path(__file__).resolve().parents[2] / "sm"
    bad = []
    for f in src.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        for name in gone:
            for line in text.splitlines():
                ls = line.strip()
                if ls.startswith(("import ", "from ")) and name in ls:
                    bad.append(f"{f.name}: {ls}")
    assert not bad, bad
