"""Songs, IDs, slots and programs, run sheet, search (spec sections 3–6, 8, 9.3)."""
import json
import os

import pytest

from sm import search
from sm import song as S
from sm.studio import open_studio
from tests.conftest import make_song


def test_scan_finds_patterns_folders_and_libraries(studio):
    assert sorted(studio.patterns) == ["PCBS001", "PCCH001", "PCDR001", "PCDR002", "PCLD001"]
    assert studio.pattern("PCBS001").label == "PCBS001 Velvet Roll" and studio.pattern("PCBS001").part == "bass"
    assert sorted(studio.folders) == ["PS01", "TR01"]               # song folders from before the app
    assert studio.patch("BS014")["name"] == "Rolling Sub" and studio.sample("HO0046")["label"] == "HO0046 Fun Hat"
    assert studio.genre_groups() == {}                               # 1.1: no sketches; songs only
    assert studio.label_for("PCLD001") == "PCLD001 Night Call"


def test_a_card_lists_patterns_and_marks_misfits(studio):
    """1.1 (spec 4.3): a card lists its patterns, song copies first; a pattern whose key or tempo isn't the song's is
    marked."""
    s = make_song(studio, "PT01")
    assert os.path.isfile(os.path.join(studio.songs_dir, "PT01 Obsidian Current", "PT01.song"))
    for sub in ("Deluge", "Sheets", "Recordings"):
        assert os.path.isdir(os.path.join(s.folder, sub))
    assert s.add_pattern("PCBS001") and not s.add_pattern("PCBS001")
    assert s.add_pattern("PT01 DR", "PCDR001")
    assert [x["id"] for x in s.patterns()] == ["PT01 DR", "PCBS001"]
    assert studio.misfits(s, "PCBS001") == ["key", "tempo"]          # D phrygian 95–110 against F# minor 145
    s.save()
    again = open_studio(studio.root, studio.patch_db, studio.sample_db)
    assert again.song("PT01").patterns()[0] == {"id": "PT01 DR", "from": "PCDR001"}
    assert [x.sid for x in again.songs_using("PCDR001")] == ["PT01"]      # a song copy's origin counts as used
    with pytest.raises(S.SongError):
        make_song(studio, "PT01")


def test_ids_never_clash(studio):
    make_song(studio, "PG03")
    assert studio.next_id("PG") == "PG04"
    s = studio.new_song("PG", "Ember Gate")
    # 1.26: a new card has no kit until a Deluge kit has been read for the song.
    assert s.sid == "PG04" and s.kit == "" and s.genre == "Psy Goa"
    assert studio.next_id("PG") == "PG05"
    assert studio.next_id("PC") == "PC01"                            # 1.1: pattern IDs are a separate series
    assert studio.next_id("PS") == "PS02" and studio.next_id("TR") == "TR02"
    studio.deluge_names = {"PG07.XML"}
    assert studio.next_id("PG") == "PG08"                            # a Deluge song named by hand counts too
    reg = json.load(open(os.path.join(studio.own_dir, "ids.json")))
    assert reg["last"]["PG"] == 4


def test_existing_folder_gets_its_card_in_place(studio):
    s = studio.card_for_folder("PS01")
    assert s.folder.endswith("PS01 Fractal Dawn") and s.name == "Fractal Dawn" and s.genre == "Psy Trance"
    assert "PS01" not in studio.folders


def _two_take5(studio):
    s = make_song(studio, "PT01")
    s.sounds().extend([
        {"synth": "take5", "origin": "LD011", "role": "lead", "plays_in": ["drop"]},
        {"synth": "take5", "origin": "BL024", "role": "pad", "plays_in": ["intro", "grv", "outro"]},
        {"synth": "sub37", "origin": "PD050", "role": "bass", "plays_in": ["grv", "drop", "outro"]}])
    return s


