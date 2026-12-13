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


# ---------------------------------------------------------------- sections and letters (1.52, 1.60)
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


def test_a_sections_id_carries_a_letter_from_the_first():
    """1.60, Nigel: *The first request should assume that duplicates will come so always start with Intro A*."""
    root = tempfile.mkdtemp()
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 1, "Intro") == ["PT02 DR Intro A"]
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 2, "Break") == \
        ["PT02 DR Break A", "PT02 DR Break B"]
    assert L.next_song_ids(root, "PT02", "PT02 Fractal Dawn", "DR", 1) == ["PT02 DR"], "no section, no suffix"


def test_the_next_request_for_a_section_takes_the_next_letter(tmp_path):
    folder = tmp_path / "Songs" / "PT02 Fractal Dawn"
    folder.mkdir(parents=True)
    (folder / "PT02 DR Intro A.pmpat").write_text("{}", encoding="utf-8")
    assert L.next_song_ids(str(tmp_path), "PT02", "PT02 Fractal Dawn", "DR", 1, "Intro") == ["PT02 DR Intro B"]
    assert L.next_song_ids(str(tmp_path), "PT02", "PT02 Fractal Dawn", "DR", 1, "Fill") == ["PT02 DR Fill A"]


def test_a_deleted_patterns_letter_is_used_again(tmp_path):
    """*If a pattern is deleted, for example Main A, then reuse the name Main A, don't create a new one.* A
    delete moves the file to the library's trash, so the folder no longer holds it; Archive holds revisions
    under their own names and is not a claim on a letter."""
    folder = tmp_path / "Songs" / "PT02 Fractal Dawn"
    (folder / "Archive").mkdir(parents=True)
    (folder / "PT02 DR Intro B.pmpat").write_text("{}", encoding="utf-8")
    (folder / "Archive" / "PT02 DR Intro A.pmpat").write_text("{}", encoding="utf-8")
    assert L.next_song_ids(str(tmp_path), "PT02", "PT02 Fractal Dawn", "DR", 2, "Intro") == \
        ["PT02 DR Intro A", "PT02 DR Intro C"]


def test_letters_count_like_spreadsheet_columns():
    assert [L.letters(k) for k in (1, 2, 26, 27, 28, 52, 53)] == ["A", "B", "Z", "AA", "AB", "AZ", "BA"]


def test_section_of_reads_the_id():
    assert L.section_of("IM02 DR Intro A", "IM02") == "Intro A"
    assert L.section_of("IM02 DR", "IM02") == ""
    assert L.section_of("PCDR001") == ""


def test_a_label_does_not_say_the_section_twice():
    """*The section names are duplicated, such as intro intro*: the label was ID + name, and a song
    pattern's ID already ends in the section its name is."""
    from sm.patterns import model as m
    p = m.Pattern(pid="IM02 DR Intro A", name="Intro A", kind="kit", bars=4, notes=[])
    assert p.label == "IM02 DR Intro A"
    assert m.Pattern(pid="IM02 DR Intro", name="Intro", kind="kit", bars=4, notes=[]).label == "IM02 DR Intro"
    assert m.Pattern(pid="PCDR001", name="Velvet Drop", kind="kit", bars=4, notes=[]).label == \
        "PCDR001 Velvet Drop"


def test_a_new_request_names_each_section_and_asks_for_no_variation():
    txt = request.build({"mode": "new", "part": "Drums", "sections": ["Intro A"], "song": SONG,
                         "ids": ["PT02 DR Intro A"]})
    assert txt.startswith("Studio Manager — 1 new drums pattern for PT02 Fractal Dawn.")
    assert "Section: Intro A — ID PT02 DR Intro A." in txt
    assert 'Set "section" and "name" to "Intro A".' in txt
    assert "not a variation" in txt and "Chorus" not in txt
    many = request.build({"mode": "new", "part": "Drums", "sections": ["Intro A", "Fill B"], "song": SONG,
                          "ids": ["PT02 DR Intro A", "PT02 DR Fill B"]})
    assert "One for each of these sections: Intro A — PT02 DR Intro A; Fill B — PT02 DR Fill B." in many
    assert "variation of it" not in many and "first: it is the main pattern" not in many


