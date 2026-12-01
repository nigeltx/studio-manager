"""The Kits library (1.14): the folder layout, kit IDs, the one-time move, and scanning the tree."""
from __future__ import annotations

import json
import os

from sm.kits.library import ids as kids
from sm.kits.library import kits as K
from sm.kits.library import layout as L
from sm.kits.library import move


def _studio(tmp_path):
    root = tmp_path / "Studio"
    (root / "Patches" / "Syntakt" / "Kits").mkdir(parents=True)
    return str(root)


def _old_kit(studio, slot, name, genre="psy chill", pdf=True):
    folder = os.path.join(move.old_dir(studio), f"{slot} {name}")
    os.makedirs(os.path.join(folder, "Read"), exist_ok=True)
    with open(os.path.join(folder, "kit.json"), "w", encoding="utf-8") as f:
        json.dump({"format": K.FORMAT, "schema": 1, "slot": slot, "name": name, "genre": genre,
                   "tracks": [{"track": 1, "machine": "BD Hard", "values": {}}]}, f)
    if pdf:
        open(os.path.join(folder, f"{slot} {name}.pdf"), "wb").write(b"%PDF-1.4 ")
    open(os.path.join(folder, "Read", "2026-11-30 kit.syx"), "wb").write(b"\xf0\x7f")
    return folder


