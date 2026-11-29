"""Songs, IDs, slots and programs, run sheet, search (spec sections 3–6, 8, 9.3)."""
import json
import os

import pytest

from sm import search
from sm import song as S
from sm.studio import open_studio


def test_scan_finds_sketches_folders_and_indexes(studio):
    assert sorted(studio.sets) == ["PC01", "PG03", "PT01"]
    assert [p.sid for p in studio.sketches()] == ["PC01", "PG03", "PT01"]
    assert sorted(studio.folders) == ["PS01", "TR01"]               # song folders from before the app
    assert studio.patch("BS014")["name"] == "Rolling Sub" and studio.sample("HO0046")["label"] == "HO0046 Fun Hat"
    assert list(studio.genre_groups()) == ["Psychill", "Psygoa", "Psytrance"]


def test_make_song_takes_the_sets_id_key_tempo_and_kit(studio):
    s = studio.make_song("PT01")
    assert (s.sid, s.name, s.d["bpm"], s.key_text(), s.kit) == ("PT01", "Obsidian Current", 145, "F# minor", "A06")
    assert s.d["set"] == {"id": "PT01", "revision": 1}
    assert os.path.isfile(os.path.join(studio.songs_dir, "PT01 Obsidian Current", "PT01.song"))
    for sub in ("Deluge", "Sheets", "Recordings"):
        assert os.path.isdir(os.path.join(s.folder, sub))
    again = open_studio(studio.root)
    assert again.song("PT01").label == "PT01 Obsidian Current" and "PT01" not in [p.sid for p in again.sketches()]
    with pytest.raises(S.SongError):
        studio.make_song("PT01")


def test_ids_never_clash(studio):
    assert studio.next_id("PG") == "PG04"                            # PG03 is a set
    s = studio.new_song("PG", "Ember Gate")
    assert s.sid == "PG04" and s.kit == "A05" and s.genre == "Psygoa"
    assert studio.next_id("PG") == "PG05"
    assert studio.next_id("PS") == "PS02" and studio.next_id("TR") == "TR02"
    studio.deluge_names = {"PG07.XML"}
    assert studio.next_id("PG") == "PG08"                            # a Deluge song named by hand counts too
    reg = json.load(open(os.path.join(studio.own_dir, "ids.json")))
    assert reg["last"]["PG"] == 4


def test_existing_folder_gets_its_card_in_place(studio):
    s = studio.card_for_folder("PS01")
    assert s.folder.endswith("PS01 Fractal Dawn") and s.name == "Fractal Dawn" and s.genre == "Psytrance"
    assert "PS01" not in studio.folders


def _two_take5(studio):
    s = studio.make_song("PT01")
    s.sounds().extend([
        {"synth": "take5", "origin": "LD011", "role": "lead", "plays_in": ["drop"]},
        {"synth": "take5", "origin": "PD003", "role": "pad", "plays_in": ["intro", "grv", "outro"]},
        {"synth": "sub37", "origin": "BS014", "role": "bass", "plays_in": ["grv", "drop", "outro"]}])
    s.refresh_names()
    return s


def test_names_are_the_id_or_lettered(studio):
    s = _two_take5(studio)
    names = {(x["synth"], x["origin"]): x["name"] for x in s.sounds()}
    assert names == {("take5", "PD003"): "PT01A", ("take5", "LD011"): "PT01B", ("sub37", "BS014"): "PT01"}


def test_slots_from_the_top_skipping_init_and_your_sounds(studio):
    s = _two_take5(studio)
    assert studio.plan_slots(s) == 3
    slots = {x["name"]: (x["synth"], x["slot"]) for x in s.sounds()}
    # U16-16 is the init; U16-15 holds Glass Choir (Patch Manager's last read) → skipped
    assert slots["PT01A"] == ("take5", [16, 14]) and slots["PT01B"] == ("take5", [16, 13])
    assert slots["PT01"] == ("sub37", [16, 16])
    assert S.program_text("take5", [16, 14]) == "Bank NONE · Sub 15 · Pgm 13"
    # Sub 37, proven 28 Nov 2026: two halves of 128 (Sub 0 / 1), program within the half
    assert S.program_for("sub37", [16, 16]) == (None, 1, 127)
    assert S.program_for("sub37", [9, 4]) == (None, 1, 3)
    assert S.program_for("sub37", [8, 16]) == (None, 0, 127) and S.program_for("sub37", [10, 1]) == (None, 1, 16)
    assert S.program_text("sub37", [16, 16]) == "Bank NONE · Sub 1 · Pgm 127"
    s.save()
    other = studio.new_song("PG", "Ember Gate")
    other.sounds().append({"synth": "take5", "origin": "PD003", "plays_in": []})
    other.refresh_names()
    studio.plan_slots(other)
    assert other.sounds()[0]["slot"] == [16, 12]                     # the next one down: PT01 has 14 and 13
    other.sounds()[0]["slot"] = [16, 14]
    assert "PT01" in studio.slot_warning(other, other.sounds()[0])
    assert S.parse_slot("take5", "u9-1") == [9, 1] and S.parse_slot("sub37", "5-1") is None


def test_run_sheet_and_one_sound_at_a_time(studio):
    s = _two_take5(studio)
    studio.plan_slots(s)
    rows, warns = s.run_sheet()
    got = [(r["where"], r["synth"], r["name"]) for r in rows]
    assert got == [("Song opened", "sub37", "PT01"), ("Song opened", "take5", "PT01A"), ("Drop", "take5", "PT01B"),
                   ("Outro", "take5", "PT01A"), ("By hand", "syntakt", "pattern A06 Psytrance")]
    assert rows[2]["bar"] == 49 and warns == []
    s.sounds()[0]["plays_in"].append("outro")                        # lead and pad both in the outro
    assert "can play only one" in s.run_sheet()[1][0]
    assert s.setup_line() == "open Deluge song PT01 · Sub 37 PT01 · Take 5 PT01A · Syntakt pattern A06 Psytrance by hand"


def test_copy_as_new_song(studio):
    s = _two_take5(studio)
    studio.plan_slots(s)
    s.save()
    n = studio.copy_as_new(s)
    assert n.sid == "PT02" and n.d["from"] == "PT01" and n.d["set"] == {"id": "PT02", "revision": 1}
    assert {x["origin"] for x in n.sounds()} == {"LD011", "PD003", "BS014"}
    assert {x["name"] for x in n.sounds()} == {"PT02", "PT02A", "PT02B"}
    assert all(x["slot"] not in ([16, 14], [16, 13]) for x in n.sounds() if x["synth"] == "take5")
    p = os.path.join(studio.patterns_dir, "Claude", "Psytrance", "PT02 Obsidian Current", "PT02.pmset")
    d = json.load(open(p, encoding="utf-8"))
    assert d["id"] == "PT02" and d["from"] == "PT01" and d["patterns"][0]["id"] == "PT02 DR1 Intro"


def test_unknown_fields_survive(studio):
    s = studio.make_song("PG03")
    s.d["later_field"] = {"x": 1}
    s.save()
    assert S.load(s.path).d["later_field"] == {"x": 1}


def test_search(studio):
    s = _two_take5(studio)
    s.d["rating"] = 4
    s.save()
    assert search.matches(s, "uses:BS014") and not search.matches(s, "uses:HO0046")
    assert search.matches(s, "genre:psytrance bpm:140-148 key:F# rating:>=4 synth:take5")
    assert search.matches(s, "obsidian needsprepare") and not search.matches(s, "status:shelved")
    assert [x.sid for x in studio.songs_using("ld011")] == ["PT01"]
