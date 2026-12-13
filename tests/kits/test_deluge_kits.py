"""Reading Deluge kits (1.25).

Every test here runs against the five kit files off Nigel's own card (tests/data/kits), because the format was
learned from them and a made-up fixture would only prove the parser agrees with itself:

    Mpc.XML          8 MIDI rows, notes 36-43, the kit he built for the MPC — and row 1 on a different channel
    Syntakt.XML     14 MIDI rows, the kit that plays the Syntakt's twelve tracks
    We01.XML        16 rows, 12 samples and 4 MIDI, his working template
    Template.XML    the same kit saved under its template name
    003 TR-909.XML  a factory kit: 11 sample rows, and the OLD file shape with its settings in child elements
"""
from __future__ import annotations

import json
import os

import pytest

from sm.kits.library import delugekit as dk
from sm.kits.library import delugeread as dr
from sm.kits.library import ids as kids
from sm.kits.library import kits as K
from sm.kits.library import layout as L
from sm.patterns import standards as S

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data", "kits")


def kit_file(name: str) -> str:
    return os.path.join(DATA, name + ".XML")


def rows(name: str) -> list:
    return dk.read_file(kit_file(name))


# ---------------------------------------------------------------- the file format
def test_the_five_real_kits_are_all_readable():
    """If this breaks, the parser has stopped agreeing with the hardware, not with a fixture."""
    for name, n in [("Mpc", 8), ("Syntakt", 14), ("We01", 16), ("Template", 16), ("003 TR-909", 11)]:
        assert len(rows(name)) == n, f"{name} should have {n} rows"


def test_settings_are_read_from_attributes_or_child_elements():
    """The shape differs by who wrote the file: Community Firmware 1.3 writes attributes, the factory kits
    write child elements. Reading only one of the two is what made a factory kit come back nameless."""
    import xml.etree.ElementTree as ET
    new = ET.parse(kit_file("We01")).getroot()
    old = ET.parse(kit_file("003 TR-909")).getroot()
    assert new.get("modFXType") == "flanger" and new.find("modFXType") is None, "the new shape: an attribute"
    assert old.get("modFXType") is None and old.find("modFXType") is not None, "the old shape: a child element"
    assert dk.setting(new, "modFXType") == dk.setting(old, "modFXType") == "flanger", "read the same either way"
    assert dk.setting(old, "lpfMode") == "24dB", "and one the new shape doesn't carry at all"
    assert dk.setting(new, "nosuchsetting") == ""


def test_a_factory_kits_rows_have_names_and_samples():
    """The regression this is really for: <name> and <fileName> as child elements, not attributes."""
    r = rows("003 TR-909")
    assert [x.name for x in r][:4] == ["KICK", "SNAR", "HATC", "HATO"]
    assert r[0].sample == "SAMPLES/DRUMS/KICK/KK0042_909_KICK.WAV"
    assert all(x.sample for x in r), "every row of a sample kit has a sample"


def test_rows_are_bottom_first_and_numbered_from_one():
    r = rows("We01")
    assert r[0].index == 0 and r[0].row == 1, "the file's first row is the bottom row"
    assert r[0].voice == "kick", "and on a DRUMS-2 kit the bottom row is the kick"
    assert r[-1].row == 16


def test_a_midi_row_carries_a_channel_counting_from_zero():
    r = rows("Mpc")
    assert r[0].kind == dk.MIDI
    assert r[0].channel == 10, "channel 9 in the file is MIDI channel 10"
    assert r[1].channel == 1, "and channel 0 is channel 1"
    assert [x.note for x in r] == list(range(36, 44))


def test_a_sample_row_carries_no_note():
    """Which is the whole reason a Deluge kit is a rows standard and not a notes one."""
    for r in rows("We01"):
        if r.kind == dk.SOUND:
            assert r.note == -1 and r.channel == -1


def test_what_isnt_a_kit_file_is_refused_with_a_reason():
    song = os.path.join(HERE, "data", "real_pt01.XML")
    with pytest.raises(ValueError, match="<song>"):
        dk.read_xml(open(song, "rb").read())
    with pytest.raises(ValueError, match="not XML"):
        dk.read_xml(b"<kit")
    with pytest.raises(ValueError, match="soundSources"):
        dk.read_xml(b"<kit></kit>")


