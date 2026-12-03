"""The pattern library of single patterns (Studio Manager 1.1, spec 11): scan, IDs, revisions, the Deluge matched,
Keep on PC with a genre and part, song copies, feedback, search, and retiring the sets."""
import json
import os
import shutil

from sm.patterns import deluge as dl
from sm.patterns import library as L
from sm.patterns import model as m
from sm.patterns import search
from tests.patterns.conftest import DATA
from sm import marker

PATTERNS = os.path.join(os.path.dirname(DATA), "..", "..", "sm", "data", "patterns")


def make_lib(tmp_path, with_set=False):
    root = tmp_path / "Patterns"
    L.make_folders(str(root))
    shutil.copytree(PATTERNS, root / "AI" / "Claude" / "Psy" / "Chill")
    if with_set:
        dest = root / "AI" / "Claude" / "Psy" / "Chill" / "PC01 Velvet Dusk"
        dest.mkdir(parents=True)
        shutil.copy(os.path.join(DATA, "PC01.pmset"), dest / "PC01.pmset")
    return str(root)


def test_scan_ids_and_problems(tmp_path, db):
    root = make_lib(tmp_path)
    bad = os.path.join(root, L.CLAUDE, "Psy", "Chill", "Bass", "PCBS009 Broken.pmpat")
    open(bad, "w").write("{not json")
    wrong = json.load(open(os.path.join(root, L.CLAUDE, "Psy", "Chill", "Lead", "PCLD001 Night Call.pmpat")))
    wrong["id"] = "Night"
    json.dump(wrong, open(os.path.join(root, L.CLAUDE, "Psy", "Chill", "Lead", "Night.pmpat"), "w"))
    lib = L.scan(root, db)
    assert [p.pid for p in lib.claude] == ["PCBS001", "PCCH001", "PCDR001", "PCDR002", "PCLD001"]
    assert {os.path.basename(pr.path) for pr in lib.problems} == {"PCBS009 Broken.pmpat", "Night.pmpat"}
    g = lib.genres()
    assert list(g) == ["Psy Chill"] and list(g["Psy Chill"]) == ["drums", "bass", "chords", "lead"]
    p = lib.find("PCBS001")
    assert (p.kind, p.bars, p.key_text, p.bpm_text, p.root) == ("melodic", 4, "D phrygian", "95–110", 38)
    assert db.next_ids("PCBS", 3) == ["PCBS002", "PCBS003", "PCBS004"]
    assert db.next_ids("PTDR") == ["PTDR001"]
    assert json.load(open(os.path.join(root, marker.NAME, "ids.json")))["last"]["PCDR"] == 2


def test_imported_patterns_get_an_id_from_their_genre_and_part(tmp_path, db):
    root = make_lib(tmp_path)
    for f in os.listdir(os.path.join(DATA, "bench")):
        shutil.copy(os.path.join(DATA, "bench", f), os.path.join(root, "Imported", f))
    lib = L.scan(root, db)
    assert len(lib.unassigned()) == 4 and all(not p.pid for p in lib.imports)
    synth = next(p for p in lib.imports if "Synth" in p.name)
    assert m.guess_part("Velvet Bass", "", "melodic") == "bass" and m.guess_part("Test Synth", "", "melodic") == "lead"
    assert m.guess_part("Thing", "Pads", "melodic") == "chords" and m.guess_part("Thing", "", "kit") == "drums"
    assert L.give_ids(lib, db, [(synth, "psy trance", "lead")]) == 1
    assert synth.pid == "PTLD001"
    again = L.scan(root, db)                                        # the ID is kept
    assert [p.pid for p in again.imports if p.pid] == ["PTLD001"] and len(again.unassigned()) == 3
    assert "PTLD" in {k for k in json.load(open(os.path.join(root, marker.NAME, "ids.json")))["last"]}


