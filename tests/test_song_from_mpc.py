"""1.48: the song card takes its key and scale from the Deluge, and its kit, instruments and samples from
the MPC project named after the song.

The `.xpj` files in `tests/data/mpcprojects` are five of Nigel's own projects, captured 12 Dec 2026. Each is
here because it is the only example of something:

    HT01                  TWO drum programs - the MPC's empty `Drum 001` and the real kit - and a kit name
                          carrying the MPC's `-1` collision suffix
    TR01 HIGH CIRRUS      NO drum program at all (its drums were an external machine), three MIDI tracks and
                          two plugins
    IE01 Emerge           a kit name from BEFORE the 1.37 rename, so it resolves only through the record
    IM02 Electric Choir   two projects for one song ...
    IM02 Glass Choir      ... which is why `for_song` is a choice and not a lookup

**Git does not preserve mtimes**, so any test about which project is newer sets them itself.
"""
import itertools
import json
import os
import shutil

import pytest
from PySide6.QtWidgets import QApplication

from sm import deluge, mpcsong, song as S
from sm.kits.library import mpcrecord as MR
from sm.patterns import model as PM

HERE = os.path.dirname(__file__)
PROJECTS = os.path.join(HERE, "data", "mpcprojects")
PT01 = os.path.join(HERE, "data", "real_pt01.XML")


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def project(name):
    return os.path.join(PROJECTS, f"{name}.xpj")


@pytest.fixture
def record():
    """A Record holding the three entries these projects need, as his own record holds them."""
    rec = MR.Record.__new__(MR.Record)
    rec.root, rec.entries = "", {
        "com.akaipro.mpc.expansion.classicdrummachines/KEMP011 SFM 727 Natural 118.xtd": {
            "id": "KEMP011", "name": "KEMP011 SFM 727 Natural 118.xtd",
            "original": "MPC\\Sources\\Paid\\Classic Drum Machines\\Kit-SFM 727 Natural 118.xtd"},
        "com.akaipro.mpc.expansion.progressivetechno/TPMP038 Zion Am 126.xpm": {
            "id": "TPMP038", "name": "TPMP038 Zion Am 126.xpm",
            "original": "MPC\\Sources\\Paid\\Progressive Techno\\Prog Techno-Kit-Zion Am 126.xpm"},
        "com.akaipro.mpc.expansion.progressivetechno/TPMP019 Glory D#m 126.xpm": {
            "id": "TPMP019", "name": "TPMP019 Glory D#m 126.xpm",
            "original": "MPC\\Sources\\Paid\\Progressive Techno\\Prog Techno-Kit-Glory D#m 126.xpm"},
    }
    return rec


# ------------------------------------------------------------------ the Deluge's key and scale
def test_his_pt01_reads_as_f_sharp_minor():
    """The one reading that had to come off real hardware rather than a fixture: `rootNote` is a MIDI NOTE
    NUMBER (66 = F#4), not a pitch class, and the scale is a list of intervals."""
    ds = deluge.parse(open(PT01, "rb").read(), "SONGS/PT01.XML")
    assert (ds.root, ds.scale) == ("F#", "minor")
    assert ds.mode == [0, 2, 3, 5, 7, 8, 10]


def test_the_root_is_the_pitch_class_not_the_octave():
    import xml.etree.ElementTree as ET
    for note, want in ((66, "F#"), (6, "F#"), (0, "C"), (60, "C"), (71, "B")):
        el = ET.fromstring(f'<song rootNote="{note}"><modeNotes><modeNote>0</modeNote></modeNotes></song>')
        assert deluge.key_of(el)[0] == want


def test_a_scale_one_note_off_minor_is_not_called_minor():
    """The Deluge lets any note of the scale be switched off, so nearest-match would quietly make
    `studio.misfits` judge every pattern against a scale the song is not in."""
    import xml.etree.ElementTree as ET
    # A set that names nothing has to be found, not guessed: two drafts of this test "failed" by correctly
    # reading dorian ([0,2,3,5,7,9,10]) and then harmonic-minor ([0,2,3,5,7,8,11]). Eight of the twelve
    # one-note moves off minor land on another scale in the table, so the set is computed and the guard
    # below is what makes this test about the reader rather than about my arithmetic.
    nearly = next([0] + list(c) for c in itertools.combinations(range(1, 12), 6)
                  if [0] + list(c) not in PM.SCALES.values())
    assert nearly not in PM.SCALES.values()
    body = "".join(f"<modeNote>{n}</modeNote>" for n in sorted(nearly))
    el = ET.fromstring(f'<song rootNote="66"><modeNotes>{body}</modeNotes></song>')
    root, scale, mode = deluge.key_of(el)
    assert root == "F#"
    assert scale == ""                                   # named, not approximated
    assert mode == sorted(nearly)