def test_the_name_comes_from_the_file_name():
    """A standalone kit file holds no name of its own: presetName only exists on the copy inside a song."""
    assert dk.name_of("KITS/PG04B.XML") == "PG04B"
    assert dk.name_of("/KITS/003 TR-909.XML") == "003 TR-909"


# ---------------------------------------------------------------- guessing what a row plays
def test_a_name_beats_the_folder_it_sits_in():
    """DRUMS/CYMBAL holds both cymbals and DRUMS/SNARE holds the rim, so the file's own name is better
    evidence than the folder. Getting this backwards reported every honest row as wrong."""
    by = {r.name: (r.voice, r.sure) for r in rows("003 TR-909")}
    assert by["RIDE"] == ("ride", True), "in DRUMS/CYMBAL, but it says ride"
    assert by["CRAS"] == ("crash", True)
    assert by["RIM"] == ("rim", True), "in DRUMS/SNARE, but it says rim"
    assert by["TOML"][0] == "toml" and by["TOMH"][0] == "tomh"


def test_a_vague_word_is_never_treated_as_certain():
    hat = next(r for r in rows("We01") if "HC0270" in r.name)
    assert hat.voice == "chat" and hat.sure is False, "'HAT' doesn't say which hat"
    tom = next(r for r in rows("We01") if "TM0047" in r.name)
    assert tom.voice == "tomm" and tom.sure is False, "'TOM' doesn't say which tom"


def test_the_sample_folder_is_the_fallback():
    assert dk.type_folder("SAMPLES/DRUMS/KICK/x.WAV") == "DRUMS/KICK"
    assert dk.type_folder("SAMPLES/VOCAL/x.WAV") == "VOCAL"
    assert dk.type_folder("KITS/x.XML") == "", "not in the library's layout"
    assert dk.guess_voice("", "SAMPLES/VOCAL/anything.WAV") == ("vocal", True)
    assert dk.guess_voice("", "") == ("", False), "an unassigned MIDI row"


def test_a_vocal_row_is_recognised():
    """1.25 put Vocal on row 15, so the reader has to know one when it sees one."""
    assert dk.guess_voice("VOX 1", "")[0] == "vocal"
    assert dk.guess_voice("", "SAMPLES/VOCAL/VO0001_AAH.WAV") == ("vocal", True)


# ---------------------------------------------------------------- the DRUMS-3 verdict (1.58; DRUMS-2 before)
def test_a_kit_built_to_drums_3_passes():
    built = [dk.Row(index=i, kind=dk.SOUND, name=v, voice=v, sure=True)
             for i, v in enumerate(S.row_names(S.load()["DRUMS-3"]))]
    v = dk.check(built)
    assert v.standard == "DRUMS-3"
    assert v.ok, f"a kit in DRUMS-3 order should pass, got {v.notes + v.extra}"
    # seventeen ROWS, not the 128 MIDI notes a notes standard's `positions` counts
    assert v.placed == 17 and v.positions == 17


def test_a_kit_without_a_rumble_row_is_not_short():
    """DRUMS-3's seventeenth row is the rumble on pad B01, left empty on a kit with no second kick."""
    built = [dk.Row(index=i, kind=dk.SOUND, name=v, voice=v, sure=True)
             for i, v in enumerate(S.row_names(S.load()["DRUMS-3"])[:16])]
    assert dk.check(built).ok


def test_any_perc_on_any_perc_row_is_right():
    """Perc / FX 1-4 fill from a kit's own percussion in its own order, so a conga on Perc / FX 3 is not a
    mistake for wanting a different perc."""
    built = [dk.Row(index=i, kind=dk.SOUND, name=v, voice=v, sure=True)
             for i, v in enumerate(S.row_names(S.load()["DRUMS-3"]))]
    built[14] = dk.Row(index=14, kind=dk.SOUND, name="CONGA", voice="perc", sure=True)
    assert dk.check(built).ok


def test_a_midi_row_is_never_matched_against_a_voice():
    """A MIDI row's sound is on the other machine, so it cannot say what it plays. Comparing one against a
    voice produced a complaint on every row of the MPC and Syntakt kits, which is noise, not findings."""
    v = dk.check(rows("Mpc"))
    assert not v.notes, f"no per-row complaints about MIDI rows, got {v.notes}"
    assert v.extra, "but the kit as a whole still has things to say"