def test_names_and_slots_come_from_the_patch_manager(studio):
    """0.3: you save the song's sounds on the synths yourself; the card shows where the Patch Manager last saw them."""
    s = _two_take5(studio)
    lead, pad, bass = s.sounds()
    assert [studio.name_of(x) for x in s.sounds()] == ["Acid Gate", "PT01A", "PT01"]
    assert studio.slot_of(pad) == [16, 14] and studio.slot_of(bass) == [16, 16]
    assert studio.slot_of(lead) is None                                # not in a user slot at the last read
    assert S.program_text("take5", [16, 14]) == "Bank NONE · Sub 15 · Pgm 13"
    # Sub 37, proven 28 Nov 2026: two halves of 128 (Sub 0 / 1), program within the half
    assert S.program_for("sub37", [16, 16]) == (None, 1, 127)
    assert S.program_for("sub37", [9, 4]) == (None, 1, 3)
    assert S.program_for("sub37", [8, 16]) == (None, 0, 127) and S.program_for("sub37", [10, 1]) == (None, 1, 16)
    assert S.parse_slot("take5", "u9-1") == [9, 1] and S.parse_slot("sub37", "5-1") == [5, 1]
    assert s.setup_line() == "open Deluge song PT01"
    s.set_kit("PTDL001")
    # 1.48: "MPC kit", which the 1.47 relabel missed here. The bare ID is the fallback; once the MPC project
    # has been read the line carries the kit's name instead, which is what can be found on the instrument.
    assert s.setup_line() == "open Deluge song PT01 · MPC kit PTDL001"
    s.d["mpc"] = {"kit": {"id": "PTMP019", "name": "PTMP019 Glory D#m 126"}}
    assert s.setup_line() == "open Deluge song PT01 · MPC kit PTMP019 Glory D#m 126"


def test_song_copy_of_a_song(studio):
    """1.1 (spec 15.2): a song copy of a song — its card, and its own pattern copies copied as the new song's."""
    from sm.patterns import library as PL
    from sm.patterns import model as pm
    s = _two_take5(studio)
    drums = pm.load_pattern(studio.patterns["PCDR001"].path)
    path = PL.make_song_copy(studio.patterns_dir, drums, "PT01", s.label)
    assert os.path.basename(path) == "PT01 DR.pmpat" and os.path.basename(os.path.dirname(path)) == s.label
    s.add_pattern("PT01 DR", "PCDR001")
    s.add_pattern("PCBS001")
    s.save()
    n = studio.make_song_copy(s)
    assert n.sid == "PT02" and n.d["from"] == "PT01" and "set" not in n.d
    assert {x["origin"] for x in n.sounds()} == {"LD011", "BL024", "PD050"}
    assert n.patterns() == [{"id": "PT02 DR", "from": "PT01 DR"}, {"id": "PCBS001"}]
    d = json.load(open(os.path.join(studio.patterns_dir, "Songs", "PT02 Obsidian Current", "PT02 DR.pmpat")))
    assert d["id"] == "PT02 DR" and d["from"] == "PT01 DR" and d["song"] == "PT02" and d["name"] == "Drums"
    assert studio.pattern("PT02 DR").origin == "PT01 DR"


def test_unknown_fields_survive(studio):
    s = make_song(studio, "PG03")
    s.d["later_field"] = {"x": 1}
    s.save()
    assert S.load(s.path).d["later_field"] == {"x": 1}


def test_search(studio):
    s = _two_take5(studio)
    s.d["rating"] = 4
    s.save()
    assert search.matches(s, "uses:PD050") and not search.matches(s, "uses:HO0046")
    assert search.matches(s, "genre:psy bpm:140-148 key:F# rating:>=4 synth:take5")
    assert search.matches(s, "obsidian notonsynth", studio) and not search.matches(s, "status:shelved")
    s.sounds().pop(0)                                                  # the lead, in no user slot
    assert not search.matches(s, "notonsynth", studio)
    assert [x.sid for x in studio.songs_using("ld011")] == []


