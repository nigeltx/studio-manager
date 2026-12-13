"""Patterns are requested FOR A SONG (1.51).

Nigel, 12 Dec 2026: *I want to change my approach to building patterns. I want to move away from generic
genre-based patterns to song-specific patterns... The pattern may be for a song sketch with zz.*

The library's own patterns are written for "any song" in a genre, and his are: nineteen of them, of which
three resemble anything he actually plays. A request is for a song now, the pattern is named after that song
(`PT02 DR`, not `PTDR001`), and it lands in the song's own folder.
"""
from __future__ import annotations

import os
import tempfile

import pytest
from PySide6.QtWidgets import QApplication

from sm import genres
from sm.patterns import library as L
from sm.patterns import request


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


# ---------------------------------------------------------------- the sketch genre
def test_zz_is_the_sketch_genre():
    """A sketch is a song that does not know what it is yet. It gets a REAL id — `ZZ01` — so that every ID
    rule, every folder rule and `sm/regenre.py`'s rename all work on it unchanged; turning `ZZ01` into
    `PT04` later is then the rename that already exists rather than a second mechanism."""
    assert genres.SKETCH == "ZZ"
    assert genres.DEFAULT_FAMILIES["Z"] == "Sketch"
    assert genres.DEFAULT_SUBS["ZZ"] == "Idea"
    assert genres.DEFAULT_GENRES["ZZ"] == "Sketch Idea"


def test_the_sketch_genre_is_last_so_it_is_never_the_default():
    """It is a placeholder for a song with no genre, not a genre to write music for — and the genre picker
    shows the list in its own order, so first means default."""
    assert list(genres.DEFAULT_SUBS)[-1] == genres.SKETCH


def test_is_sketch_reads_the_id():
    assert genres.is_sketch("ZZ01") and genres.is_sketch("zz99")
    assert not genres.is_sketch("PT02") and not genres.is_sketch("") and not genres.is_sketch("ZA01")


def test_the_sketch_genre_is_added_to_an_existing_list_once(tmp_path, studio_root):
    """`DEFAULT_GENRES` seeds a NEW install only — Nigel's `genres.json` is the list on his PC, so adding ZZ
    to the defaults does nothing for him. It goes in through `save_genres`, the one path that checks the list
    against the codes IDs already use, applies it everywhere, saves and journals."""
    from sm.studio import Studio
    st = Studio(studio_root)
    table = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS if c != "ZZ"}
    os.makedirs(os.path.dirname(st.genres_path), exist_ok=True)
    genres.save(st.genres_path, table)
    genres.apply(table)
    assert "ZZ" not in genres.SUBS

    Studio(studio_root).scan()
    assert genres.GENRES["ZZ"] == "Sketch Idea"
    assert "ZZ" in open(st.genres_path, encoding="utf-8").read()

    before = os.path.getmtime(st.genres_path)
    Studio(studio_root).scan()
    assert os.path.getmtime(st.genres_path) == before, "a second scan writes nothing"


# ---------------------------------------------------------------- a song's own pattern IDs
def test_a_songs_pattern_is_named_after_the_song():
    """`PTDR001` is minted per GENRE from the library's registry; a song's pattern belongs to one song, so it
    is `PT02 DR`. Both shapes stay — the library still has its own patterns."""
    root = tempfile.mkdtemp()
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 4) == \
        ["PT02 DR", "PT02 DR2", "PT02 DR3", "PT02 DR4"]
    assert L.next_song_ids(root, "ZZ01", "ZZ01", "BS", 1) == ["ZZ01 BS"]


def test_song_ids_skip_what_is_already_there(tmp_path):
    folder = tmp_path / "Songs" / "PT02 Fractal Dawn"
    folder.mkdir(parents=True)
    (folder / "PT02 DR.pmpat").write_text("{}", encoding="utf-8")
    (folder / "PT02 DR3.pmpat").write_text("{}", encoding="utf-8")
    got = L.next_song_ids(str(tmp_path), "PT02", "PT02 Fractal Dawn", "DR", 3)
    assert got == ["PT02 DR2", "PT02 DR4", "PT02 DR5"]


