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


# ---------------------------------------------------------------- sections, one per part (1.52, 1.61)
def test_a_section_is_the_apps_own_word():
    """Nigel, 12 Dec 2026: *variations on that pattern for scenes like intro, break, rise, chorus, verse*,
    then *use section*. A song card already carries `section_names` and an `arrangement`, and a `.pmset`
    numbered its own sections, so there is no second word for this. `Pattern.section` held a SET's section
    id and sets were retired in 1.50, which is what made the field free."""
    from sm.patterns import model as m
    assert m.SECTIONS[0] == "Intro" and m.SECTIONS[-1] == "Outro"
    for want in ("Intro", "Verse", "Rise", "Chorus", "Break"):
        assert want in m.SECTIONS, "the five he named are all there"


def test_a_section_is_carried_in_the_file():
    """The NAME matters as much as the field: the Deluge's own file list is where he picks a pattern, and
    nothing there opens a `.pmpat` to tell him which of four drum patterns is the break."""
    from sm.patterns import model as m
    d = {"format": m.PATTERN_FORMAT, "schema": 1, "id": "PT02 DR Break", "name": "Break", "part": "drums",
         "kind": "kit", "bars": 1, "genre": "psytrance", "layout": "DRUMS-3", "section": "Break",
         "from": "PT02 DR", "notes": [[0, 6, "kick", 100, 100, None, "fill"]]}
    p = m.pattern_from_dict(d)
    assert p.section == "Break" and p.origin == "PT02 DR"
    assert m.pattern_to_dict(p)["section"] == "Break"
def test_a_sections_id_has_no_letter():
    """1.61, Nigel: *I just want the request to nail a section ... So no more A, B, C*."""
    root = tempfile.mkdtemp()
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 1, "Intro") == ["PT02 DR Intro"]
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 1, "Break") == ["PT02 DR Break"]
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 1) == ["PT02 DR"], "no section, no suffix"


def test_a_sections_id_is_the_same_whether_or_not_it_exists(tmp_path):
    """A section has ONE pattern per part, so its ID never moves on: whether New may use it is
    `section_exists`'s question, not the ID's."""
    folder = tmp_path / "Songs" / "PT02 Fractal Dawn"
    (folder / "Archive").mkdir(parents=True)
    (folder / "PT02 DR Intro.pmpat").write_text("{}", encoding="utf-8")
    (folder / "Archive" / "PT02 DR Fill.pmpat").write_text("{}", encoding="utf-8")
    assert L.next_song_ids(str(tmp_path), "PT02", "PT02 Fractal Dawn", "DR", 1, "Intro") == ["PT02 DR Intro"]
    assert L.section_exists(str(tmp_path), "PT02", "PT02 Fractal Dawn", "PT02 DR Intro")
    assert not L.section_exists(str(tmp_path), "PT02", "PT02 Fractal Dawn", "PT02 BS Intro"), "another part"
    assert not L.section_exists(str(tmp_path), "PT02", "PT02 Fractal Dawn", "PT02 DR Fill"), \
        "an old revision in Archive is not a section the song has"


def test_section_of_reads_the_id_and_plain_section_drops_a_160_letter():
    assert L.section_of("IM02 DR Intro", "IM02") == "Intro"
    assert L.section_of("IM02 DR Intro A", "IM02") == "Intro A"
    assert L.section_of("IM02 DR", "IM02") == ""
    assert L.section_of("PCDR001") == ""
    assert L.plain_section("Intro A") == "Intro" and L.plain_section("Chorus AB") == "Chorus"
    assert L.plain_section("Intro") == "Intro"
    assert L.plain_section("Groove A") == "Groove A", "a section of his own was never lettered by the app"


def test_a_label_does_not_say_the_section_twice():
    """*The section names are duplicated, such as intro intro*: the label was ID + name, and a song
    pattern's ID already ends in the section its name is."""
    from sm.patterns import model as m
    assert m.Pattern(pid="IM02 DR Intro", name="Intro", kind="kit", bars=4, notes=[]).label == "IM02 DR Intro"
    assert m.Pattern(pid="PCDR001", name="Velvet Drop", kind="kit", bars=4, notes=[]).label == \
        "PCDR001 Velvet Drop"


def test_a_new_request_is_one_part_of_one_section():
    txt = request.build({"mode": "new", "part": "Drums", "sections": ["Intro"], "song": SONG,
                         "ids": ["PT02 DR Intro"]})
    assert txt.startswith("Studio Manager — a new drums pattern for the Intro section of PT02 Fractal Dawn.")
    assert "Section: Intro — ID PT02 DR Intro." in txt
    assert 'Set "section" and "name" to "Intro".' in txt
    assert "not a variation" in txt and "Chorus" not in txt


