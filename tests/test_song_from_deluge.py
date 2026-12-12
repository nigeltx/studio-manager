"""1.47: what the song card and sheet take from the Deluge itself.

Nigel, 12 Dec 2026: *Populate the pattern based on what is actually in the deluge* and *the song sheet should
also pull bpm from the deluge*. Both come out of the song file, and both needed a fact about the format that
could not be guessed, so each one is tested against his own PT01 rather than against a fixture written to
agree with the code.
"""
import os

import pytest
from PySide6.QtWidgets import QApplication

from sm import deluge as D
from sm.patterns import model as PM
from tests.conftest import DATA

PT01 = os.path.join(DATA, "real_pt01.XML")


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _pt01() -> bytes:
    with open(PT01, "rb") as f:
        return f.read()


# ---------------------------------------------------------------- the tempo
#
# The Deluge stores no BPM. It stores how long a timer tick lasts in audio samples, and `inputTickMagnitude`
# says how many ticks make a beat. The one thing that had to be established rather than assumed is the SIGN of
# timerTickFraction, and his PT01 settles it: read unsigned the formula lands on an exact integer.
def test_his_pt01_tempo_is_exactly_143():
    ds = D.parse(_pt01(), "SONGS/Pt01.XML")
    assert ds.bpm == 143.0


def test_a_whole_tempo_is_kept_whole():
    """"143.0 BPM" on a song sheet reads like a measurement; 143 reads like a tempo. One rule, used by both
    the card's own field and Read Deluge, so the file never holds one shape in one case and the other in the
    other."""
    from sm import song as S
    assert S.tidy_bpm(143.0) == 143 and isinstance(S.tidy_bpm(143.0), int)
    assert S.tidy_bpm(143.75) == 143.75
    assert S.tidy_bpm(0) is None and S.tidy_bpm(None) is None and S.tidy_bpm("x") is None


def test_the_fraction_is_unsigned_and_that_is_what_makes_it_exact():
    """timePerTimerTick=192, timerTickFraction=-1096267876, inputTickMagnitude=2 — his real numbers.

    Unsigned gives 143.0000; signed gives 143.7458, which is not a tempo anybody sets. An exact integer to
    ten significant figures is the evidence, so if someone 'fixes' the sign this fails."""
    assert D.bpm_of(192, -1096267876, 2) == 143.0
    signed = 60 * 44100 / ((192 + -1096267876 / 2 ** 32) * 96)
    assert round(signed, 4) == 143.7458 and signed != 143.0


def test_the_magnitude_is_read_not_assumed():
    """24 ticks a beat shifted by inputTickMagnitude: the same tick length at magnitude 3 is half the tempo."""
    assert D.bpm_of(192, -1096267876, 3) == round(143.0 / 2, 2)
    assert D.bpm_of(192, -1096267876, 1) == 286.0


def test_nonsense_gives_zero_so_the_card_keeps_what_it_had():
    for args in ((None, None, None), ("", "", ""), (0, 0, 2), (-5, 0, 2)):
        assert D.bpm_of(*args) == 0.0


def test_the_deluge_wins_but_only_when_it_said(studio):
    """Nigel chose 'the Deluge wins, always' — so the sheet says what plays. A song file with no tempo in it
    is not a tempo of zero, so the card keeps what it had."""
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    s.d["bpm"] = 120
    s.save()
    D.apply(s, D.parse(_pt01(), "SONGS/Pt01.XML"), studio)
    assert s.d["bpm"] == 143 and isinstance(s.d["bpm"], int)
    s.d["bpm"] = 120
    quiet = D.parse(b'<song firmwareVersion="c1.3.0"><instruments /></song>', "SONGS/Pt01.XML")
    assert quiet.bpm == 0.0
    D.apply(s, quiet, studio)
    assert s.d["bpm"] == 120, "a song file that says nothing must not blank the tempo"


# ---------------------------------------------------------------- the clips
def test_only_the_clips_with_notes_come_back():
    """Four of his seven clips are empty. An empty clip has nothing to match, and listing it would make the
    card claim the song has parts it hasn't."""
    clips = PM.clips_in_song(_pt01())
    assert [c.index for c in clips] == [4, 5]
    assert all(c.pattern.notes for c in clips)


def test_a_clip_is_a_kit_by_its_preset_folder_not_by_scaletype():
    """A clip carries no scaleType at all, so reading one would call every kit clip melodic and hash it on
    yNote. His two are kit clips, four bars, played by the kit named Syntakt."""
    clips = PM.clips_in_song(_pt01())
    assert [c.pattern.kind for c in clips] == ["kit", "kit"]
    assert [c.pattern.bars for c in clips] == [4, 4]
    assert {c.kit_name for c in clips} == {"Syntakt"}
    assert [c.section for c in clips] == [1, 0]