def test_a_replace_request_keeps_the_id_and_the_section_and_keeps_no_copy():
    """Nigel's choice, 13 Dec 2026: same ID, the old one deleted - not archived."""
    txt = request.build({"mode": "replace", "replace": "PT02 DR Intro A", "replace_section": "Intro A",
                         "replace_what": "no rise at the end", "part": "Drums", "song": SONG})
    assert txt.startswith("Studio Manager — replace PT02 DR Intro A for PT02 Fractal Dawn.")
    assert "for the Intro A section, with the same ID, PT02 DR Intro A." in txt
    assert "don't keep the old one" in txt and "Archive copy" in txt
    assert "What to change: no rise at the end" in txt
    assert "Studio › Patterns › Songs › PT02 Fractal Dawn" in txt


def test_the_also_suits_ticks_are_gone(qapp):
    """*I don't know what the MPC checkbox does.* DRUMS-3 is the MPC's own pad layout, so the tick asked
    nothing; it is gone from the dialog and the request."""
    d = _dialog(song="PT02")
    assert not hasattr(d, "stds")
    assert "standards" not in d.fields()
    assert '"standards"' not in request.build({"mode": "new", "part": "Drums", "sections": ["Intro A"],
                                               "standards": ["MPC"], "song": SONG})


FACTS = {"PT02": {"id": "PT02", "label": "PT02 Fractal Dawn", "genre": "Psy Trance", "key": "F#",
                  "scale": "minor", "bpm": "143"}}


def _pats():
    from sm.patterns import model as m
    return [m.Pattern(pid="PT02 DR Intro A", name="Intro A", kind="kit", bars=2, notes=[], part="drums",
                      song="PT02", section="Intro A"),
            m.Pattern(pid="PT02 BS Chorus A", name="Chorus A", kind="melodic", bars=8, notes=[], part="bass",
                      song="PT02", section="Chorus A"),
            m.Pattern(pid="WE01 DR Fill A", name="Fill A", kind="kit", bars=4, notes=[], part="drums",
                      song="WE01", section="Fill A")]


def _dialog(pats=None, root=None, **kw):
    from sm.patterns.ui.dialogs import RequestDialog
    root = root or tempfile.mkdtemp()
    return RequestDialog(None, _pats() if pats is None else pats,
                         next_ids=lambda c, n: [f"{c}{i:03d}" for i in range(1, n + 1)],
                         songs=[("PT02", "PT02 Fractal Dawn"), ("WE01", "WE01")],
                         song_facts=lambda s: FACTS.get(s, {"id": s, "label": s}),
                         song_ids=lambda sid, lab, code, n, sec="": L.next_song_ids(root, sid, lab, code, n, sec),
                         genre="Psy Chill", **kw)


def test_a_song_fills_in_its_genre_tempo_key_and_scale_and_locks_them(qapp):
    """1.59, Nigel: *The genre, bpm, and key should inherit from the song*."""
    d = _dialog(song="PT02")
    assert d.genre.currentText() == "Psy Trance" and d.key.currentText() == "F#"
    assert d.scale.currentData() == "minor" and d.bpm.text() == "143"
    assert not any(w.isEnabled() for w in (d.genre, d.key, d.scale, d.bpm))
    d.secs[0].setChecked(True)
    assert "Tempo: 143 BPM — the song's own." in d.out.toPlainText()
    d.song.setCurrentIndex(0)
    assert d.genre.currentText() == "Psy Chill" and d.bpm.text() == "" and d.genre.isEnabled()


def test_the_request_type_is_new_or_replace(qapp):
    d = _dialog(song="PT02")
    assert [d.kind.itemData(i) for i in range(d.kind.count())] == ["new", "replace"]


