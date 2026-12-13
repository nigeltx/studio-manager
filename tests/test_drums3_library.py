"""1.58: the pattern library moves from DRUMS-2 to DRUMS-3.

Nigel, 12 Dec 2026: *Review Studio Manager for all references to DRUMS-2 and make sure that they are now
DRUMS-3*, then the full switch - the library is WRITTEN in DRUMS-3, not only sent in it - with the Vocal notes
dropped.

The release changes the layout a pattern's rows are counted in, which is the thing CLAUDE.md warns hardest
about: a pattern's hash is over its row INDICES, so the snare moving from row 2 to row 1 moves every hash.
What these tests hold is that nothing the app has already written is orphaned by that:

* a card file sent untranslated before 1.58 (DRUMS-2 rows) reads as an OLDER copy of its pattern, not as a
  file of Nigel's own (`library.to_drums3`'s record, `library._remember_drums2`);
* a card file sent in DRUMS-3 since 1.57 is the pattern EXACTLY - its hash is the converted pattern's own;
* a MIDI import keeps its ID and genre (`DB.rekey`);
* a Deluge song saved before 1.57 still finds its patterns (tests/test_clip_matching.py).
"""
from __future__ import annotations

import json
import os

from sm import migrations
from sm.patterns import library as L
from sm.patterns import model as PM
from sm.patterns import standards as S
from sm.patterns.db import DB

# A drum pattern as 1.50-1.57 wrote one: DRUMS-2, notes by row NAME, a vocal hit, and a claim naming
# DRUMS-2's then-sibling MPC.
OLD = {"format": PM.PATTERN_FORMAT, "schema": 1, "id": "PCDR001", "name": "Velvet Groove", "revision": 1,
       "genre": "psychill", "part": "drums", "kind": "kit", "bars": 1, "layout": "DRUMS-2",
       "standards": ["MPC"], "style": ["rolling"], "mine": "a field this app has never heard of",
       "notes": [[0, 6, "kick", 120, 100, None, None], [96, 6, "snare", 100, 100, None, None],
                 [48, 6, "chat", 80, 100, None, None], [144, 6, "vocal", 90, 100, None, None],
                 [72, 6, "toml", 90, 100, None, None]]}