def test_a_replace_request_keeps_the_id_and_the_section_and_keeps_no_copy():
    """Nigel's choice, 13 Dec 2026: same ID, the old one deleted - not archived."""
    txt = request.build({"mode": "replace", "replace": "PT02 DR Intro", "replace_section": "Intro",
                         "replace_what": "no rise at the end", "part": "Drums", "song": SONG})
    assert txt.startswith("Studio Manager — replace PT02 DR Intro for PT02 Fractal Dawn.")
    assert "for the Intro section, with the same ID, PT02 DR Intro." in txt
    assert "don't keep the old one" in txt and "Archive copy" in txt
    assert "What to change: no rise at the end" in txt
    assert "Studio › Patterns › Songs › PT02 Fractal Dawn" in txt


def test_the_also_suits_ticks_are_gone(qapp):
    """*I don't know what the MPC checkbox does.* DRUMS-3 is the MPC's own pad layout, so the tick asked
    nothing; it is gone from the dialog and the request."""
    d = _dialog(song="PT02")
    assert not hasattr(d, "stds")
    assert "standards" not in d.fields()
    assert '"standards"' not in request.build({"mode": "new", "part": "Drums", "sections": ["Intro"],
                                               "standards": ["MPC"], "song": SONG})


FACTS = {"PT02": {"id": "PT02", "label": "PT02 Fractal Dawn", "genre": "Psy Trance", "key": "F#",
                  "scale": "minor", "bpm": "143"}}


def _pats(**data):
    from sm.patterns import model as m
    return [m.Pattern(pid="PT02 DR Intro", name="Intro", kind="kit", bars=2, notes=[], part="drums",
                      song="PT02", section="Intro", data=dict(data)),
            m.Pattern(pid="PT02 BS Chorus", name="Chorus", kind="melodic", bars=8, notes=[], part="bass",
                      song="PT02", section="Chorus"),
            m.Pattern(pid="WE01 DR Fill", name="Fill", kind="kit", bars=4, notes=[], part="drums",
                      song="WE01", section="Fill")]


def _dialog(pats=None, root=None, **kw):
    from sm.patterns.ui.dialogs import RequestDialog
    root = root or tempfile.mkdtemp()
    return RequestDialog(None, _pats() if pats is None else pats,
                         next_ids=lambda c, n: [f"{c}{i:03d}" for i in range(1, n + 1)],
                         songs=[("PT02", "PT02 Fractal Dawn"), ("WE01", "WE01")],
                         song_facts=lambda s: FACTS.get(s, {"id": s, "label": s}),
                         song_ids=lambda sid, lab, code, n, sec="": L.next_song_ids(root, sid, lab, code, n, sec),
                         exists=lambda sid, lab, pid: L.section_exists(root, sid, lab, pid),
                         genre="Psy Chill", **kw)


def _pick(d, section):
    d.sec.setCurrentIndex(d.sec.findData(section))


def test_a_song_fills_in_its_genre_tempo_key_and_scale_and_locks_them(qapp):
    """1.59, Nigel: *The genre, bpm, and key should inherit from the song*."""
    d = _dialog(song="PT02")
    assert d.genre.currentText() == "Psy Trance" and d.key.currentText() == "F#"
    assert d.scale.currentData() == "minor" and d.bpm.text() == "143"
    assert not any(w.isEnabled() for w in (d.genre, d.key, d.scale, d.bpm))
    _pick(d, "Intro")
    assert "Tempo: 143 BPM — the song's own." in d.out.toPlainText()
    d.song.setCurrentIndex(0)
    assert d.genre.currentText() == "Psy Chill" and d.bpm.text() == "" and d.genre.isEnabled()


def test_the_request_type_is_new_or_replace(qapp):
    """1.61, Nigel: *I think there still should be a new or replace choice just to make sure I don't do
    something stupid*."""
    d = _dialog(song="PT02")
    assert [d.kind.itemData(i) for i in range(d.kind.count())] == ["new", "replace"]


def test_one_section_is_picked_and_nothing_to_start_with(qapp):
    """*I can only request one part at a time*: a section is a single choice, not ticks, and a song
    request with none chosen cannot be copied."""
    d = _dialog(song="PT02")
    assert d.sections() == [] and d.sec.currentIndex() == 0
    assert not d.copy_btn.isEnabled() and d.out.toPlainText() == ""
    _pick(d, "Break")
    assert d.fields()["ids"] == ["PT02 DR Break"] and d.fields()["sections"] == ["Break"]
    assert d.copy_btn.isEnabled() and "Chorus" not in d.out.toPlainText()