def test_revisions_and_the_deluge(tmp_path, db):
    root = make_lib(tmp_path)
    lib = L.scan(root, db)
    card = tmp_path / "card"
    for p in lib.claude:
        f = card / "PATTERNS" / ("RHYTHMIC/KIT" if p.kind == "kit" else "MELODIC") / "Psy" / "Chill" / (p.label + ".XML")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(m.deluge_xml(p))
    mine = card / "PATTERNS" / "RHYTHMIC" / "KIT" / "Tuesday.XML"
    shutil.copy(os.path.join(DATA, "bench", "Test Kit.XML"), mine)
    files = dl.read_card(str(card))
    by = dl.match(files, lib)
    assert sum(1 for v in by.values() if v[0] == "current") == 5
    assert by["PATTERNS/RHYTHMIC/KIT/Tuesday.XML"][0] == "yours"
    # revision 2 of PCDR001: the older one moves to Archive, its file on the Deluge is "old"
    folder = os.path.join(root, L.CLAUDE, "Psy", "Chill", "Drums")
    path = os.path.join(folder, "PCDR001 Velvet Groove.pmpat")
    d = json.load(open(path))
    os.makedirs(os.path.join(folder, "Archive"))
    shutil.move(path, os.path.join(folder, "Archive", "PCDR001 r1.pmpat"))
    d["revision"] = 2
    d["notes"] = [n for n in d["notes"] if n[2] != "shaker"]
    json.dump(d, open(path, "w"))
    lib = L.scan(root, db)
    st = dl.states_by_pattern(files, lib)
    assert st["PCDR001"] == "old" and st["PCBS001"] == "current"
    # Keep on PC asks for a genre and part
    f = next(x for x in files if x["path"].endswith("Tuesday.XML"))
    kept = L.keep_on_pc(root, db, f["data"], "Tuesday.XML", f["kind"], "psy goa", "drums")
    assert os.path.basename(kept) == "PGDR001 Tuesday.XML"
    lib = L.scan(root, db)
    assert dl.match(files, lib)["PATTERNS/RHYTHMIC/KIT/Tuesday.XML"][0] == "kept"
    assert lib.find("PGDR001").source == "user"


def test_song_copies(tmp_path, db):
    root = make_lib(tmp_path)
    lib = L.scan(root, db)
    p = lib.find("PCDR001")
    a = L.make_song_copy(root, p, "PG01", "PG01 Ember Gate")
    b = L.make_song_copy(root, p, "PG01", "PG01 Ember Gate")
    assert [os.path.basename(x) for x in (a, b)] == ["PG01 DR.pmpat", "PG01 DR2.pmpat"]
    lib = L.scan(root, db)
    c = lib.find("PG01 DR")
    assert (c.source, c.song, c.origin, c.name, c.label) == ("song", "PG01", "PCDR001", "Drums", "PG01 DR Drums")
    assert [x.pid for x in lib.copies_of("PG01")] == ["PG01 DR", "PG01 DR2"]
    assert lib.song_folders["PG01"].endswith("PG01 Ember Gate")
    from sm.patterns import send as sd
    assert sd.target_path(c, lib) == "PATTERNS/RHYTHMIC/KIT/PG01 Ember Gate/PG01 DR Drums.XML"
    assert sd.target_path(lib.find("PCBS001"), lib) == "PATTERNS/MELODIC/Psy/Chill/PCBS001 Velvet Roll.XML"
    # the copy stands alone: retiring it moves only the copy
    L.retire_copy(lib.find("PG01 DR2"))
    lib = L.scan(root, db)
    assert [x.pid for x in lib.copies_of("PG01")] == ["PG01 DR"] and lib.find("PCDR001")
    assert L.copy_id(os.path.dirname(a), "PG01", "DR") == "PG01 DR3"        # a retired name isn't used again
    # a song copy of the song copies them for the new song
    made = L.copy_song_copies(root, "PG01", "PG02", "PG02 Ember Gate II")
    assert made == [("PG02 DR", "PG01 DR")]
    assert L.scan(root, db).find("PG02 DR").origin == "PG01 DR"


