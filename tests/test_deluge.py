"""Read Deluge (spec section 7): parse a song file, fill the card, keep a dated copy, check the programs."""
import os

from sm import deluge as D
from tests.conftest import SONG_XML


def test_parse_song_file():
    ds = D.parse(SONG_XML, "SONGS/PT01.XML")
    assert ds.sid == "PT01" and not ds.problem
    assert ds.samples == ["SAMPLES/FX/FX0040_TRANSIENT.WAV", "SAMPLES/DRUMS/OPEN HAT/HO0046_FUN_HAT.WAV",
                          "SAMPLES/MISC/odd one.wav"]
    assert ds.synths == ["Deluge Lead"] and ds.kits == ["SYNTAKT"]
    assert ds.midi == [{"channel": 15, "bank": None, "sub": None, "pgm": None, "name": ""},
                       {"channel": 16, "bank": None, "sub": 15, "pgm": 14, "name": ""}]
    assert D.parse(b"<song><broken", "SONGS/X.XML").problem


def test_names_belong_to_cards():
    assert D.DelugeSong("SONGS/PG04A.XML", 1, 0).sid == "PG04"
    assert D.DelugeSong("SONGS/PG04 Ember Gate.XML", 1, 0).sid == "PG04"
    assert D.DelugeSong("SONGS/SONG001.XML", 1, 0).sid == ""
    assert D.DelugeSong("SONGS/SONG TEMPLATE.XML", 1, 0).sid == ""


def test_apply_fills_samples_sounds_and_keeps_a_copy(studio):
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    studio.plan_slots(s)
    s.save()
    ds = D.parse(SONG_XML, "SONGS/PT01.XML", mtime=1764370000)
    D.apply(s, ds, studio)
    assert [x["id"] for x in s.samples()] == ["FX0040", "HO0046", ""]
    dl = [x for x in s.sounds() if x["synth"] == "deluge"]
    assert dl == [{"synth": "deluge", "name": "Deluge Lead", "origin": "LD020", "role": "", "plays_in": []}]
    copies = os.listdir(os.path.join(s.folder, "Deluge"))
    assert len(copies) == 1 and copies[0].startswith("PT01 ")
    D.apply(s, ds, studio)                                              # unchanged: no second copy, no second line
    assert len(os.listdir(os.path.join(s.folder, "Deluge"))) == 1 and len(s.sounds()) == 4
    # Take 5 opens on PT01A = U16-14 = Sub 15 Pgm 13, but the clip sends Pgm 14; the Sub 37 clip sends nothing
    checks = D.program_checks(s)
    assert any("Pgm 14, which is none" in c for c in checks)
    assert any("No TAKE 5 clip selects PT01A" in c for c in checks)
    assert any("SUB 37 clip (channel 15) sends no program change yet" in c for c in checks)


def test_read_card_and_usb(tmp_path):
    from sm.usb.link import DelugeLink
    from tests.fake_deluge import FakeDeluge
    card = tmp_path / "card"
    (card / "SONGS").mkdir(parents=True)
    (card / "SAMPLES").mkdir()
    (card / "SONGS" / "PT01.XML").write_bytes(SONG_XML)
    (card / "SONGS" / "SONG TEMPLATE.XML").write_bytes(b"<song></song>")
    got = D.read_card(str(card))
    assert [g.path for g in got] == ["SONGS/PT01.XML", "SONGS/SONG TEMPLATE.XML"]
    link = DelugeLink(FakeDeluge(str(card)), timeout=2)
    got = D.read_usb(link=link)
    assert [g.sid for g in got] == ["PT01", ""] and got[0].midi[1]["pgm"] == 14


def test_nigels_real_pt01_song(studio):
    """The PT01 song on Nigel's Deluge (28 Nov 2026): MIDI clips on channels 15 and 16 with no program set yet."""
    from tests.conftest import DATA
    data = open(os.path.join(DATA, "real_pt01.XML"), "rb").read()
    ds = D.parse(data, "SONGS/Pt01.XML", mtime=315532800)            # the USB listing's empty date = 1 Jan 1980
    assert ds.sid == "PT01" and not ds.problem
    assert ds.synths == ["Ps01 Lead", "Ps01 Acid"] and ds.kits == ["Syntakt", "Drums Groove A"]
    assert sorted(m["channel"] for m in ds.midi) == [15, 16]
    assert all(m["bank"] is m["sub"] is m["pgm"] is None for m in ds.midi)
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    studio.plan_slots(s)
    s.save()
    D.apply(s, ds, studio)
    checks = D.program_checks(s)
    assert checks == [
        "The SUB 37 clip (channel 15) sends no program change yet. To select PT01 when the song opens, set its "
        "MIDI program to preset 16-16 (numbers after bench test 3).",
        "The TAKE 5 clip (channel 16) sends no program change yet. To select PT01A when the song opens, set its "
        "MIDI program to Bank NONE · Sub 15 · Pgm 13."]
    copies = os.listdir(os.path.join(s.folder, "Deluge"))
    assert len(copies) == 1 and "1980" not in copies[0]
