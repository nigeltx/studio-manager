"""Genres split into a genre and a sub-genre (1.12, Nigel 1 Dec 2026).

A code is still two capital letters and every ID keeps its shape. What changed is what the letters mean: the
first is the genre, the second is the sub-genre within it, so a sub-genre's letter only has to be unlike the
others in its own genre — which is why Techno can have both Melodic (M) and Minimal (N).
"""
from __future__ import annotations

import json
import os

import pytest

from sm import genres as G
from sm import song as S
from sm.patterns import library as L
from sm.patterns import model as m


# ---------------------------------------------------------------- the two letters

def test_a_code_is_a_genre_letter_and_a_sub_genre_letter():
    assert G.family_of("PC") == "Psy" and G.sub_of("PC") == "Chill"
    assert G.name_of("PC") == "Psy Chill" and G.label("PC") == "Psy › Chill"
    assert G.folder_parts("PC") == ("Psy", "Chill")


def test_a_sub_genre_letter_need_only_be_unlike_the_others_in_its_genre():
    """Melodic is M in Techno and in IDM; Minimal is N only because Melodic has M in the same genre."""
    assert G.sub_of("TM") == "Melodic" and G.sub_of("IM") == "Melodic"
    assert G.sub_of("TN") == "Minimal"
    assert G.sub_of("TA") == G.sub_of("IA") == G.sub_of("PA") == "Ambient"


def test_every_genre_letter_means_one_genre():
    seen = {}
    for code in G.SUBS:
        fam = G.family_of(code)
        assert seen.setdefault(code[0], fam) == fam, code


def test_an_older_whole_name_still_resolves():
    for old, code in (("psychill", "PC"), ("psytrance", "PT"), ("melodic techno", "TM"),
                      ("idm ambient", "IA"), ("dutch electro", "ED"), ("psybient", "PA"),
                      ("hard techno", "TR"), ("trance", "PT")):
        assert G.code_for(old) == code, old


def test_the_new_name_resolves_however_it_is_written():
    assert G.code_for("Psy Chill") == G.code_for("psy chill") == G.code_for("Psy › Chill") == "PC"


# ---------------------------------------------------------------- the file, and what 1.12 changed

def write_v1(path, rows):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"genres": [{"code": c, "name": n, "short": s} for c, n, s in rows]}, fh)


def test_a_list_written_before_the_split_is_split_on_the_way_in(tmp_path):
    p = str(tmp_path / "genres.json")
    write_v1(p, [("PC", "Psychill", "PSYCHILL"), ("TM", "Melodic Techno", "TECMEL"),
                 ("IA", "IDM Ambient", "IDMAMB"), ("ED", "Dutch Electro", "ELEDUTCH")])
    table = G.read(p)
    assert table == {"PC": ("Psy", "Chill"), "TM": ("Techno", "Melodic"),
                     "IA": ("IDM", "Ambient"), "ED": ("Electro", "Dutch")}
    assert G.read_shorts(p)["PC"] == "PSYCHILL"


def test_the_two_that_could_not_be_split_are_renamed(tmp_path):
    """Psybient's sub-genre is Ambient (A everywhere), and Hard Techno's K is in no part of its name."""
    p = str(tmp_path / "genres.json")
    write_v1(p, [("PB", "Psybient", "PSYBIENT"), ("TK", "Hard Techno", "TECHARD")])
    table = G.read(p)
    assert table == {"PA": ("Psy", "Ambient"), "TR": ("Techno", "Hard")}
    assert "PB" not in table and "TK" not in table


def test_plain_trance_folds_into_psy_trance(tmp_path):
    """T is Techno, so Trance could not be a genre of its own — and it was Psy › Trance all along."""
    p = str(tmp_path / "genres.json")
    write_v1(p, [("PT", "Psytrance", "PSYTRANCE"), ("TR", "Trance", "TRANCE")])
    table = G.read(p)
    assert table == {"PT": ("Psy", "Trance")}
    assert G.read_shorts(p)["PT"] == "PSYTRANCE"        # not TRANCE: the fold keeps the target's own name