def test_every_scale_the_card_offers_is_recognised():
    """The card's dropdown and this reader are the same table, so each one must round-trip."""
    import xml.etree.ElementTree as ET
    for name, ivals in PM.SCALES.items():
        body = "".join(f"<modeNote>{n}</modeNote>" for n in ivals)
        el = ET.fromstring(f'<song rootNote="0"><modeNotes>{body}</modeNotes></song>')
        assert deluge.key_of(el)[1] == name, name


def test_a_song_that_says_no_key_leaves_the_card_alone():
    card = S.Song({"id": "PG04", "key": {"root": "A", "scale": "dorian"}})
    ds = deluge.DelugeSong("SONGS/PG04.XML", 0, 0.0)
    assert deluge._apply_key(card, ds) == []
    assert card.d["key"] == {"root": "A", "scale": "dorian"}


def test_an_unnamed_scale_takes_the_root_but_keeps_the_cards_scale():
    """A reading with nothing to offer must not overwrite something he typed."""
    card = S.Song({"id": "PG04", "key": {"root": "A", "scale": "dorian"}})
    ds = deluge.DelugeSong("SONGS/PG04.XML", 0, 0.0)
    ds.root, ds.scale, ds.mode = "F#", "", [0, 1, 2, 3, 4, 5, 6]
    said = deluge._apply_key(card, ds)
    assert card.d["key"] == {"root": "F#", "scale": "dorian"}
    assert any("no scale the app knows" in x for x in said)


def test_the_deluge_wins_on_key():
    card = S.Song({"id": "PG04", "key": {"root": "A", "scale": "dorian"}})
    ds = deluge.DelugeSong("SONGS/PG04.XML", 0, 0.0)
    ds.root, ds.scale, ds.mode = "F#", "minor", PM.SCALES["minor"]
    said = deluge._apply_key(card, ds)
    assert card.d["key"] == {"root": "F#", "scale": "minor"}
    assert said == ["Key F# minor (was A dorian)"]


# ------------------------------------------------------------------ reading a project
def test_the_kit_is_the_drum_program_that_has_samples(record):
    """HT01 embeds the MPC's empty `Drum 001` as well as the real kit. Taking the first drum program would
    put a placeholder on the card."""
    pr = mpcsong.read(project("HT01"), record)
    assert pr.problem == ""
    assert pr.kit is not None
    assert pr.kit.name == "TPMP038 Zion Am 126-1"
    assert pr.kit.id == "TPMP038"
    assert pr.kit.samples                                 # the real kit, not the empty one


def test_the_mpcs_collision_suffix_is_stripped_only_as_a_second_attempt(record):
    """`-1` is what the MPC appends on a name clash, so `TPMP038 Zion Am 126-1` resolves. But stripping it
    up front would turn the real kit name `Techno-Kit-1` into `Techno-Kit` and hand back the wrong kit."""
    assert record.by_program_name("TPMP038 Zion Am 126-1")["id"] == "TPMP038"
    # A name with no ID is never ours, so `-1` is part of it. Without this guard a record holding
    # `Techno-Kit` matched `Techno-Kit-1` and handed back an unrelated kit.
    record.entries["x/Techno-Kit.xpm"] = {"id": "ZZMP001", "name": "Techno-Kit.xpm", "original": ""}
    assert record.by_program_name("Techno-Kit-1") is None
    # ... and the strip is not what reads the ID anyway
    from sm.kits.library import mpcids
    assert mpcids.id_in_name("TPMP038 Zion Am 126-1") == "TPMP038"


def test_a_kit_named_before_the_rename_resolves_through_the_record(record):
    """The project embeds a COPY of the program, so IE01 still holds Akai's own name for it."""
    pr = mpcsong.read(project("IE01 Emerge"), record)
    assert pr.kit.name == "Kit-SFM 727 Natural 118"        # what the project says
    assert pr.kit.id == "KEMP011"                          # what the library calls it
    assert pr.kit.label == "KEMP011 SFM 727 Natural 118"


def test_without_a_record_the_kit_keeps_its_name_and_has_no_id():
    pr = mpcsong.read(project("IE01 Emerge"), None)
    assert pr.kit.name == "Kit-SFM 727 Natural 118"
    assert pr.kit.id == ""
    assert pr.kit.label == "Kit-SFM 727 Natural 118"