def _lib(tmp_path, *patterns, where=("Psy", "Chill", "Drums")) -> str:
    root = str(tmp_path / "Patterns")
    folder = os.path.join(root, L.CLAUDE, *where)
    os.makedirs(folder, exist_ok=True)
    for d in patterns:
        with open(os.path.join(folder, f"{d['id']} {d['name']}.pmpat"), "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
    return root


def _path(root, d, where=("Psy", "Chill", "Drums")):
    return os.path.join(root, L.CLAUDE, *where, f"{d['id']} {d['name']}.pmpat")


def _d2_tuples(d) -> list:
    return [PM.to_tuple(n, "kit", "DRUMS-3") for n in d["notes"]]


# ---------------------------------------------------------------- reading an old file
def test_a_drums2_file_is_read_as_drums3_and_loses_only_its_vocal():
    p = PM.pattern_from_dict(OLD)
    assert p.kit_layout == "DRUMS-3"
    assert sorted(PM.rows("DRUMS-3")[n[2]] for n in p.notes) == ["chat", "kick", "snare", "toml"]
    assert p.suits == ["MPC"]


def test_a_drum_file_with_no_layout_is_drums2_by_history():
    """Every kit .pmpat without a layout was written before 1.58, when the unsaid layout was DRUMS-2."""
    d = {k: v for k, v in OLD.items() if k != "layout"}
    p = PM.pattern_from_dict(d)
    assert p.kit_layout == "DRUMS-3" and len(p.notes) == 4, "brought across, vocal dropped"


def test_a_drums3_name_in_a_file_with_no_layout_is_kept():
    """A drum file a request asked for in DRUMS-3 that forgot its layout still keeps DRUMS-3's own rows -
    a name DRUMS-2 never had is left alone, and DRUMS-3 knows it."""
    d = {k: v for k, v in OLD.items() if k != "layout"}
    d["notes"] = [[0, 6, "kick", 100, 100, None, None], [0, 6, "perc4", 100, 100, None, None]]
    p = PM.pattern_from_dict(d)
    assert sorted(PM.rows("DRUMS-3")[n[2]] for n in p.notes) == ["kick", "perc4"]


def test_a_melodic_file_with_no_layout_is_not_touched():
    d = {"format": PM.PATTERN_FORMAT, "schema": 1, "id": "PCBS001", "name": "B", "part": "bass", "bars": 1,
         "notes": [[0, 6, 40, 100, 100, None, None]]}
    assert PM.bring_forward(d) is d


def test_the_checker_says_what_a_drums2_file_loses():
    errs, warns = PM.check_pattern(OLD)
    assert not errs, "an old file is read, never refused"
    assert any("DRUMS-2 is retired: read as DRUMS-3" in w for w in warns)
    assert any(w.startswith("1 Vocal note, dropped") for w in warns)


# ---------------------------------------------------------------- the migration
def test_the_migration_rewrites_the_file_and_keeps_every_other_field(tmp_path):
    root = _lib(tmp_path, OLD)
    said = L.to_drums3(root)
    assert len(said) == 1 and "DRUMS-2 -> DRUMS-3, 1 notes dropped" in said[0]
    d = json.load(open(_path(root, OLD), encoding="utf-8"))
    assert d["layout"] == "DRUMS-3"
    assert [n[2] for n in d["notes"]] == ["kick", "snare", "chat", "toml"], "the names stay; vocal goes"
    assert d["standards"] == ["MPC"] and d["style"] == ["rolling"]
    assert d["mine"] == OLD["mine"], "a field the app has never heard of survives"
    assert PM.load_pattern(_path(root, OLD)).kit_layout == "DRUMS-3"


def test_the_migration_is_idempotent(tmp_path):
    root = _lib(tmp_path, OLD)
    assert L.to_drums3(root)
    assert L.to_drums3(root) == [], "a second run opens nothing for writing"


def test_the_migration_reaches_song_patterns_and_leaves_archive_alone(tmp_path):
    root = _lib(tmp_path, OLD)
    song = dict(OLD, id="PT01 DR", name="Drums", song="PT01")
    sdir = os.path.join(root, "Songs", "PT01 Obsidian Current")
    os.makedirs(os.path.join(sdir, "Archive"))
    for f in (os.path.join(sdir, "PT01 DR.pmpat"), os.path.join(sdir, "Archive", "PT01 DR r1.pmpat")):
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(song, fh)
    L.to_drums3(root)
    assert json.load(open(os.path.join(sdir, "PT01 DR.pmpat"), encoding="utf-8"))["layout"] == "DRUMS-3"
    assert json.load(open(os.path.join(sdir, "Archive", "PT01 DR r1.pmpat"),
                          encoding="utf-8"))["layout"] == "DRUMS-2", "Archive revisions are left alone"


def test_the_old_hash_is_written_down_before_the_file_changes(tmp_path):
    """The DRUMS-2 hash - vocal included - is the identity of every card file the app sent untranslated
    before 1.58, and once the vocal is gone nothing can recompute it. So it is kept."""
    root = _lib(tmp_path, OLD)
    was = PM.content_hash("kit", PM.BAR, [(n[0], n[1], S.D2_ROWS.index(n[2]), n[3], n[4], 0, 0)
                                          for n in OLD["notes"]])
    L.to_drums3(root)
    rec = json.load(open(os.path.join(root, L.OWN, L.DRUMS2_RECORD), encoding="utf-8"))
    assert rec["hashes"] == {was: "PCDR001"}


def test_a_pre_1_58_card_file_reads_as_an_older_copy_of_its_pattern(tmp_path):
    """A card file the app wrote in DRUMS-2 is the app's own and needs sending again (the kits are DRUMS-3):
    'old' says both. Read as 'yours' it would block the send - the 1.33.4 trap."""
    from sm.patterns import deluge as dl
    root = _lib(tmp_path, OLD)
    was = PM.content_hash("kit", PM.BAR, [(n[0], n[1], S.D2_ROWS.index(n[2]), n[3], n[4], 0, 0)
                                          for n in OLD["notes"]])
    L.to_drums3(root)
    lib = L.scan(root, DB(str(tmp_path / "library.db")))
    p = lib.find("PCDR001")
    state, who = dl.match([{"path": "PATTERNS/x.XML", "hash": was}], lib)["PATTERNS/x.XML"]
    assert state == "old" and who is p
    # and a file sent in DRUMS-3 since 1.57 IS the pattern now - its own hash, untranslated
    state, who = dl.match([{"path": "PATTERNS/y.XML", "hash": p.hash}], lib)["PATTERNS/y.XML"]
    assert state == "current" and who is p
    assert PM.read_deluge(PM.deluge_xml(p, "DRUMS-3").encode(), p.pid, "kit").hash == p.hash


def test_a_pattern_without_a_vocal_needs_no_record_to_be_recognised(tmp_path):
    """Every pattern's DRUMS-2 hash is worked out from its notes at each scan - which covers a second PC and
    the patterns restored from a trash - so the record only matters for one that had a vocal."""
    d = dict(OLD, notes=[n for n in OLD["notes"] if n[2] != "vocal"])
    root = _lib(tmp_path, d)
    was = PM.content_hash("kit", PM.BAR, [(n[0], n[1], S.D2_ROWS.index(n[2]), n[3], n[4], 0, 0)
                                          for n in d["notes"]])
    lib = L.scan(root, DB(str(tmp_path / "library.db")))      # no migration run, so no record
    assert lib.old_hashes.get(was) == "PCDR001"


def test_the_migration_runs_from_the_studio(tmp_path):
    _lib(tmp_path, OLD)
    st: dict = {}
    said = migrations.run(st, str(tmp_path))
    assert any("into DRUMS-3" in line for line in said)
    assert st[migrations.KEY] == migrations.LEVEL


# ---------------------------------------------------------------- MIDI imports keep their ID
def test_a_midi_drum_import_keeps_its_id_and_genre(tmp_path):
    """A MIDI drum file is read into the library's rows, which moved, so the same file hashes differently;
    its ID and genre sit under the hash it had in DRUMS-2 and are moved across on the next scan."""
    import mido
    from sm.patterns.midifile import read_midi
    root = str(tmp_path / "Patterns")
    os.makedirs(os.path.join(root, "Imported"))
    mf = mido.MidiFile(ticks_per_beat=96)
    t = mido.MidiTrack()
    mf.tracks.append(t)
    for note in (36, 38, 42):
        t.append(mido.Message("note_on", channel=9, note=note, velocity=100, time=0))
        t.append(mido.Message("note_off", channel=9, note=note, velocity=0, time=24))
    path = os.path.join(root, "Imported", "beat.mid")
    mf.save(path)
    p = read_midi(path)
    old = PM.hash_in_old_rows(p, "DRUMS-2")
    assert old and old != p.hash, "the snare moved from row 2 to row 1"

    db = DB(str(tmp_path / "library.db"))
    db.ids_path = os.path.join(root, L.OWN, "ids.json")
    db.assign(old, "psy chill", "drums")
    pid = db.id_for(old, "PCDR", "imported")
    lib = L.scan(root, db)
    got = [q for q in lib.imports if q.path == path][0]
    assert got.pid == pid and (got.genre, got.part) == ("psy chill", "drums")
    assert db.assignment(p.hash) == ("psy chill", "drums") and db.assignment(old) is None


def test_rekey_never_overwrites(tmp_path):
    db = DB(str(tmp_path / "library.db"))
    db.assign("old", "psy chill", "drums")
    db.assign("new", "techno minimal", "drums")
    assert db.rekey("old", "new") is False
    assert db.assignment("new") == ("techno minimal", "drums")