def test_new_refuses_a_section_the_song_already_has(qapp, tmp_path):
    """The point of keeping New: asking for a new Intro when there is one would write over it."""
    folder = tmp_path / "Songs" / "PT02 Fractal Dawn"
    folder.mkdir(parents=True)
    (folder / "PT02 DR Intro.pmpat").write_text("{}", encoding="utf-8")
    d = _dialog(song="PT02", root=str(tmp_path))
    _pick(d, "Intro")
    assert not d.copy_btn.isEnabled() and "already in this song" in d.ids_lbl.text()
    assert "Replace a pattern" in d.ids_lbl.text()
    d.part.setCurrentText("Bass")
    assert d.copy_btn.isEnabled(), "the Intro's bass is a part it has not got yet"
    assert d.fields()["ids"] == ["PT02 BS Intro"]


def test_replace_lists_the_songs_patterns_and_fills_in_from_the_one_picked(qapp):
    d = _dialog(song="PT02")
    d.kind.setCurrentIndex(1)
    assert [d.pick.itemData(i) for i in range(d.pick.count())] == ["PT02 BS Chorus", "PT02 DR Intro"]
    d.pick.setCurrentIndex(d.pick.findData("PT02 DR Intro"))
    assert d.part.currentText() == "Drums" and d.bars.currentText() == "2 bars"
    assert d.sec.currentData() == "Intro"
    assert not d.part.isEnabled() and not d.secs_row.isEnabled()
    f = d.fields()
    assert f["replace"] == "PT02 DR Intro" and f["replace_section"] == "Intro" and f["ids"] == ["PT02 DR Intro"]
    d.pick.setCurrentIndex(d.pick.findData("PT02 BS Chorus"))
    assert d.part.currentText() == "Bass" and d.bars.currentText() == "8 bars"
    d.song.setCurrentIndex(d.song.findData("WE01"))
    assert [d.pick.itemData(i) for i in range(d.pick.count())] == ["WE01 DR Fill"], "the song decides the list"


def test_replace_warns_about_changes_made_on_the_deluge(qapp):
    """1.61, Nigel: *the app should warn me* before a request writes over edits made on the Deluge."""
    said = {"PT02 DR Intro": "PT02 DR Intro holds changes you made on the Deluge, taken in 2026-12-13 20:00"}
    d = _dialog(song="PT02", deluge_edits=lambda pid: said.get(pid, ""))
    d.kind.setCurrentIndex(1)
    d.pick.setCurrentIndex(d.pick.findData("PT02 DR Intro"))
    assert "changes you made on the Deluge" in d.ids_lbl.text()
    d.pick.setCurrentIndex(d.pick.findData("PT02 BS Chorus"))
    assert "Deluge" not in d.ids_lbl.text()


def test_the_patterns_window_finds_deluge_edits_both_ways(qapp):
    """Taken in (the take-back's `from_deluge`) and still on the card (a clip "closest to" the pattern)."""
    from sm.patterns.ui.main_window import MainWindow as W

    class Card:
        sid = "PT02"
        def patterns(self):
            return [{"id": "", "clip": {"n": 1}, "near": {"id": "PT02 BS Chorus", "score": 0.9}}]

    class Hooks:
        def song_cards(self):
            return [Card()]

    class Lib:
        copies = _pats(from_deluge="2026-12-13 20:00")

    fake = type("F", (), {})()
    fake.lib, fake.hooks = Lib(), Hooks()
    assert "taken in 2026-12-13 20:00" in W._deluge_edits(fake, "PT02 DR Intro")
    assert "hasn't been taken in yet" in W._deluge_edits(fake, "PT02 BS Chorus")
    assert W._deluge_edits(fake, "WE01 DR Fill") == ""


def test_replace_with_claude_opens_on_that_pattern_and_its_song(qapp):
    d = _dialog(song="PT02", revise="WE01 DR Fill")
    assert d.mode() == "replace" and d.song.currentData() == "WE01"
    assert d.fields()["replace"] == "WE01 DR Fill"


def test_back_to_new_gives_back_the_part_and_clears_the_section(qapp):
    d = _dialog(song="PT02")
    d.kind.setCurrentIndex(1)
    d.pick.setCurrentIndex(d.pick.findData("PT02 BS Chorus"))
    d.kind.setCurrentIndex(0)
    assert d.part.currentText() == "Drums" and d.sections() == [] and d.part.isEnabled()


def test_replace_with_nothing_to_replace_says_so(qapp):
    d = _dialog(pats=[], song="PT02")
    d.kind.setCurrentIndex(1)
    assert "no patterns to replace" in d.ids_lbl.text() and not d.copy_btn.isEnabled()


def test_a_library_request_is_one_pattern(qapp):
    d = _dialog()
    _pick(d, "Break")
    assert d.fields()["ids"] == ["PCDR001"]
    assert d.genre.isEnabled() and d.bpm.isEnabled()


def test_no_request_says_drums_2(qapp):
    """Nigel, 12 Dec 2026: *Make sure that no drums2 wording is in the request*."""
    d = _dialog(song="PT02")
    _pick(d, "Intro")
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