def test_song_ids_count_the_songs_archive_too():
    """An archived revision still owns its name — handing it out again would make two patterns one ID."""
    root = tempfile.mkdtemp()
    arch = os.path.join(root, "Songs", "PT02 Fractal Dawn", "Archive")
    os.makedirs(arch)
    open(os.path.join(arch, "PT02 DR.pmpat"), "w").close()
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 1) == ["PT02 DR2"]


# ---------------------------------------------------------------- the request
SONG = {"id": "PT02", "label": "PT02 Fractal Dawn", "key": "F#", "scale": "minor", "bpm": "143"}


def test_a_request_for_a_song_names_the_song_and_its_folder():
    txt = request.build({"part": "Drums", "count": 4, "song": SONG,
                         "ids": ["PT02 DR", "PT02 DR2", "PT02 DR3", "PT02 DR4"]})
    assert txt.startswith("Studio Manager — 4 new drums patterns for PT02 Fractal Dawn")
    assert "Use IDs PT02 DR to PT02 DR4." in txt
    assert "Studio › Patterns › Songs › PT02 Fractal Dawn" in txt
    assert "feedback.json in that song's folder" in txt
    assert "for any song" not in txt


def test_a_request_for_a_song_carries_the_songs_key_and_tempo():
    """A pattern written in a key the song is not in is a misfit the card would then report, so the song's
    own key, scale and tempo are the defaults rather than something to retype."""
    txt = request.build({"part": "Bass", "count": 1, "song": SONG})
    assert "Key: F# minor — the song's own." in txt
    assert "Tempo: 143 BPM — the song's own." in txt


def test_what_is_typed_still_beats_the_songs_card():
    txt = request.build({"part": "Bass", "count": 1, "song": SONG, "key": "A", "scale": "dorian", "bpm": "120"})
    assert "Key: A dorian." in txt and "Tempo: 120 BPM." in txt
    assert "the song's own" not in txt


def test_a_sketch_says_its_id_will_change():
    """So the patterns are written for the song as it is, and nothing is held back waiting for a real name."""
    txt = request.build({"part": "Drums", "count": 2, "song": {"id": "ZZ01", "label": "ZZ01", "sketch": True}})
    assert "for ZZ01" in txt
    assert "its ID changes when it becomes a real song" in txt


def test_a_request_with_no_song_is_the_library_request_it_always_was():
    txt = request.build({"part": "Drums", "count": 3, "genre": "Psy Chill"})
    assert "for any song" in txt
    assert "Studio › Patterns › AI › Claude › Psy › Chill › Drums" in txt
    assert "Songs ›" not in txt


def test_one_pattern_is_not_each_on_its_own():
    assert request.build({"part": "Drums", "count": 1, "song": SONG}).splitlines()[0].endswith("Fractal Dawn.")
    assert ", each on its own" in request.build({"part": "Drums", "count": 2, "song": SONG}).splitlines()[0]


# ---------------------------------------------------------------- variations (1.52)
def test_a_section_is_the_apps_own_word():
    """Nigel, 12 Dec 2026: *variations on that pattern for scenes like intro, break, rise, chorus, verse*,
    then *use section*. A song card already carries `section_names` and an `arrangement`, and a `.pmset`
    numbered its own sections, so there is no second word for this. `Pattern.section` held a SET's section
    id and sets were retired in 1.50, which is what made the field free."""
    from sm.patterns import model as m
    assert m.SECTIONS[0] == "Intro" and m.SECTIONS[-1] == "Outro"
    for want in ("Intro", "Verse", "Rise", "Chorus", "Break"):
        assert want in m.SECTIONS, "the five he named are all there"


def test_a_variation_carries_its_section_in_the_file_and_the_name():
    """The NAME matters as much as the field: the Deluge's own file list is where he picks a pattern, and
    nothing there opens a `.pmpat` to tell him which of four drum patterns is the break."""
    from sm.patterns import model as m
    d = {"format": m.PATTERN_FORMAT, "schema": 1, "id": "PT02 DR Break", "name": "Break", "part": "drums",
         "kind": "kit", "bars": 1, "genre": "psytrance", "layout": "DRUMS-3", "section": "Break",
         "from": "PT02 DR", "notes": [[0, 6, "kick", 100, 100, None, "fill"]]}
    p = m.pattern_from_dict(d)
    assert p.section == "Break" and p.origin == "PT02 DR"
    assert m.pattern_to_dict(p)["section"] == "Break"


