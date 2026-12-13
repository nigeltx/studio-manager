import os

from sm.patterns import model as m
from sm.patterns import request


def test_midi_import(tmp_path):
    import mido
    mf = mido.MidiFile(ticks_per_beat=480)
    t = mido.MidiTrack(); mf.tracks.append(t)
    for i, note in enumerate((38, 41, 45, 50)):
        t.append(mido.Message("note_on", note=note, velocity=100, time=0 if i == 0 else 0))
        t.append(mido.Message("note_off", note=note, velocity=0, time=480))
    path = str(tmp_path / "Bass Idea.mid")
    mf.save(path)
    from sm.patterns.midifile import read_midi
    p = read_midi(path)
    assert p.kind == "melodic" and p.bars == 1 and p.root == 38
    assert [(n[0], n[1], n[2]) for n in p.notes] == [(0, 96, 38), (96, 96, 41), (192, 96, 45), (288, 96, 50)]


def test_midi_drums_map_to_the_librarys_rows(tmp_path):
    import mido
    mf = mido.MidiFile(ticks_per_beat=96)
    t = mido.MidiTrack(); mf.tracks.append(t)
    for note in (36, 42):
        t.append(mido.Message("note_on", channel=9, note=note, velocity=100, time=0))
        t.append(mido.Message("note_off", channel=9, note=note, velocity=0, time=24))
    path = str(tmp_path / "beat.mid")
    mf.save(path)
    from sm.patterns.midifile import read_midi
    p = read_midi(path)
    # 1.58: DRUMS-3's ROWS (kick 0, closed hat 2) - not its MIDI notes (36, 38), which `place` would give
    assert p.kind == "kit" and {n[2] for n in p.notes} == {m.rows("DRUMS-3").index("kick"),
                                                         m.rows("DRUMS-3").index("chat")} == {0, 2}
    assert p.kit_layout == "DRUMS-3"


def test_request_text():
    t = request.build({"genre": "Psy Chill", "part": "Bass", "count": 4, "key": "D", "scale": "phrygian",
                       "bars": "4 bars", "bpm": "95-110", "style": "rolling", "ids": ["PCBS002", "PCBS003",
                                                                                      "PCBS004", "PCBS005"]})
    assert "4 new psy chill bass patterns" in t and "Use IDs PCBS002 to PCBS005." in t
    assert "Key: D phrygian." in t and "Tempo: 95-110 BPM." in t and "Plays on the SUB 37." in t
    assert "Studio › Patterns › AI › Claude › Psy › Chill › Bass" in t
    t = request.build({"mode": "replace", "replace": "PCBS001", "replace_what": "fewer notes", "part": "Bass"})
    assert t.startswith("Studio Manager — replace PCBS001.") and "fewer notes" in t and "same ID, PCBS001" in t
    t = request.build({"genre": "Psy Goa", "part": "Drums", "count": 1, "ids": ["PGDR001"]})
    # 1.26: the request named the Syntakt kit the drums would play on. There is no Syntakt side now, so it
    # says the drums play on a Deluge kit built to the library's standard instead (DRUMS-3 since 1.58), and
    # asks for the layout to be named, because a drum file without one is read as DRUMS-2 by history.
    assert "Use ID PGDR001." in t and "Key:" not in t
    assert "Deluge kit built to DRUMS-3" in t and "Syntakt" not in t
    assert '"layout": "DRUMS-3"' in t and "DRUMS-2" not in t


def test_usb_read_with_a_fake_deluge(tmp_path, pc01):
    """Read Deluge over USB, against a pretend Deluge answering the file commands from a folder."""
    from sm.patterns import deluge as dl
    from sm.usb.link import DelugeLink
    from tests.patterns.fake_deluge import FakeDeluge
    card = tmp_path / "card"
    p = pc01.patterns[0]
    f = card / "PATTERNS" / "RHYTHMIC" / "KIT" / "PC01 Velvet Dusk" / (p.label + ".XML")
    f.parent.mkdir(parents=True)
    f.write_text(m.deluge_xml(p))
    link = DelugeLink(FakeDeluge(str(card)), timeout=2)
    link.start_session()
    files = dl.read_usb(link=link)
    assert [x["path"] for x in files] == [f"PATTERNS/RHYTHMIC/KIT/PC01 Velvet Dusk/{p.label}.XML"]
    assert files[0]["hash"] == p.hash


def test_session_reply_with_id_zero(tmp_path):
    """The Deluge answers 'session' with id 0 (0.1.0 timed out on it)."""
    from sm.usb.link import DelugeLink
    from tests.patterns.fake_deluge import FakeDeluge
    link = DelugeLink(FakeDeluge(str(tmp_path)), timeout=1)
    link.start_session()
    assert (link.mid_lo, link.mid_hi) == (9, 15)