def test_the_mpc_kits_channel_split_is_found():
    """Row 1 on channel 10 and the rest on channel 1: his kick would not play with the others."""
    v = dk.check(rows("Mpc"))
    split = [x for x in v.extra if "channel" in x]
    assert split and "row 1 on channel 10" in split[0] and "channel 1" in split[0]


def test_a_chromatic_run_is_confirmed_not_complained_about():
    v = dk.check(rows("Mpc"))
    assert any("36 to 43" in g and "chromatic" in g for g in v.good)
    assert not any("chromatic" in x for x in v.extra + v.notes)


def test_two_rows_sending_the_same_note_are_named():
    """On the card, Syntakt.XML row 2 sends note 1, the same as row 5 — so two rows play one track and the
    one below it goes unused. The copy inside his PT01 song has note 0 there."""
    v = dk.check(rows("Syntakt"))
    assert any("rows 2 and 5 both send note 1" in x for x in v.extra)
    assert any("rows 10, 11 and 12 all send note 7" in x for x in v.extra)


def test_an_unassigned_midi_row_is_called_out_as_not_silent():
    v = dk.check(rows("Template"))
    spare = [x for x in v.extra if "defaults" in x]
    assert spare and "not silent" in spare[0] and "2, 7, 9, 13" in spare[0]


def test_a_short_kit_says_which_voices_have_no_row():
    v = dk.check(rows("Syntakt"))
    assert any("no row for Perc / FX 3" in x for x in v.extra), v.extra
    assert not any("Kick 2" in x for x in v.extra), "the rumble row is optional"


def test_a_row_past_the_end_is_reported_per_row():
    extra = [dk.Row(index=i, kind=dk.SOUND, name="x", voice="kick", sure=True) for i in range(18)]
    v = dk.check(extra)
    assert any("row 18 is past the end of DRUMS-3, which has 17 rows" in n for n in v.notes)


def test_his_template_is_judged_against_drums_3():
    """What his template (built to DRUMS-2) gets wrong against DRUMS-3: the ride where Perc / FX 2 now is.
    Its two congas sit on Perc / FX 3 and 4, which is right; and there is no Vocal or TRIG row to want."""
    v = dk.check(rows("Template"))
    assert any(n.startswith("row 14 wants Perc / FX 2 but holds a ride") for n in v.notes)
    assert not any("CON" in n for n in v.notes), "a conga on a Perc / FX row is a perc where a perc goes"
    assert not any("Vocal" in n or "TRIG" in n for n in v.notes + v.extra)


def test_a_tom_where_a_tom_belongs_is_given_the_benefit_of_the_doubt():
    """Three rows of DRUMS/TOM samples named only _01 _02 _03 cannot be told apart, and the standard wants
    high, mid and low. Reporting those three would be noise about a kit that is almost certainly right."""
    v = dk.check(rows("Template"))
    assert not any("tom" in n.lower() for n in v.notes), v.notes


def test_a_verdict_against_a_standard_the_library_hasnt_got():
    v = dk.check(rows("Mpc"), standard="DRUMS-9")
    assert not v.ok and "isn't a standard" in v.extra[0]


# ---------------------------------------------------------------- which song a kit belongs to
@pytest.mark.parametrize("name,song", [
    ("PG04", "PG04"), ("PG04B", "PG04"), ("PT01", "PT01"), ("PC012", "PC012"),
    ("Mpc", ""), ("Template", ""), ("003 TR-909", ""), ("", ""), ("PG04 Kit", ""),
])
def test_a_kit_named_after_a_song_is_recognised(name, song):
    assert dr.song_of(name) == song


def test_the_plan_files_song_kits_and_leaves_the_rest_alone(tmp_path):
    card = tmp_path / "card" / "KITS"
    card.mkdir(parents=True)
    for src, as_ in [("We01", "PG04"), ("Mpc", "PG04B"), ("003 TR-909", "003 TR-909"), ("We01", "ZZ99")]:
        (card / (as_ + ".XML")).write_bytes(open(kit_file(src), "rb").read())
    found, how = dr.read(str(tmp_path / "card"))
    assert "card" in how
    dr.plan(found, songs=["PG04", "PT01"])
    by = {f.name: f for f in found}
    assert by["PG04"].state == "ready" and by["PG04B"].state == "ready"
    assert by["003 TR-909"].state == "skipped" and "not named after a song" in by["003 TR-909"].skip
    assert by["ZZ99"].state == "skipped" and "hasn't got" in by["ZZ99"].skip


