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

from sm import genres
from sm.patterns import library as L
from sm.patterns import request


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