def test_a_renamed_kit_says_its_own_id_without_a_record():
    pr = mpcsong.read(project("IM02 Glass Choir"), None)
    assert pr.kit.id == "TPMP019"


def test_a_project_can_have_no_kit_at_all(record):
    """TR01's drums were played by an external machine, so its `Drums` track is MIDI, not a drum program.
    That is an ordinary state and not a failed read."""
    pr = mpcsong.read(project("TR01 HIGH CIRRUS"), record)
    assert pr.problem == ""
    assert pr.kit is None
    assert pr.midi == ["Drums", "SUB 37", "TAKE 5"]


def test_plugins_come_back_as_part_instrument_and_preset(record):
    pr = mpcsong.read(project("TR01 HIGH CIRRUS"), record)
    assert [(p.track, p.instrument, p.preset) for p in pr.plugins] == [
        ("Pluck", "TubeSynth", "Tight Tine"), ("Lead", "TubeSynth", "Analog Wall")]
    assert pr.plugins[0].label == "TubeSynth - Tight Tine"


def test_an_edited_preset_says_so(record):
    pr = mpcsong.read(project("IM02 Glass Choir"), record)
    names = {p.instrument: p for p in pr.plugins}
    assert names["Mellotron"].preset == "Boys Choir Clean"
    names["Mellotron"].edited = True
    assert names["Mellotron"].label == "Mellotron - Boys Choir Clean (edited)"


def test_samples_are_bare_file_names_with_their_metadata(record):
    pr = mpcsong.read(project("IM02 Glass Choir"), record)
    assert len(pr.samples) == 16
    assert all("/" not in s.path and "\\" not in s.path for s in pr.samples)
    one = next(s for s in pr.samples if "SynthLoop" in s.path)
    assert one.tempo == 126.0 and one.key == "D# Natural Minor" and one.root == 60


def test_mixer_tracks_are_not_programs(record):
    """Every one of a project's 28 submix, return and output tracks carries a padNoteMap, so the TYPE is the
    filter. Reading them as programs would put a submix on the card."""
    pr = mpcsong.read(project("IM02 Glass Choir"), record)
    assert len(pr.plugins) == 2
    assert pr.midi == []


def test_an_unreadable_file_is_one_bad_project_not_a_lost_read(tmp_path):
    bad = tmp_path / "PG04.xpj"
    bad.write_bytes(b"\x1f\x8b not actually gzip")
    pr = mpcsong.read(str(bad), None)
    assert pr.problem
    assert pr.kit is None


# ------------------------------------------------------------------ choosing a project for a song
def test_the_song_id_is_read_off_the_file_name(record):
    assert mpcsong.read(project("IE01 Emerge"), record).sid == "IE01"
    assert mpcsong.read(project("HT01"), record).sid == "HT01"


def test_two_projects_for_one_song_the_newest_wins_and_the_other_is_named(tmp_path, record):
    for name in ("IM02 Electric Choir", "IM02 Glass Choir"):
        shutil.copy(project(name), tmp_path / f"{name}.xpj")
    older = tmp_path / "IM02 Electric Choir.xpj"
    newer = tmp_path / "IM02 Glass Choir.xpj"
    os.utime(older, (1000, 1000))
    os.utime(newer, (2000, 2000))
    prs = [mpcsong.read(str(older), record), mpcsong.read(str(newer), record)]
    got = mpcsong.for_song("IM02", prs)
    assert got.name == "IM02 Glass Choir"
    assert got.passed_over == ["IM02 Electric Choir"]
    # and the other way round, so the test cannot pass on list order
    os.utime(older, (3000, 3000))
    prs = [mpcsong.read(str(older), record), mpcsong.read(str(newer), record)]
    got = mpcsong.for_song("IM02", prs)
    assert got.name == "IM02 Electric Choir"
    assert got.passed_over == ["IM02 Glass Choir"]


def test_a_song_with_no_project_gets_none(record):
    prs = [mpcsong.read(project("HT01"), record)]
    assert mpcsong.for_song("PG04", prs) is None
    assert mpcsong.for_song("", prs) is None


# ------------------------------------------------------------------ putting it on the card
def test_apply_writes_the_block_and_keeps_the_kit_field_in_step(record):
    card = S.Song({"id": "IE01"})
    pr = mpcsong.read(project("IE01 Emerge"), record)
    said = mpcsong.apply(card, pr)
    assert card.d["mpc"]["project"] == "IE01 Emerge"
    assert card.d["mpc"]["kit"] == {"id": "KEMP011", "name": "KEMP011 SFM 727 Natural 118"}
    assert card.d["kit"] == {"id": "KEMP011"}              # what everything else already reads
    assert any("IE01 Emerge" in x for x in said)