def test_kit_rows_come_from_drumindex(two_clips=None):
    """A saved pattern file numbers kit rows with yDisplay; a clip inside a song uses drumIndex. Read by
    yDisplay his clips collapse from eleven and seven rows onto row 0 — a flattened fiction that matches
    nothing in the library."""
    clips = PM.clips_in_song(_pt01())
    assert sorted({n[2] for n in clips[0].pattern.notes}) == [0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
    assert sorted({n[2] for n in clips[1].pattern.notes}) == [0, 1, 2, 5, 6, 7, 8]
    import re
    import xml.etree.ElementTree as ET
    root = ET.fromstring(b"<f>" + re.sub(rb"<\?xml[^>]*\?>", b"", _pt01()) + b"</f>")
    flat = PM._notes_in(list(root.iter("instrumentClip"))[4], True, drum_index=False)
    assert sorted({n[2] for n in flat}) == [0]


def test_two_different_clips_are_two_different_patterns():
    a, b = PM.clips_in_song(_pt01())
    assert a.pattern.hash != b.pattern.hash


def test_a_song_we_cannot_read_raises_rather_than_half_reporting():
    import pytest
    with pytest.raises(PM.PatternFileError):
        PM.clips_in_song(b"<song><broken")


def test_an_unreadable_clip_does_not_lose_the_whole_song():
    """`parse` keeps the samples, synths and MIDI it already read; only the clips are missing.

    Both shapes of broken row, because they failed differently: data that is the wrong LENGTH was already
    caught, and data of the right length that is not HEX raised ValueError straight out of int() with nothing
    above to catch it. Harmless while this only read pattern files; on the Read Deluge path one bad row in one
    clip would have taken down the whole song's read."""
    head = (b'<song firmwareVersion="c1.3.0"><instruments><sound presetName="Lead" /></instruments>'
            b'<sessionClips><instrumentClip><noteRows><noteRow noteData="')
    for data in (b"0xZZ", b"0x" + b"Z" * 18):
        ds = D.parse(head + data + b'" /></noteRows></instrumentClip></sessionClips></song>', "SONGS/X.XML")
        assert ds.synths == ["Lead"] and not ds.problem and ds.clips == []


# ---------------------------------------------------------------- matching clips to the library
#
# These build a REAL clip — the library pattern's own note rows, as the Deluge writes them — rather than
# handing _apply_patterns a Pattern object it would never meet in the wild. The one thing that has to be
# translated is the row attribute, which is the difference the whole match turns on.
def _song_with(patterns) -> bytes:
    """A Deluge song whose clips are these library patterns, written the way a song writes them."""
    import re
    clips = []
    for p in patterns:
        rows = PM.deluge_xml(p).split("<noteRows>", 1)[1].split("</noteRows>", 1)[0]
        kit = p.kind in ("kit", "drum")
        if kit:                                   # a song numbers a kit row by drumIndex, a file by yDisplay
            rows = re.sub(r'yDisplay="(\d+)"', r'drumIndex="\1"', rows)
        folder = ' instrumentPresetFolder="KITS" instrumentPresetName="Syntakt"' if kit else ""
        clips.append(f'<instrumentClip length="{p.width}" section="0" clipName=""{folder}'
                     f' yNoteOfBottomRow="{p.root}"><noteRows>{rows}</noteRows></instrumentClip>')
    return ('<?xml version="1.0" encoding="UTF-8"?><song firmwareVersion="c1.3.0" timePerTimerTick="192" '
            'timerTickFraction="-1096267876" inputTickMagnitude="2"><instruments /><sessionClips>'
            + "".join(clips) + "</sessionClips></song>").encode()


def test_a_clip_is_matched_back_to_the_pattern_it_came_from(studio):
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    s.save()
    p = PM.load_pattern(studio.patterns["PCDR001"].path)
    D.apply(s, D.parse(_song_with([p]), "SONGS/PT01.XML"), studio)
    assert [x["id"] for x in s.patterns()] == ["PCDR001"]
    assert s.patterns()[0]["from"] == "deluge"
    assert s.patterns()[0]["clip"]["section"] == 0


def test_clips_are_numbered_among_the_ones_with_notes(studio):
    """Not by their raw position in the file. PT01's two clips with notes are the 5th and 6th instrumentClips,
    and a card saying "Clip 4" and "Clip 5" with no 1-3 anywhere would point at something Nigel cannot see."""
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    s.save()
    D.apply(s, D.parse(_pt01(), "SONGS/Pt01.XML"), studio)
    clips = [x["clip"] for x in s.patterns() if x.get("clip")]
    assert [c["n"] for c in clips] == [1, 2]
    assert [c["at"] for c in clips] == [4, 5], "the real position is kept, for a log"


def test_a_clip_that_matches_nothing_is_still_listed(studio):
    """Nigel's choice over hiding it. A clip edited on the Deluge after it was loaded matches nothing, and a
    card that hid it would claim the song has fewer parts than it has."""
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    s.save()
    p = PM.load_pattern(studio.patterns["PCDR001"].path)
    # A note REMOVED, not added: a note added on a row DRUMS-2 cannot express is dropped by the translation on
    # the way out, so the clip would still be the library's pattern. Taking one away cannot be undone that way.
    p.notes.pop()
    p._hash = ""
    D.apply(s, D.parse(_song_with([p]), "SONGS/PT01.XML"), studio)
    line = s.patterns()[0]
    assert line["id"] == "" and line["clip"]["kind"] == "kit"
    assert line["clip"]["notes"] == len(p.notes)


def test_a_pattern_on_the_card_the_song_does_not_play_is_kept_and_marked(studio):
    """Read Deluge is not a reason to throw away what Nigel typed. The card can say three things at once."""
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    s.add_pattern("PCBS001")                              # by hand, and not in the song
    s.save()
    p = PM.load_pattern(studio.patterns["PCDR001"].path)
    D.apply(s, D.parse(_song_with([p]), "SONGS/PT01.XML"), studio)
    by_id = {x.get("id"): x for x in s.patterns()}
    assert set(by_id) == {"PCDR001", "PCBS001"}
    assert not by_id["PCDR001"].get("not_in_song")
    assert by_id["PCBS001"]["not_in_song"] is True


def test_the_clips_keep_the_songs_own_order(studio):
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    s.save()
    ps = [PM.load_pattern(studio.patterns[p].path) for p in ("PCBS001", "PCDR001")]
    D.apply(s, D.parse(_song_with(ps), "SONGS/PT01.XML"), studio)
    assert [x["id"] for x in s.patterns()] == ["PCBS001", "PCDR001"]


def test_reading_twice_does_not_pile_lines_up(studio):
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    s.save()
    p = PM.load_pattern(studio.patterns["PCDR001"].path)
    data = _song_with([p])
    D.apply(s, D.parse(data, "SONGS/PT01.XML"), studio)
    D.apply(s, D.parse(data, "SONGS/PT01.XML"), studio)
    assert [x["id"] for x in s.patterns()] == ["PCDR001"]


# ---------------------------------------------------------------- the hash index
def test_the_hash_index_is_built_once_and_dropped_with_the_patterns(studio):
    """It opens and hashes every .pmpat, and only Read Deluge needs it — so it is built on demand, not in
    read_patterns, which runs on every rescan."""
    first = studio.pattern_hashes()
    assert first and studio.pattern_hashes() is first, "cached"
    studio.read_patterns()
    assert studio.pattern_hashes() is not first, "and dropped when the patterns are read again"


def test_every_library_pattern_is_findable_by_its_own_hash(studio):
    index = studio.pattern_hashes()
    for pid, info in studio.patterns.items():
        p = PM.load_pattern(info.path)
        assert index.get(p.hash) == pid


# ---------------------------------------------------------------- the card's own fields
def test_the_scale_is_a_dropdown_of_the_scales_the_checker_knows():
    """`studio.misfits` compares this against each pattern's scale BY NAME, so free text meant a typo quietly
    made every pattern read as a key misfit. The list is model.SCALES, so the two cannot disagree."""
    from sm.ui import card as C
    assert C.SCALES[0] == "" and set(C.SCALES[1:]) == set(PM.SCALES)
    assert "phrygian" in C.SCALES and "harmonic-minor" in C.SCALES


def test_a_scale_the_list_has_not_got_is_kept_not_cleared(qapp):
    """A card written before 1.47 can hold anything that was typed, and opening it must not blank it."""
    from sm.ui.card import CardView
    v = CardView()
    v._set_scale("phrygian")
    assert v.scale.currentText() == "phrygian"
    v._set_scale("double harmonic")
    assert v.scale.currentText() == "double harmonic", "an unknown scale is added rather than dropped"
    v._set_scale("")
    assert v.scale.currentText() == ""


def test_a_fractional_tempo_survives_the_card(qapp):
    """The Deluge keeps its tempo as a tick length, so it can hold 143.75 as easily as 143. The field was a
    whole-number spin box until the Deluge started filling it in — and it writes 143, not 143.00, because a
    trailing .00 reads like a measurement rather than a tempo."""
    from sm.ui.card import CardView
    v = CardView()
    for value, shown in ((143.75, "143.75"), (143.0, "143"), (128.0, "128"), (0.0, "—")):
        v.bpm.setValue(value)
        assert v.bpm.value() == value and v.bpm.text() == shown


def test_the_kit_list_is_the_songs_genre_of_mpc_kits(studio, monkeypatch):
    """1.47: an MPC kit is not filed per song the way a Deluge kit was, so the list is narrowed by the song's
    own sub-genre through the ID — song PG04 offers the PGMP… kits, and nobody else's."""
    from sm.ui.main_window import MainWindow

    class _K:
        def __init__(self, kid, name):
            self.kid, self.name = kid, name

        @property
        def code(self):
            return self.kid[:2]

    kits = [_K("PGMP001", "Goa Kit"), _K("PGMP002", "Goa Two"), _K("TMMP001", "Techno Kit"), _K("", "No ID")]
    monkeypatch.setattr("sm.kits.library.mpckits.read", lambda root: kits)
    w = MainWindow.__new__(MainWindow)
    w.studio = studio
    assert MainWindow._kits_for_song(w, "PG04") == [("PGMP001", "PGMP001  Goa Kit"), ("PGMP002", "PGMP002  Goa Two")]
    assert MainWindow._kits_for_song(w, "TM01") == [("TMMP001", "TMMP001  Techno Kit")]
    assert MainWindow._kits_for_song(w, "") == []