def test_nothing_is_ticked_to_start_and_a_song_request_needs_a_section(qapp):
    """1.59 ticked the Chorus, so ticking Intro asked for a Chorus too (*When I request a new pattern for
    another part other than chorus it duplicates the chorus*), and with nothing ticked the ID named no
    section (*The first request doesn't name the section*)."""
    d = _dialog(song="PT02")
    assert d.sections() == []
    assert not d.copy_btn.isEnabled() and d.out.toPlainText() == ""
    for b in d.secs:
        b.setChecked(b.text() == "Intro")
    assert d.fields()["ids"] == ["PT02 DR Intro A"] and d.fields()["sections"] == ["Intro A"]
    txt = d.out.toPlainText()
    assert "Chorus" not in txt and d.copy_btn.isEnabled()


def test_each_ticked_section_is_its_own_pattern_in_song_order(qapp, tmp_path):
    folder = tmp_path / "Songs" / "PT02 Fractal Dawn"
    folder.mkdir(parents=True)
    (folder / "PT02 DR Intro A.pmpat").write_text("{}", encoding="utf-8")
    d = _dialog(song="PT02", root=str(tmp_path))
    for b in d.secs:
        b.setChecked(b.text() in ("Fill", "Intro", "Chorus"))
    assert d.sections() == ["Intro", "Chorus", "Fill"]
    assert d.fields()["ids"] == ["PT02 DR Intro B", "PT02 DR Chorus A", "PT02 DR Fill A"]
    txt = d.out.toPlainText()
    assert txt.splitlines()[0] == "Studio Manager — 3 new drums patterns for PT02 Fractal Dawn, each on its own."
    assert '"from"' in txt and "leave \"from\" empty" in txt


def test_replace_lists_the_songs_patterns_and_fills_in_from_the_one_picked(qapp):
    d = _dialog(song="PT02")
    d.kind.setCurrentIndex(1)
    assert [d.pick.itemData(i) for i in range(d.pick.count())] == ["PT02 BS Chorus A", "PT02 DR Intro A"]
    d.pick.setCurrentIndex(d.pick.findData("PT02 DR Intro A"))
    assert d.part.currentText() == "Drums" and d.bars.currentText() == "2 bars"
    assert [b.text() for b in d.secs if b.isChecked()] == ["Intro"]
    assert not d.part.isEnabled() and not d.secs_row.isEnabled()
    f = d.fields()
    assert f["replace"] == "PT02 DR Intro A" and f["replace_section"] == "Intro A" and f["ids"] == ["PT02 DR Intro A"]
    d.pick.setCurrentIndex(d.pick.findData("PT02 BS Chorus A"))
    assert d.part.currentText() == "Bass" and d.bars.currentText() == "8 bars"
    d.song.setCurrentIndex(d.song.findData("WE01"))
    assert [d.pick.itemData(i) for i in range(d.pick.count())] == ["WE01 DR Fill A"], "the song decides the list"


def test_replace_with_claude_opens_on_that_pattern_and_its_song(qapp):
    d = _dialog(song="PT02", revise="WE01 DR Fill A")
    assert d.mode() == "replace" and d.song.currentData() == "WE01"
    assert d.fields()["replace"] == "WE01 DR Fill A"


def test_back_to_new_gives_back_the_part_and_unticks(qapp):
    d = _dialog(song="PT02")
    d.kind.setCurrentIndex(1)
    d.pick.setCurrentIndex(d.pick.findData("PT02 BS Chorus A"))
    d.kind.setCurrentIndex(0)
    assert d.part.currentText() == "Drums" and d.sections() == [] and d.part.isEnabled()


def test_replace_with_nothing_to_replace_says_so(qapp):
    d = _dialog(pats=[], song="PT02")
    d.kind.setCurrentIndex(1)
    assert "no patterns to replace" in d.ids_lbl.text() and not d.copy_btn.isEnabled()


def test_a_library_request_asks_for_one_per_section(qapp):
    d = _dialog()
    for b in d.secs:
        b.setChecked(b.text() in ("Chorus", "Break"))
    assert d.fields()["ids"] == ["PCDR001", "PCDR002"]
    assert d.genre.isEnabled() and d.bpm.isEnabled()


def test_no_request_says_drums_2(qapp):
    """Nigel, 12 Dec 2026: *Make sure that no drums2 wording is in the request*."""
    d = _dialog(song="PT02")
    d.secs[0].setChecked(True)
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