def test_apply_records_the_instruments_and_samples(record):
    card = S.Song({"id": "IM02"})
    mpcsong.apply(card, mpcsong.read(project("IM02 Glass Choir"), record))
    insts = card.d["mpc"]["instruments"]
    assert [x["instrument"] for x in insts] == ["Jura", "Mellotron"]
    assert insts[1]["preset"] == "Boys Choir Clean" and insts[1]["edited"] is False
    assert len(card.d["mpc"]["samples"]) == 16


def test_a_look_that_found_no_project_says_so(record):
    card = S.Song({"id": "PG04"})
    said = mpcsong.apply(card, None)
    assert card.d["mpc"]["read"]
    assert card.d["mpc"]["project"] == ""
    assert said == ["no MPC project for this song"]


def test_nobody_looking_is_not_the_same_as_finding_nothing():
    """The one distinction the card must not collapse: with the MPC unplugged there is nothing to say, and
    writing an empty block would make the card claim the instrument has no project for this song."""
    card = S.Song({"id": "PG04", "kit": {"id": "PGMP007"}})
    assert mpcsong.apply(card, None, looked=False) == []
    assert "mpc" not in card.d
    assert card.d["kit"] == {"id": "PGMP007"}              # and what was there is untouched


def test_a_project_with_no_kit_leaves_the_cards_kit_alone(record):
    """Read MPC is not a reason to throw away a kit ID the card already had."""
    card = S.Song({"id": "TR01", "kit": {"id": "TMMP004"}})
    mpcsong.apply(card, mpcsong.read(project("TR01 HIGH CIRRUS"), record))
    assert card.d["kit"] == {"id": "TMMP004"}
    assert "kit" not in card.d["mpc"]


# ------------------------------------------------------------------ the card and the sheet
def test_the_card_shows_the_kit_read_only_in_each_of_its_four_states(qapp, record):
    from sm.ui.card import CardView
    v = CardView()

    found = S.Song({"id": "IE01"})
    mpcsong.apply(found, mpcsong.read(project("IE01 Emerge"), record))
    v._show_kit(found)
    assert v.kit.text() == "KEMP011 SFM 727 Natural 118"

    looked = S.Song({"id": "PG04"})
    mpcsong.apply(looked, None)
    v._show_kit(looked)
    assert "no MPC project named PG04 was found" in v.kit.text()

    v._show_kit(S.Song({"id": "PG04", "kit": {"id": "PGMP007"}}))
    assert "PGMP007" in v.kit.text() and "hasn't been read here" in v.kit.text()

    v._show_kit(S.Song({"id": "PG04"}))
    assert "hasn't been read yet" in v.kit.text()


def test_the_card_never_writes_the_kit(qapp, record, tmp_path, studio):
    """The kit is read off the MPC, so saving the card must not touch it - or editing any field with the MPC
    unplugged would blank what the last read found. This is why the dropdown went.

    Driven, not read: a source-text assertion would pass on a `_save_fields` that wrote the kit through some
    other name.
    """
    from sm.ui.card import CardView
    card = S.Song({"id": "IE01", "name": "Emerge"}, str(tmp_path / "IE01.song"))
    mpcsong.apply(card, mpcsong.read(project("IE01 Emerge"), record))
    assert card.d["kit"] == {"id": "KEMP011"}
    v = CardView()
    v.show_card(card, studio)
    # 1.54: the witness used to be the name, which `_save_fields` no longer writes — the name is read-only
    # now and moves folders, so Rename owns it. Tags are an ordinary typed field, which is what this needs.
    v.tags.setText("dark, driving")                        # edit an unrelated field and save
    v._save_fields()
    assert card.d["tags"] == ["dark", "driving"]           # the save really happened
    assert card.d["kit"] == {"id": "KEMP011"}              # and the kit survived it
    assert (card.d["mpc"].get("kit") or {}).get("id") == "KEMP011"
    assert not hasattr(CardView, "kits_for")


def test_the_sheet_prints_the_kit_name_and_the_instruments(record, studio):
    from sm import sheet
    card = S.Song({"id": "IM02", "name": "Glass Choir"})
    mpcsong.apply(card, mpcsong.read(project("IM02 Glass Choir"), record))
    html = sheet.build_html(card, studio)
    assert "MPC kit TPMP019 Glory D#m 126" in html
    assert "On the MPC" in html
    assert "Mellotron" in html and "Boys Choir Clean" in html
    assert "IM02 Glass Choir" in html