def test_imported_pattern_song_copy(tmp_path, db):
    root = make_lib(tmp_path)
    shutil.copy(os.path.join(DATA, "bench", "Test Kit.XML"), os.path.join(root, "Imported", "Test Kit.XML"))
    lib = L.scan(root, db)
    kit = lib.imports[0]
    L.give_ids(lib, db, [(kit, "psy chill", "drums")])
    path = L.make_song_copy(root, kit, "PC05", "PC05 Test")
    c = m.load_pattern(path, "song")
    assert c.pid == "PC05 DR" and c.origin == kit.pid and c.hash == kit.hash


def test_retire_sets(tmp_path, db):
    root = make_lib(tmp_path, with_set=True)
    lib = L.scan(root, db)
    assert any("retired" in pr.reason for pr in lib.problems)
    assert L.retire_sets(root) == [os.path.join(L.CLAUDE, "Psy", "Chill", "PC01 Velvet Dusk")]
    assert os.path.isfile(os.path.join(root, L.CLAUDE, "Archive", "Sets", "PC01 Velvet Dusk", "PC01.pmset"))
    assert L.retire_sets(root) == []
    lib = L.scan(root, db)
    assert not lib.problems and len(lib.retired) == 22     # 23 patterns, two with the same notes
    pc01 = m.load_set(os.path.join(DATA, "PC01.pmset"))
    p = pc01.patterns[0]
    files = [{"path": "PATTERNS/RHYTHMIC/KIT/PC01 Velvet Dusk/x.XML", "hash": p.hash}]
    assert dl.match(files, lib)[files[0]["path"]][0] == "retired"


def test_feedback_file(tmp_path, db):
    root = make_lib(tmp_path)
    lib = L.scan(root, db)
    db.set_meta("PCBS001", rating=3, tags=["Busy", " rolling "], notes="a touch busy")
    out = json.load(open(L.write_feedback(lib, db, "psy chill", "bass")))
    assert out["patterns"]["PCBS001 Velvet Roll"] == {"rating": 3, "tags": ["busy", "rolling"], "notes": "a touch busy"}
    assert os.path.isfile(os.path.join(root, L.CLAUDE, "Psy", "Chill", "Bass", "feedback.json"))


def test_search(tmp_path, db):
    root = make_lib(tmp_path)
    lib = L.scan(root, db)
    L.make_song_copy(root, lib.find("PCDR001"), "PG01", "PG01 X")
    lib = L.scan(root, db)
    ids = lambda q, **k: [p.pid for p in search.run(lib, db, k.get("st", {}), q, songs_of=k.get("songs"))]
    assert ids("part:bass") == ["PCBS001"]
    assert ids("genre:psy part:drums source:claude") == ["PCDR001", "PCDR002"]
    assert ids("key:D bpm:100") == ["PCBS001", "PCCH001", "PCLD001"]
    assert ids("bpm:120-130") == []
    assert set(ids("style:rolling source:claude")) == {"PCDR001", "PCBS001"}
    assert ids("bars:4 part:lead") == ["PCLD001"]
    assert ids("songcopy") == ["PG01 DR"]
    assert set(ids("insong", songs={"PCBS001": {"PC02"}}.get)) == {"PCBS001"}
    assert "PCBS001" not in ids("innosong", songs={"PCBS001": {"PC02"}}.get) and "PG01 DR" not in ids("innosong")
    assert ids("song:PC02", songs={"PCBS001": {"PC02"}}.get) == ["PCBS001"] and ids("song:PG01") == ["PG01 DR"]
    db.set_meta("PCBS001", rating=5, tags=["rolling"])
    assert ids("rating:>=4") == ["PCBS001"] and ids("tag:rolling") == ["PCBS001"]
    assert len(ids("ondeluge", st={"PCBS001": "current"})) == 1
    assert ids("night call") == ["PCLD001"]


def test_signature_notices_a_new_pattern(tmp_path):
    root = make_lib(tmp_path)
    a = L.signature(root)
    os.makedirs(os.path.join(root, L.CLAUDE, "Techno Acid", "Drums"))
    shutil.copy(os.path.join(PATTERNS, "Drums", "PCDR001 Velvet Groove.pmpat"),
                os.path.join(root, L.CLAUDE, "Techno Acid", "Drums", "TCDR001 X.pmpat"))
    assert L.signature(root) != a