def test_without_a_song_list_any_song_shaped_name_is_filed(tmp_path):
    card = tmp_path / "card" / "KITS"
    card.mkdir(parents=True)
    (card / "ZZ99.XML").write_bytes(open(kit_file("We01"), "rb").read())
    found, _ = dr.read(str(tmp_path / "card"))
    dr.plan(found)
    assert found[0].state == "ready"


# ---------------------------------------------------------------- filing one into the library
@pytest.fixture()
def library(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    return root


def card_with(tmp_path, pairs) -> str:
    card = tmp_path / "card" / "KITS"
    card.mkdir(parents=True, exist_ok=True)
    for src, as_ in pairs:
        (card / (as_ + ".XML")).write_bytes(open(kit_file(src), "rb").read())
    return str(tmp_path / "card")


def test_a_kit_is_filed_under_its_song_with_a_deluge_id(tmp_path, library):
    card = card_with(tmp_path, [("We01", "PG04")])
    found, _ = dr.read(card)
    dr.plan(found, songs=["PG04"])
    kept, failed = dr.keep_all(found, library, genre_for=dr.genre_from_song)
    assert not failed and len(kept) == 1
    kit = kept[0]
    assert kit.kid.startswith("PGDL"), "the genre from the song ID, then DL for the Deluge"
    assert kids.synth_of(kit.kid) == "deluge"
    assert kit.kind == "songs" and kit.who == "PG04"
    assert kit.label == "PG04", "a Deluge kit has no slot, so its label is just its name"
    assert os.path.isfile(os.path.join(library, "Deluge", "Songs", "PG04", "PG04", "kit.json"))


def test_the_raw_file_is_always_kept_with_a_log(tmp_path, library):
    card = card_with(tmp_path, [("Template", "PG04")])
    found, _ = dr.read(card)
    dr.plan(found, songs=["PG04"])
    kit = dr.keep_all(found, library, genre_for=dr.genre_from_song)[0][0]
    read_dir = os.path.join(kit.folder, "Read")
    raw = [n for n in os.listdir(read_dir) if n.endswith(".XML")]
    assert len(raw) == 1
    assert open(os.path.join(read_dir, raw[0]), "rb").read() == open(kit_file("Template"), "rb").read(), \
        "byte for byte, so a bad parse can be fixed without going back to the Deluge"
    log = json.load(open(os.path.join(read_dir, "reads.json"), encoding="utf-8"))
    assert len(log) == 1 and log[0]["rows"] == 16 and log[0]["standard"] == "DRUMS-3"
    assert log[0]["matches"] is False and log[0]["file"] == "KITS/PG04.XML"


def test_reading_the_same_kit_twice_keeps_both_and_overwrites_nothing(tmp_path, library):
    card = card_with(tmp_path, [("Template", "PG04")])
    for when in (1_700_000_000, 1_700_000_061):
        found, _ = dr.read(card)
        dr.plan(found, songs=["PG04"])
        dr.keep_all(found, library, genre_for=dr.genre_from_song, when=when)
    folder = os.path.join(library, "Deluge", "Songs", "PG04", "PG04", "Read")
    assert len([n for n in os.listdir(folder) if n.endswith(".XML")]) == 2
    assert len(json.load(open(os.path.join(folder, "reads.json"), encoding="utf-8"))) == 2


def test_a_second_read_keeps_the_kits_first_id(tmp_path, library):
    card = card_with(tmp_path, [("We01", "PG04")])
    ids = []
    for when in (1_700_000_000, 1_700_000_061):
        found, _ = dr.read(card)
        dr.plan(found, songs=["PG04"])
        ids.append(dr.keep_all(found, library, genre_for=dr.genre_from_song, when=when)[0][0].kid)
    assert ids[0] == ids[1], "an ID belongs to the kit, not to the reading of it"


def test_nothing_is_filed_for_a_skipped_or_broken_file(tmp_path, library):
    card = card_with(tmp_path, [("003 TR-909", "003 TR-909")])
    found, _ = dr.read(card)
    dr.plan(found, songs=["PG04"])
    kept, failed = dr.keep_all(found, library, genre_for=dr.genre_from_song)
    assert not kept and not failed
    assert not os.listdir(L.songs_dir(library, "deluge"))
    with pytest.raises(ValueError):
        dr.keep(found[0], library)


def test_the_genre_comes_from_the_song_id():
    assert dr.genre_from_song("PG04") == "psy goa"
    # 1.51: ZZ is the sketch genre now, so it is a code the list HAS. QQ is the unknown one.
    assert dr.genre_from_song("QQ99") == "", "a code the genre list hasn't got"


# ---------------------------------------------------------------- the library reads them back
def test_a_filed_kit_round_trips_through_the_library(tmp_path, library):
    card = card_with(tmp_path, [("We01", "PG04"), ("Mpc", "PG04B")])
    found, _ = dr.read(card)
    dr.plan(found, songs=["PG04"])
    dr.keep_all(found, library, genre_for=dr.genre_from_song)
    back = {k.name: k for k in K.scan(library)}
    assert set(back) == {"PG04", "PG04B"}
    pg = back["PG04"]
    assert pg.synth == "deluge" and not pg.problem and len(pg.rows) == 16
    assert pg.rows[0].row == 1 and pg.rows[0].voice == "kick"
    assert pg.rows[14].name == "CONM", "row 15, DRUMS-3's Perc / FX 3"
    assert [n for n in dk.check(pg.rows).notes if n.startswith("row 14 wants Perc / FX 2")], \
        "and the verdict reads the same off the stored rows as off the file"


def test_a_deluge_kit_json_carries_its_own_format_string(tmp_path, library):
    """The Syntakt's format string is in every kit Nigel owns and is never renamed, so the Deluge gets one of
    its own rather than a change to that one (CLAUDE.md, Pattern files)."""
    card = card_with(tmp_path, [("We01", "PG04")])
    found, _ = dr.read(card)
    dr.plan(found, songs=["PG04"])
    kit = dr.keep_all(found, library, genre_for=dr.genre_from_song)[0][0]
    d = json.load(open(os.path.join(kit.folder, "kit.json"), encoding="utf-8"))
    assert d["format"] == "studio-manager-deluge-kit" and d["schema"] == 1
    assert "slot" not in d and "tracks" not in d, "a Deluge kit has neither"
    assert d["rows"][0]["row"] == 1, "row numbers in a kit.json are 1-based, as the Deluge shows them"


# ---------------------------------------------------------------- over USB
def test_reading_the_kits_folder_over_usb(tmp_path):
    """Against a pretend Deluge answering the Community Firmware's file commands from a folder."""
    from sm.usb.link import DelugeLink
    from tests.patterns.fake_deluge import FakeDeluge
    card = tmp_path / "card" / "KITS"
    card.mkdir(parents=True)
    (card / "PG04.XML").write_bytes(open(kit_file("We01"), "rb").read())
    (card / "Mpc.XML").write_bytes(open(kit_file("Mpc"), "rb").read())
    (card / "notes.txt").write_text("not a kit")
    link = DelugeLink(FakeDeluge(str(tmp_path / "card")), timeout=2)
    link.start_session()
    found = dr.read_usb(link=link)
    assert [f.name for f in found] == ["Mpc", "PG04"], "only the XML files, in order"
    assert found[1].kit_rows == 16 and found[1].song == "PG04"


def test_an_empty_kits_folder_is_not_an_error(tmp_path):
    from sm.usb.link import DelugeLink
    from tests.patterns.fake_deluge import FakeDeluge
    (tmp_path / "card").mkdir()
    link = DelugeLink(FakeDeluge(str(tmp_path / "card")), timeout=2)
    link.start_session()
    assert dr.read_usb(link=link) == []


# ---------------------------------------------------------------- the window, all the way through

def finish_jobs(app, seconds: float = 10.0):
    """Let the background read finish and its signals arrive (1.28.1).

    read_from_deluge runs on the shared job helper now, so it returns before the read is done — a test that
    asserted straight after it would see an empty library and a window that had done nothing wrong."""
    from PySide6.QtCore import QThreadPool
    QThreadPool.globalInstance().waitForDone(int(seconds * 1000))
    for _ in range(50):
        app.processEvents()


def test_read_from_deluge_files_the_kits_when_the_dialog_is_accepted(tmp_path, monkeypatch):
    """The bug this is really for (1.26.1): the window asked the dialog INSTANCE for `Accepted`, which only
    exists on QDialog the class. It raised AttributeError after the dialog had closed, so a read that had
    worked was thrown away at the last step — and nothing covered this path, because every test stopped at
    the dialog instead of going through it."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    from sm.kits.library import layout as KL
    from sm.kits.ui import main_window as kmw
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))

    root = str(tmp_path / "Kits")
    KL.make_library(root)
    card = card_with(tmp_path, [("We01", "PG04"), ("Mpc", "PG04B"), ("003 TR-909", "003 TR-909")])
    monkeypatch.setattr(dr, "read",
                        lambda src, progress=None, songs=None: (dr.read_card(card, songs=songs), "over USB"))
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.Accepted)

    class Hooks:
        def songs(self):
            return [("PG04", "PG04 Ember Gate")]

    app = QApplication.instance()
    w = kmw.MainWindow(root, hooks=Hooks())
    w.read_from_deluge()
    finish_jobs(app)

    kept = {k.name: k for k in K.scan(root)}
    assert sorted(kept) == ["PG04", "PG04B"], "the song kits are filed and the factory kit is left alone"
    assert all(k.kid.startswith("PGDL") for k in kept.values())
    assert os.path.isfile(os.path.join(kept["PG04"].folder, "Read", "reads.json"))
    assert "Kept 2 kits" in w.statusBar().currentMessage()


def test_read_from_deluge_writes_nothing_when_the_dialog_is_closed(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    from sm.kits.library import layout as KL
    from sm.kits.ui import main_window as kmw
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    root = str(tmp_path / "Kits")
    KL.make_library(root)
    card = card_with(tmp_path, [("We01", "PG04")])
    monkeypatch.setattr(dr, "read",
                        lambda src, progress=None, songs=None: (dr.read_card(card, songs=songs), "over USB"))
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.Rejected)
    app = QApplication.instance()
    kmw.MainWindow(root).read_from_deluge()
    finish_jobs(app)
    assert K.scan(root) == [], "nothing is written until the plan is accepted"


def test_no_dialog_is_asked_for_accepted_on_the_instance():
    """The whole class of the 1.26.1 bug, read out of the source: QDialog.Accepted is a class attribute, and
    asking an instance for it raises at run time in whatever window reaches it first."""
    import pathlib
    import re
    src = pathlib.Path(__file__).resolve().parents[2] / "sm"
    bad = []
    for f in src.rglob("*.py"):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("#", 1)[0]          # a comment may name the mistake; only code counts
            if re.search(r"\b(?!QDialog|QMessageBox|QFileDialog)\w+\.(Accepted|Rejected)\b", code) \
                    and "DialogCode" not in code:
                bad.append(f"{f.name}:{n}: {line.strip()}")
    assert not bad, bad


# ---------------------------------------------------------------- 1.28.1: the freeze, and what caused it
def test_a_kit_it_could_never_keep_is_never_transferred(tmp_path):
    """Nigel, 4 Dec 2026: the app "crashed when i tried to read the kits". It hadn't — it was reading all 22
    kit files on his card over MIDI, ~0.7 s each, and only 2 were named after songs. The other 20 were
    transferred in full and then listed and left alone.

    Whether a kit can be filed is decided by its name, so the answer is known before a byte moves."""
    from sm.usb.link import DelugeLink
    from tests.patterns.fake_deluge import FakeDeluge
    card = tmp_path / "card" / "KITS"
    card.mkdir(parents=True)
    (card / "PG04.XML").write_bytes(open(kit_file("We01"), "rb").read())
    (card / "000 TR-808.XML").write_bytes(open(kit_file("Mpc"), "rb").read())
    (card / "015 Andrew Stirton Frugal.XML").write_bytes(open(kit_file("Mpc"), "rb").read())
    link = DelugeLink(FakeDeluge(str(tmp_path / "card")), timeout=2)
    link.start_session()

    reads = []
    real = link.read
    link.read = lambda path, progress=None: (reads.append(path), real(path, progress))[1]

    found = dr.read_usb(link=link, songs=["PG04"])
    assert reads == ["/KITS/PG04.XML"], f"only the song kit should come down the cable, got {reads}"
    assert [f.name for f in found] == ["000 TR-808", "015 Andrew Stirton Frugal", "PG04"], \
        "and all three are still listed, in order"

    by = {f.name: f for f in found}
    assert by["PG04"].fetched and by["PG04"].kit_rows == 16
    for name in ("000 TR-808", "015 Andrew Stirton Frugal"):
        f = by[name]
        assert not f.fetched
        assert f.size > 0 and f.data == b""
        assert f.problem == "", "a file deliberately not read must not look like one that couldn't be read"
        assert f.state == "skipped" and "not named after a song" in f.why
        assert f.kit_rows == 0


def test_a_kit_for_a_song_this_studio_hasnt_got_is_not_transferred_either(tmp_path):
    from sm.usb.link import DelugeLink
    from tests.patterns.fake_deluge import FakeDeluge
    card = tmp_path / "card" / "KITS"
    card.mkdir(parents=True)
    (card / "PG04.XML").write_bytes(open(kit_file("We01"), "rb").read())
    (card / "ZZ99.XML").write_bytes(open(kit_file("We01"), "rb").read())
    link = DelugeLink(FakeDeluge(str(tmp_path / "card")), timeout=2)
    link.start_session()
    reads = []
    real = link.read
    link.read = lambda path, progress=None: (reads.append(path), real(path, progress))[1]
    found = dr.read_usb(link=link, songs=[("PG04", "PG04 Ember Gate")])
    assert reads == ["/KITS/PG04.XML"]
    zz = next(f for f in found if f.name == "ZZ99")
    assert not zz.fetched and "song ZZ99, which this Studio hasn't got" in zz.why


def test_without_a_song_list_every_song_named_kit_is_still_read(tmp_path):
    """songs=None means the Studio's list is unknown, so the name test is all there is — a song-shaped name
    is read, anything else is not."""
    from sm.usb.link import DelugeLink
    from tests.patterns.fake_deluge import FakeDeluge
    card = tmp_path / "card" / "KITS"
    card.mkdir(parents=True)
    (card / "ZZ99.XML").write_bytes(open(kit_file("We01"), "rb").read())
    (card / "Template.XML").write_bytes(open(kit_file("We01"), "rb").read())
    link = DelugeLink(FakeDeluge(str(tmp_path / "card")), timeout=2)
    link.start_session()
    found = {f.name: f for f in dr.read_usb(link=link)}
    assert found["ZZ99"].fetched, "song-shaped, so it is read"
    assert not found["Template"].fetched, "not a song ID, whatever else it is"


def test_the_same_saving_applies_to_a_card_in_a_reader(tmp_path):
    card = card_with(tmp_path, [("We01", "PG04"), ("Mpc", "000 TR-808")])
    found = {f.name: f for f in dr.read_card(card, songs=["PG04"])}
    assert found["PG04"].fetched and found["PG04"].kit_rows == 16
    assert not found["000 TR-808"].fetched and found["000 TR-808"].size > 0


def test_song_ids_takes_the_list_in_either_shape():
    assert dr.song_ids(None) is None
    assert dr.song_ids(["pg04", " PT01 "]) == {"PG04", "PT01"}
    assert dr.song_ids([("PG04", "Ember Gate"), ("PT01", "Obsidian")]) == {"PG04", "PT01"}


def test_the_kit_read_does_not_run_on_the_ui_thread():
    """What made a working read look like a crash: the whole transfer ran on the UI thread behind a wait
    cursor, so Windows painted "Not Responding" over it and the watchdog dumped frozen.txt six times.

    Read out of the source, because the symptom only shows on a card slow enough to notice."""
    import pathlib
    import re
    src = pathlib.Path(__file__).resolve().parents[2] / "sm" / "kits" / "ui" / "main_window.py"
    body = src.read_text(encoding="utf-8")
    fn = body[body.index("def read_from_deluge"):body.index("def _kits_were_read")]
    code = "\n".join(line.split("#", 1)[0] for line in fn.splitlines())
    assert "run_job(" in code, "the read has to go through the shared job helper"
    assert not re.search(r"^\s*(found|res)\s*,\s*how\s*=\s*dr\.read\(", code, re.M), \
        "dr.read must not be called straight from the UI thread"
    assert "setOverrideCursor" not in code, \
        "a wait cursor is not how a twenty-second read is shown; the progress dialog is"
    assert "QProgressDialog" in body


def test_kits_honours_the_deluge_setting():
    """Songs has always read settings["deluge"]; Kits hardcoded "usb", so a card in a reader was still read
    down the cable at about a second a file."""
    import pathlib
    src = pathlib.Path(__file__).resolve().parents[2] / "sm"
    kits_win = (src / "kits" / "ui" / "main_window.py").read_text(encoding="utf-8")
    assert 'dr.read("usb")' not in kits_win
    assert "deluge_source" in kits_win
    assert "def deluge_source(self)" in (src / "ui" / "main_window.py").read_text(encoding="utf-8")