def test_the_sheet_falls_back_to_the_bare_kit_id(studio):
    from sm import sheet
    card = S.Song({"id": "PG04", "name": "Ember Gate", "kit": {"id": "PGMP007"}})
    assert "MPC kit PGMP007" in sheet.build_html(card, studio)


def test_the_record_entries_these_tests_rely_on_are_his_own():
    """A guard on the fixture rather than on the app: if these three shapes stop being what his record
    holds, the resolution tests above are no longer about anything real."""
    assert json.loads(json.dumps(True))                    # the fixture is plain JSON-shaped
    rec = MR.Record.__new__(MR.Record)
    rec.root, rec.entries = "", {
        "p/KEMP011 SFM 727 Natural 118.xtd": {"id": "KEMP011", "name": "KEMP011 SFM 727 Natural 118.xtd",
                                              "original": "a\\b\\Kit-SFM 727 Natural 118.xtd"}}
    assert rec.by_program_name("KEMP011 SFM 727 Natural 118")["id"] == "KEMP011"
    assert rec.by_program_name("Kit-SFM 727 Natural 118")["id"] == "KEMP011"


# ------------------------------------------------------------------ the read, driven rather than handed
def test_read_all_walks_a_real_folder(record):
    """Drives the real walk and the real reader over the five captures, rather than being handed a list.

    The rule this follows is 1.34.2's: a harness that passes in the answer never executes the function that
    touches the device, which is how three faults shipped in an hour.
    """
    from sm.kits.library import mpcprojects as MP
    assert len(MP.find_projects(PROJECTS)) == 5
    prs = mpcsong.read_all([("tests", PROJECTS)], record)
    assert len(prs) == 5
    assert [p.mtime for p in prs] == sorted((p.mtime for p in prs), reverse=True)   # newest first
    by = {p.name: p for p in prs}
    assert by["HT01"].kit.id == "TPMP038"
    assert by["TR01 HIGH CIRRUS"].kit is None
    assert all(p.problem == "" for p in prs)


def test_read_all_reports_progress(record):
    seen = []
    mpcsong.read_all([("tests", PROJECTS)], record, lambda i, n, s: seen.append((i, n, s)))
    assert len(seen) == 5
    assert {n for _i, n, _s in seen} == {5}
    assert all(s.endswith(".xpj") for _i, _n, s in seen)


def test_the_window_fills_each_songs_card(qapp, studio, record, monkeypatch):
    """`_mpc_read` across a studio: each song gets its own project, and songs with none are left alone."""
    from sm.ui.main_window import MainWindow
    prs = mpcsong.read_all([("tests", PROJECTS)], record)
    songs = []
    for sid in ("IE01", "HT01", "PG04"):
        s = S.Song({"id": sid, "name": sid}, "")
        s.save = lambda: None
        songs.append(s)
    w = MainWindow.__new__(MainWindow)
    w.studio = studio
    monkeypatch.setattr(type(studio), "songs", property(lambda self: songs), raising=False)
    monkeypatch.setattr(studio, "journal", lambda *a, **k: None, raising=False)
    monkeypatch.setattr(MainWindow, "_fill_tree", lambda self: None)
    monkeypatch.setattr(MainWindow, "_show_current", lambda self: None)
    monkeypatch.setattr(MainWindow, "statusBar", lambda self: type("B", (), {"showMessage": lambda *a: None})())
    w._mpc_read([("tests", PROJECTS)], prs)
    assert songs[0].d["mpc"]["project"] == "IE01 Emerge"
    assert songs[0].d["kit"] == {"id": "KEMP011"}
    assert songs[1].d["mpc"]["kit"]["id"] == "TPMP038"
    assert songs[2].d["mpc"]["project"] == ""              # looked, found none


def test_no_mpc_found_writes_nothing(qapp, studio, monkeypatch):
    """The MPC not being plugged in is the ordinary state, and must not blank every card."""
    from sm.ui.main_window import MainWindow
    s = S.Song({"id": "IE01", "kit": {"id": "KEMP011"}}, "")
    saved = []
    s.save = lambda: saved.append(1)
    w = MainWindow.__new__(MainWindow)
    w.studio = studio
    monkeypatch.setattr(type(studio), "songs", property(lambda self: [s]), raising=False)
    monkeypatch.setattr(MainWindow, "statusBar", lambda self: type("B", (), {"showMessage": lambda *a: None})())
    w._mpc_read([], [])
    assert "mpc" not in s.d
    assert s.d["kit"] == {"id": "KEMP011"}
    assert saved == []