def test_techno_genres(studio):
    """1.1.1.3 (Nigel, 29 Nov 2026): eight techno genres; plain Techno dropped, TC is Acid Techno."""
    from sm import genres
    from sm.patterns import model as pm
    want = {"TD": "Techno Detroit", "TN": "Techno Minimal", "TB": "Techno Dub", "TC": "Techno Acid",
            "TR": "Techno Hard", "TM": "Techno Melodic", "TH": "Techno Hypnotic", "TA": "Techno Ambient"}
    assert all(genres.GENRES[c] == g for c, g in want.items()) and "Techno" not in genres.GENRES.values()
    assert len(set(genres.GENRES)) == len(genres.GENRES.values()) == len(set(genres.GENRES.values()))
    s = studio.new_song("TH", "Spiral")
    assert s.sid == "TH01" and s.genre == "Techno Hypnotic" and s.kit == ""
    assert pm.pattern_code("Techno Dub", "chords") == "TBCH"
    assert pm.split_pattern_id("TCBS003") == ("techno acid", "bass", 3)


def test_genres_edited_and_kept(studio):
    """1.1.3 (Nigel, 29 Nov 2026): Settings › Genres — the list is kept in genres.json; a genre IDs use is locked."""
    import os
    from sm import genres
    from sm.patterns import model as pm, request
    try:
        studio.new_song("TM", "Pulse")
        used = studio.genres_in_use()
        assert "TM" in used and "song" in used["TM"]
        t = dict(genres.GENRES)
        t["TX"] = "Industrial Techno"
        del t["TA"]                                   # unused: may go
        assert studio.save_genres(t) == []
        assert os.path.isfile(studio.genres_path)
        assert pm.split_pattern_id("TXDR001") == ("techno industrial", "drums", 1)
        assert "Techno Industrial" in request.genre_names() and "TA" not in genres.GENRES
        studio.scan()                                 # read back from the file
        assert genres.GENRES["TX"] == "Techno Industrial" and "TA" not in genres.GENRES
        bad = dict(genres.GENRES); del bad["TM"]
        assert any("can't be removed" in x for x in studio.save_genres(bad))
        bad = dict(genres.GENRES); bad["TM"] = "Melodic"
        assert any("can't be renamed" in x for x in studio.save_genres(bad))
        assert genres.check({"tm": "x", "PS": "y", "TQ": ""}, {}, {})
        assert genres.check({"TQ": "Dub", "TR": "dub"}, {}, {})
        assert genres.GENRES["TM"] == "Techno Melodic"      # nothing written after a refusal
    finally:
        genres.apply(genres.DEFAULT_GENRES)


def test_genres_dialog(studio):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm import genres
    from sm.ui.dialogs import GenresDialog
    try:
        studio.new_song("PG", "Ember")
        d = GenresDialog(None, studio)
        rows = {d.table.item(r, 0).text(): r for r in range(d.table.rowCount())}
        assert d._row_locked(rows["PG"]) and not d._row_locked(rows["TA"])
        d._add()
        r = d.table.rowCount() - 1
        d.table.item(r, 0).setText("TX")
        d.table.item(r, 1).setText("Techno"); d.table.item(r, 2).setText("Industrial")
        d.table.setCurrentCell(rows["TA"], 1); d._remove()
        assert d._ok() is not False
        assert not d.isVisible()                 # it closed, so save_genres found nothing wrong
        assert genres.GENRES.get("TX") == "Techno Industrial" and "TA" not in genres.GENRES
    finally:
        genres.apply(genres.DEFAULT_GENRES)


def test_a_cards_kit_is_a_deluge_kit_id(tmp_path):
    """1.26 (Nigel: *the kit will now reference a Deluge kit*). The old Syntakt block stays in the file,
    untouched and unread — a card never silently loses a field it no longer understands."""
    import sm.song as S
    s = S.new("PG04", "Ember Gate", "Psy Goa")
    assert s.kit == "", "nothing until a kit has been read for the song"
    s.set_kit("pgdl001")
    assert s.kit == "PGDL001" and s.d["kit"] == {"id": "PGDL001"}
    s.set_kit("")
    assert s.kit == "" and s.d["kit"] == {}

    old = S.Song({"format": S.FORMAT, "id": "PT01", "name": "Obsidian",
                  "syntakt": {"kit": "A06", "played_by": "SYNTAKT"}})
    assert old.kit == "", "a Syntakt slot is not a Deluge kit ID"
    assert old.d["syntakt"] == {"kit": "A06", "played_by": "SYNTAKT"}, "and it is still in the file"