def test_a_sections_id_is_the_pattern_plus_the_section():
    root = tempfile.mkdtemp()
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 1, "Intro") == ["PT02 DR Intro"]
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 2, "Break") == \
        ["PT02 DR Break", "PT02 DR Break2"]
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 1) == ["PT02 DR"], "no section, no suffix"


def test_a_variation_request_names_the_parent_and_every_section():
    txt = request.build({"vary": "PT02 DR", "sections": ["Intro", "Break", "Rise"], "song": SONG,
                         "ids": ["PT02 DR Intro", "PT02 DR Break", "PT02 DR Rise"]})
    assert txt.startswith("Studio Manager — variations of PT02 DR for PT02 Fractal Dawn.")
    assert "Intro, Break, Rise" in txt
    assert "Use IDs PT02 DR Intro, PT02 DR Break, PT02 DR Rise." in txt
    assert '"from" to PT02 DR' in txt
    assert "Keep what makes it that pattern" in txt
    assert "Studio › Patterns › Songs › PT02 Fractal Dawn" in txt


def test_a_variation_is_not_a_revision():
    """A revision REPLACES a pattern and keeps its ID, with the old one going to Archive. A variation is a
    new pattern that keeps the one he liked. Two different things, so the request says two different
    things and they never share a shape."""
    vary = request.build({"vary": "PT02 DR", "sections": ["Break"], "song": SONG})
    rev = request.build({"revise": "PT02 DR", "revise_what": "fewer hats"})
    assert "Keep its ID" in rev and "Keep its ID" not in vary
    assert "variations of" in vary and "variations of" not in rev


def test_what_to_change_is_carried_into_a_variation():
    txt = request.build({"vary": "PT02 DR", "sections": ["Break"], "song": SONG,
                         "vary_what": "the break should drop the kick entirely"})
    assert "What to change: the break should drop the kick entirely" in txt


def test_a_variation_belongs_to_its_parents_song(qapp):
    """The IDs are minted inside the song's folder and the files are saved there, so the picker following
    whatever was last selected would put a variation in another song's folder under its name."""
    from sm.patterns.ui.dialogs import RequestDialog
    from sm.patterns import model as m
    root = tempfile.mkdtemp()
    facts = {"PT02": {"id": "PT02", "label": "PT02 Fractal Dawn"}, "WE01": {"id": "WE01", "label": "WE01"}}
    pats = [m.Pattern(pid="PT02 DR", name="Drums", kind="kit", bars=4, notes=[], part="drums", song="PT02")]
    d = RequestDialog(None, pats, next_ids=lambda c, n: [],
                      songs=[("PT02", "PT02 Fractal Dawn"), ("WE01", "WE01")],
                      song_facts=lambda s: facts.get(s, {}),
                      song_ids=lambda sid, lab, code, n, sec="": L.next_song_ids(root, sid, lab, code, n, sec),
                      song="WE01")                       # opened on the WRONG song
    assert d.song.currentData() == "WE01"
    d.kind.setCurrentIndex(1)                            # "Variations of PT02 DR"
    d.secs[0].setChecked(True)
    assert d.song.currentData() == "PT02", "the variation follows its parent"
    assert d.fields()["ids"] == ["PT02 DR Intro"]
    assert d.fields()["vary"] == "PT02 DR"


FACTS = {"PT02": {"id": "PT02", "label": "PT02 Fractal Dawn", "genre": "Psy Trance", "key": "F#",
                  "scale": "minor", "bpm": "143"}}


def _dialog(**kw):
    from sm.patterns.ui.dialogs import RequestDialog
    from sm.patterns import model as m
    root = tempfile.mkdtemp()
    pats = [m.Pattern(pid="PT02 DR", name="Drums", kind="kit", bars=4, notes=[], part="drums", song="PT02")]
    return RequestDialog(None, pats, next_ids=lambda c, n: [f"{c}{i:03d}" for i in range(1, n + 1)],
                         songs=[("PT02", "PT02 Fractal Dawn")], song_facts=lambda s: FACTS.get(s, {}),
                         song_ids=lambda sid, lab, code, n, sec="": L.next_song_ids(root, sid, lab, code, n, sec),
                         genre="Psy Chill", **kw)