# ---------------------------------------------------------------- layout
def test_the_tree_is_the_patch_tree(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    assert L.is_library(root)
    assert os.path.isdir(L.ai_dir(root, "syntakt")) and os.path.isdir(L.user_dir(root, "deluge"))
    assert L.ai_dir(root, "syntakt").endswith(os.path.join("Syntakt", "Sources", "AI", "Claude"))
    assert L.songs_dir(root, "syntakt", "PG04").endswith(os.path.join("Syntakt", "Songs", "PG04"))
    L.make_library(root)                                      # calling it again changes nothing


def test_where_a_folder_sits_says_where_a_kit_came_from(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    assert L.where(root, os.path.join(L.ai_dir(root, "syntakt"), "A02 Psybient")) == ("syntakt", "ai", "Claude")
    assert L.where(root, os.path.join(L.user_dir(root, "syntakt"), "H01 Mine")) == ("syntakt", "user", "")
    assert L.where(root, os.path.join(L.songs_dir(root, "syntakt", "PG04"), "A01 x")) == ("syntakt", "songs", "PG04")
    assert L.where(root, os.path.join(L.source_dir(root, "deluge", "paid", "Goldbaby"), "k")) \
        == ("deluge", "paid", "Goldbaby")
    assert L.where(root, str(tmp_path / "elsewhere")) == ("", "", "")


# ---------------------------------------------------------------- IDs
def test_kit_ids_are_sub_genre_then_synth_then_number():
    assert kids.code_for("PC", "syntakt") == "PCSY" and kids.code_for("IA", "deluge") == "IADL"
    assert kids.code_for("", "syntakt") == "UNSY" and kids.code_for("ZZ", "syntakt") == "UNSY"
    assert kids.fmt("PCSY", 1) == "PCSY001" and kids.fmt("PCSY", 1234) == "PCSY1234"
    assert kids.split("PCSY001") == ("PC", "SY", 1)
    assert kids.is_id("PCSY001") and not kids.is_id("PC001") and not kids.is_id("KK001")
    assert kids.synth_of("PCSY001") == "syntakt" and kids.synth_of("IADL007") == "deluge"


def test_numbers_count_up_per_code_and_are_never_reused(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    reg = kids.Registry(root)
    assert reg.take("PC", "syntakt") == "PCSY001"
    assert reg.take("PC", "syntakt") == "PCSY002"
    assert reg.take("IA", "syntakt") == "IASY001"             # its own series
    assert reg.take("PC", "deluge") == "PCDL001"              # and so is each synth's
    assert reg.save()
    again = kids.Registry(root)                               # another run, or another PC on the same Drive
    assert again.take("PC", "syntakt") == "PCSY003"           # never back to 001, even if 001 and 002 are gone


# ---------------------------------------------------------------- the move
def test_the_old_kits_folder_moves_whole(tmp_path):
    studio = _studio(tmp_path)
    _old_kit(studio, "A02", "Psybient")
    _old_kit(studio, "B01", "IDM Ambient", genre="idm ambient")
    assert move.needed(studio)
    assert move.run(studio) == ["A02 Psybient", "B01 IDM Ambient"]
    root = L.kits_root(studio)
    there = os.path.join(L.ai_dir(root, "syntakt"), "A02 Psybient")
    assert os.path.isfile(os.path.join(there, "kit.json"))
    assert os.path.isfile(os.path.join(there, "A02 Psybient.pdf"))        # the guide came with it
    assert os.path.isfile(os.path.join(there, "Read", "2026-11-30 kit.syx"))   # and what was read from the synth
    assert not os.path.isdir(move.old_dir(studio))                        # the empty old folder is taken away
    assert not move.needed(studio) and move.run(studio) == []             # and it only ever runs once


def test_the_move_never_writes_over_a_kit_that_is_already_there(tmp_path):
    studio = _studio(tmp_path)
    _old_kit(studio, "A02", "Psybient")
    root = L.kits_root(studio)
    mine = os.path.join(L.ai_dir(root, "syntakt"), "A02 Psybient")
    os.makedirs(mine)
    open(os.path.join(mine, "kit.json"), "w").write("{}")
    assert move.run(studio) == []
    assert os.path.isfile(os.path.join(move.old_dir(studio), "A02 Psybient", "kit.json"))   # left where it was


# ---------------------------------------------------------------- scanning
def test_scan_finds_every_kit_and_says_where_it_came_from(tmp_path):
    studio = _studio(tmp_path)
    _old_kit(studio, "A02", "Psybient")
    move.run(studio)
    root = L.kits_root(studio)
    mine = K.Kit("H01", "My Kit", "psy chill", tracks=[{"track": 1, "machine": "BD Hard", "values": {}}])
    K.save(mine, root, kind="user")
    song = K.Kit("H02", "PG04 Kit", "psy goa", tracks=[{"track": 1, "machine": "BD Hard", "values": {}}])
    K.save(song, root, kind="songs", who="PG04")

    found = K.scan(root)
    by = {k.label: k for k in found}
    assert set(by) == {"A02 Psybient", "H01 My Kit", "H02 PG04 Kit"}
    assert by["A02 Psybient"].kind == "ai" and by["A02 Psybient"].who == "Claude" and by["A02 Psybient"].is_ai
    assert by["A02 Psybient"].source_label == "AI › Claude"
    assert by["H01 My Kit"].kind == "user" and by["H01 My Kit"].source_label == "User"
    assert by["H02 PG04 Kit"].kind == "songs" and by["H02 PG04 Kit"].source_label == "Song PG04"
    assert all(k.synth == "syntakt" for k in found)
    assert not os.path.isdir(os.path.join(L.synth_dir(root, "syntakt"), "Backups", "x"))


def test_every_kit_gets_an_id_and_keeps_it(tmp_path):
    studio = _studio(tmp_path)
    _old_kit(studio, "A02", "Psybient")                       # a kit.json from before 1.14: no ID in it
    move.run(studio)
    root = L.kits_root(studio)
    first = {k.label: k.kid for k in K.scan(root)}
    assert first["A02 Psybient"] == "PCSY001"                 # Psy › Chill on the Syntakt
    with open(os.path.join(L.ai_dir(root, "syntakt"), "A02 Psybient", "kit.json"), encoding="utf-8") as f:
        assert json.load(f)["id"] == "PCSY001"                # written into the kit, so it travels with it
    assert {k.label: k.kid for k in K.scan(root)} == first    # and scanning again does not change it

    K.save(K.Kit("H01", "Mine", "psy chill", tracks=[]), root, kind="user")
    assert {k.kid for k in K.scan(root)} == {"PCSY001", "PCSY002"}


def test_a_kit_that_will_not_read_is_listed_with_its_problem(tmp_path):
    studio = _studio(tmp_path)
    root = L.kits_root(studio)
    folder = os.path.join(L.user_dir(root, "syntakt"), "H03 Broken")
    os.makedirs(folder)
    open(os.path.join(folder, "kit.json"), "w").write("{not json")
    found = K.scan(root)
    assert len(found) == 1 and found[0].problem and found[0].name == "Broken" and found[0].slot == "H03"
    assert not found[0].kid                                   # nothing broken is given an ID