def test_nothing_in_use_changed(tmp_path):
    """The only codes on Nigel's Drive are PC, PT, ED, IA, IB and TM, and all six keep their letters."""
    p = str(tmp_path / "genres.json")
    write_v1(p, [("PC", "Psychill", ""), ("PT", "Psytrance", ""), ("ED", "Dutch Electro", ""),
                 ("IA", "IDM Ambient", ""), ("IB", "IDM Braindance", ""), ("TM", "Melodic Techno", "")])
    assert set(G.read(p)) == {"PC", "PT", "ED", "IA", "IB", "TM"}


def test_a_list_is_written_out_split_and_read_back_the_same(tmp_path):
    p = str(tmp_path / "genres.json")
    table = {"PC": ("Psy", "Chill"), "TM": ("Techno", "Melodic")}
    G.save(p, table, {"PC": "PSYCHILL", "TM": "TECMEL"})
    assert G.read(p) == table and G.read_shorts(p) == {"PC": "PSYCHILL", "TM": "TECMEL"}
    with open(p, encoding="utf-8") as fh:
        raw = json.load(fh)
    assert raw["version"] == 2
    assert {f["letter"]: f["name"] for f in raw["families"]} == {"P": "Psy", "T": "Techno"}
    assert raw["genres"][0]["name"] == "Psy Chill"       # the whole name is written out too, for a reader


# ---------------------------------------------------------------- what the split is checked against

def test_one_letter_cannot_be_two_genres():
    bad = G.check({"PC": ("Psy", "Chill"), "PD": ("Psi", "Dub")}, {}, {})
    assert any("one letter is one genre" in x for x in bad)


def test_two_sub_genres_of_one_genre_cannot_share_a_letter_or_a_name():
    assert G.check({"PC": ("Psy", "Chill"), "PD": ("Psy", "Chill")}, {}, {})
    assert not G.check({"PC": ("Psy", "Chill"), "TC": ("Techno", "Chill")}, {}, {})   # different genres: fine


def test_a_genre_an_id_uses_is_locked():
    old = {"PC": ("Psy", "Chill")}
    assert any("can't be removed" in x for x in G.check({}, {"PC": "2 songs"}, old))
    assert any("can't be renamed" in x for x in G.check({"PC": ("Psy", "Mellow")}, {"PC": "2 songs"}, old))


# ---------------------------------------------------------------- folders

def test_patterns_live_under_the_genre_then_the_sub_genre():
    assert m.genre_folder("psy chill") == os.path.join("Psy", "Chill")
    assert m.genre_folder("psychill") == os.path.join("Psy", "Chill")      # an older name finds the same place
    assert m.genre_folder("Something Of My Own") == "Something Of My Own"


def test_the_folders_are_moved_once(tmp_path):
    root = str(tmp_path)
    for g in ("Psychill", "Melodic Techno", "IDM Braindance", "My Own Thing"):
        os.makedirs(os.path.join(root, L.CLAUDE, g, "Drums"))
    os.makedirs(os.path.join(root, L.CLAUDE, "Archive", "Sets"))

    moved = L.split_genre_folders(root)

    assert len(moved) == 3
    for parts in (("Psy", "Chill"), ("Techno", "Melodic"), ("IDM", "Braindance")):
        assert os.path.isdir(os.path.join(root, L.CLAUDE, *parts, "Drums"))
    assert os.path.isdir(os.path.join(root, L.CLAUDE, "My Own Thing", "Drums"))   # not a genre: left alone
    assert os.path.isdir(os.path.join(root, L.CLAUDE, "Archive", "Sets"))
    assert L.split_genre_folders(root) == []                                       # again does nothing