def test_a_song_fills_in_its_genre_tempo_key_and_scale_and_locks_them(qapp):
    """1.59, Nigel: *The genre, bpm, and key should inherit from the song*. Greyed out was not enough -
    the fields went on showing whatever they had opened on, so the dialog said one thing and the request
    another."""
    d = _dialog(song="PT02")
    assert d.genre.currentText() == "Psy Trance" and d.key.currentText() == "F#"
    assert d.scale.currentData() == "minor" and d.bpm.text() == "143"
    assert not any(w.isEnabled() for w in (d.genre, d.key, d.scale, d.bpm))
    txt = d.out.toPlainText()
    assert "Tempo: 143 BPM — the song's own." in txt
    # and no song puts back what a library request had
    d.song.setCurrentIndex(0)
    assert d.genre.currentText() == "Psy Chill" and d.bpm.text() == "" and d.genre.isEnabled()


def test_there_is_no_count_the_sections_are_the_patterns(qapp):
    """*Number of versions can be removed because that will come from what is selected in sections.*"""
    d = _dialog(song="PT02")
    assert not hasattr(d, "count")
    assert d.secs_row.isEnabled(), "new patterns pick their sections"
    assert d.sections() == ["Chorus"], "the Chorus is ticked by default: it is the main pattern"
    assert d.fields()["ids"] == ["PT02 DR Chorus"]
    for b in d.secs:
        if b.text() in ("Intro", "Break"):
            b.setChecked(True)
    assert d.sections() == ["Chorus", "Intro", "Break"], "the main pattern first"
    assert d.fields()["ids"] == ["PT02 DR Chorus", "PT02 DR Intro", "PT02 DR Break"]
    txt = d.out.toPlainText()
    assert txt.splitlines()[0] == "Studio Manager — 3 new drums patterns for PT02 Fractal Dawn."
    assert "Write the Chorus first: it is the main pattern. Then one variation of it for each of: Intro, Break." \
        in txt
    assert 'Set "from" to PT02 DR Chorus in each variation.' in txt
    assert "Chorus — PT02 DR Chorus; Intro — PT02 DR Intro; Break — PT02 DR Break" in txt


def test_without_the_chorus_each_section_is_its_own_pattern(qapp):
    d = _dialog(song="PT02")
    for b in d.secs:
        b.setChecked(b.text() in ("Intro", "Outro"))
    txt = d.out.toPlainText()
    assert "One pattern for each of these sections, each on its own: Intro, Outro." in txt
    assert '"from"' not in txt


def test_variations_start_with_no_section_ticked(qapp):
    """A variation is usually OF the chorus, so the Chorus default is for new patterns only - and it comes
    back when the request goes back to new patterns."""
    d = _dialog(song="PT02")
    d.kind.setCurrentIndex(1)
    assert d.sections() == [] and d.secs_row.isEnabled()
    assert d.ids_lbl.text() == "tick the sections you want"
    d.kind.setCurrentIndex(0)
    assert d.sections() == ["Chorus"]


def test_a_library_request_asks_for_one_per_section(qapp):
    d = _dialog()
    for b in d.secs:
        b.setChecked(b.text() in ("Chorus", "Break"))
    assert d.fields()["ids"] == ["PCDR001", "PCDR002"]
    assert d.genre.isEnabled() and d.bpm.isEnabled()


def test_no_request_says_drums_2(qapp):
    """Nigel, 12 Dec 2026: *Make sure that no drums2 wording is in the request*."""
    d = _dialog(song="PT02")
    seen = []
    for k in range(d.kind.count()):
        d.kind.setCurrentIndex(k)
        for part in request.PARTS:
            d.part.setCurrentText(part)
            seen.append(d.out.toPlainText())
    d.song.setCurrentIndex(0)
    d.kind.setCurrentIndex(0)
    for part in request.PARTS:
        d.part.setCurrentText(part)
        seen.append(d.out.toPlainText())
    assert seen and not any("DRUMS-2" in t.upper().replace(" ", "-") or "DRUMS2" in t.upper() for t in seen)
    assert any('"layout": "DRUMS-3"' in t for t in seen)