def test_a_sub_genre_folder_already_there_is_folded_into(tmp_path):
    root = str(tmp_path)
    os.makedirs(os.path.join(root, L.CLAUDE, "Psychill", "Bass"))
    os.makedirs(os.path.join(root, L.CLAUDE, "Psy", "Trance", "Drums"))
    L.split_genre_folders(root)
    assert os.path.isdir(os.path.join(root, L.CLAUDE, "Psy", "Chill", "Bass"))
    assert os.path.isdir(os.path.join(root, L.CLAUDE, "Psy", "Trance", "Drums"))


# ---------------------------------------------------------------- every song has both

def test_a_new_song_card_keeps_the_genre_and_the_sub_genre():
    s = S.new("PC04", "Night Tide", "Psy Chill")
    assert s.d["genre"] == "Psy" and s.d["subgenre"] == "Chill"
    assert s.genre == "Psy Chill" and s.genre_family == "Psy" and s.subgenre == "Chill"
    assert s.d["syntakt"]["kit"] == "A03"


def test_a_card_written_before_the_split_still_says_both():
    s = S.Song({"format": S.FORMAT, "schema": 1, "id": "PC01", "name": "x", "genre": "psychill"})
    assert s.genre == "Psy Chill" and s.genre_family == "Psy" and s.subgenre == "Chill"


def test_the_id_is_what_a_song_s_genre_really_is():
    """PC04 is Psy › Chill whatever the card's own fields say: the ID is in the folder name and on the Deluge."""
    s = S.Song({"format": S.FORMAT, "schema": 1, "id": "PC04", "name": "x",
                "genre": "Techno", "subgenre": "Melodic"})
    assert s.genre_code == "PC" and s.genre == "Psy Chill"


def test_a_song_with_no_id_yet_falls_back_on_its_fields():
    s = S.Song({"format": S.FORMAT, "schema": 1, "id": "", "name": "x",
                "genre": "Techno", "subgenre": "Melodic"})
    assert s.genre_code == "TM" and s.genre == "Techno Melodic"


def test_set_genre_writes_both_fields():
    s = S.new("PC04", "Night Tide", "Psy Chill")
    s.set_genre("TM")
    assert (s.d["genre"], s.d["subgenre"]) == ("Techno", "Melodic")


def test_an_older_series_keeps_its_own_name():
    s = S.Song({"format": S.FORMAT, "schema": 1, "id": "PS01", "name": "Fractal Dawn", "genre": "psytrance"})
    assert s.genre == "Psy Trance"


# ---------------------------------------------------------------- the Syntakt kits (Nigel: "need both")

def test_a_kit_records_its_genre_and_its_sub_genre():
    from sm.patches.library import kits as K
    k = K.Kit("A03", "Psychill", "psy chill")
    assert (k.code, k.family, k.sub) == ("PC", "Psy", "Chill")
    d = k.to_dict()
    assert d["genre"] == "psy chill" and d["family"] == "Psy" and d["sub"] == "Chill" and d["code"] == "PC"


def test_a_kit_written_before_the_split_still_knows_both():
    from sm.patches.library import kits as K
    k = K.from_dict({"format": K.FORMAT, "schema": 1, "slot": "A03", "name": "Psychill",
                     "genre": "psychill", "tracks": []})
    assert k.genre == "psy chill" and k.family == "Psy" and k.sub == "Chill"


def test_a_kit_keeps_its_own_name():
    """The name is the folder on Drive and the guide PDF beside it, so the split must not rename it."""
    from sm.patches.library import kits as K
    names = {k.slot: k.name for k in K.builtin()}
    assert names["A02"] == "Psybient" and names["A03"] == "Psychill"
    assert {k.slot: k.genre for k in K.builtin()}["A02"] == "psy ambient"


def test_the_built_in_kits_all_know_their_genre():
    from sm.patches.library import kits as K
    for k in K.builtin():
        assert k.code and k.family and k.sub, k.slot
