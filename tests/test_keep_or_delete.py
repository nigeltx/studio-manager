"""The keep-or-delete cycle (1.53).

Nigel, 12 Dec 2026: *My workflow would be to request a pattern for a song, save it to the deluge, try it out,
then either keep it or delete it*, *The create pattern, listen, and assess cycle should be a natural workflow
within the app so i can also give feedback such as: too busy, not enough percussion, etc.* and *No not listen
in the app, i would first copy it to the deluge to audition.*

So the app's share of the cycle is the two ends of it: put the pattern where he can audition it, and take the
verdict and his words afterwards — and then hand both to the next request.

**1.51 and 1.52 left a dangling promise.** Both tell Claude to "read the feedback.json in that song's folder",
and nothing wrote one: `write_feedback` only ever wrote a genre-and-part folder and the window's
`_write_feedback` returned early for anything whose source was not "claude". `test_the_request_points_at_a_file
_that_now_exists` is the test for that.
"""
from __future__ import annotations

import json
import os

import pytest
from PySide6.QtWidgets import QApplication

from sm.patterns import library as L
from sm.patterns import model as m
from sm.patterns import request
from sm.patterns import search as srch
from sm.patterns.db import DB


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


SONG, LABEL = "PT02", "PT02 Fractal Dawn"


def _pmpat(folder, pid, name="Groove", section="", origin=""):
    d = {"format": m.PATTERN_FORMAT, "schema": 1, "id": pid, "name": name, "part": "drums", "kind": "kit",
         "bars": 1, "layout": "DRUMS-3", "song": SONG,
         "notes": [[0, 6, "kick", 100, 100, None, None]]}
    if section:
        d["section"] = section
    if origin:
        d["from"] = origin
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, pid + m.PATTERN_EXT)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return path


def _library(tmp_path, *pids):
    """A Patterns library with one song folder holding `pids`, scanned. -> (root, lib, db)"""
    root = str(tmp_path / "Patterns")
    folder = os.path.join(root, "Songs", LABEL)
    for pid in pids:
        _pmpat(folder, pid)
    db = DB(str(tmp_path / "library.db"))
    return root, L.scan(root, db), db


def _read(root):
    return L.read_song_feedback(L.song_feedback_path(root, SONG, LABEL))


# ---------------------------------------------------------------- the file 1.51 promised
def test_the_request_points_at_a_file_that_now_exists(tmp_path):
    """The whole of this release in one line: the request names `feedback.json` in the song's folder, so one
    has to be written there. Nothing did until 1.53."""
    root, lib, db = _library(tmp_path, "PT02 DR")
    path = L.write_song_feedback(lib, db, SONG, LABEL)
    assert os.path.basename(path) == "feedback.json"
    assert os.path.dirname(path) == os.path.join(root, "Songs", LABEL)
    assert "PT02 DR" in _read(root)["patterns"]


def test_the_song_folder_feedback_carries_his_own_words(tmp_path):
    root, lib, db = _library(tmp_path, "PT02 DR")
    db.set_meta("PT02 DR", rating=4, tags=["rolling"], notes="hats a touch busy")
    db.set_verdict("PT02 DR", SONG, "kept", "nice and sparse")
    L.write_song_feedback(lib, db, SONG, LABEL)
    e = _read(root)["patterns"]["PT02 DR"]
    assert e["rating"] == 4 and e["tags"] == ["rolling"] and e["notes"] == "hats a touch busy"
    assert e["verdict"] == "kept" and e["why"] == "nice and sparse" and e["decided"]


def test_a_section_and_a_parent_are_named_so_a_variation_can_be_told_apart(tmp_path):
    """Four drum patterns for one song are only distinguishable by their section and what they came from."""
    root = str(tmp_path / "Patterns")
    folder = os.path.join(root, "Songs", LABEL)
    _pmpat(folder, "PT02 DR")
    _pmpat(folder, "PT02 DR Break", "Break", section="Break", origin="PT02 DR")
    db = DB(str(tmp_path / "library.db"))
    lib = L.scan(root, db)
    L.write_song_feedback(lib, db, SONG, LABEL)
    e = _read(root)["patterns"]["PT02 DR Break"]
    assert e["section"] == "Break" and e["from"] == "PT02 DR"


# ---------------------------------------------------------------- what a delete must not take with it
def test_a_deleted_patterns_reason_outlives_the_pattern(tmp_path):
    """The point of the cycle. The file goes to the library's trash, which every scanner skips, so this entry
    is the ONLY record that "PT02 DR2 — hats too busy" ever happened — and it is worth more to the next
    request than any of the kept ones, because it is the mistake not to repeat."""
    root, lib, db = _library(tmp_path, "PT02 DR", "PT02 DR2")
    db.set_verdict("PT02 DR2", SONG, "gone", "hats too busy")
    L.write_song_feedback(lib, db, SONG, LABEL, going=["PT02 DR2"])   # written BEFORE the file moves
    os.remove(os.path.join(root, "Songs", LABEL, "PT02 DR2" + m.PATTERN_EXT))
    lib = L.scan(root, db)
    assert [p.pid for p in lib.copies] == ["PT02 DR"], "it really is out of the library"
    L.write_song_feedback(lib, db, SONG, LABEL)
    d = _read(root)
    assert "PT02 DR2" not in d["patterns"]
    assert d["gone"]["PT02 DR2"]["why"] == "hats too busy"


def test_forgetting_going_costs_a_duplicate_line_and_never_the_reason(tmp_path):
    """The fail-safe. A write that is not told a pattern is on its way out still files it under `gone`,
    because the alternative — dropping the verdict for any pattern whose file is there — would destroy the
    one record of why it went, silently, the first time a caller forgot."""
    root, lib, db = _library(tmp_path, "PT02 DR2")
    db.set_verdict("PT02 DR2", SONG, "gone", "hats too busy")
    L.write_song_feedback(lib, db, SONG, LABEL)            # no `going`
    assert _read(root)["gone"]["PT02 DR2"]["why"] == "hats too busy"


def test_a_gone_entry_survives_a_write_that_cannot_see_it_at_all(tmp_path):
    """A second PC, or a lost database: the live patterns say nothing about a pattern that was thrown away, so
    `gone` is MERGED from the file rather than rebuilt. Without the merge the first write on another machine
    would quietly erase every reason he has ever given."""
    root, lib, db = _library(tmp_path, "PT02 DR")
    path = L.song_feedback_path(root, SONG, LABEL)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"song": SONG, "patterns": {}, "gone": {"PT02 DR9": {"why": "no groove at all"}}}, f)
    L.write_song_feedback(lib, DB(str(tmp_path / "other.db")), SONG, LABEL)
    assert _read(root)["gone"]["PT02 DR9"]["why"] == "no groove at all"


def test_the_record_lands_under_gone_before_the_file_moves(tmp_path):
    """The write happens while the file is still on the disk, so the pattern reads as live. Without `going`
    the `gone` entry — the only line the next request reads — would not appear until some later edit
    happened to trigger another write, which is exactly the failure this release exists to prevent."""
    root, lib, db = _library(tmp_path, "PT02 DR", "PT02 DR2")
    db.set_verdict("PT02 DR2", SONG, "gone", "hats too busy")
    L.write_song_feedback(lib, db, SONG, LABEL, going=["PT02 DR2"])
    d = _read(root)
    assert d["gone"]["PT02 DR2"]["why"] == "hats too busy"
    assert "PT02 DR2" not in d["patterns"]
    assert "PT02 DR" in d["patterns"], "the one that stays is untouched"


def test_undoing_a_delete_needs_no_code_of_its_own(tmp_path):
    """A live pattern wins over a gone entry of the same ID, and the stale verdict is cleared. Undo puts the
    file back, the scan sees it, and the next write takes it out of `gone` — so nothing has to remember that
    an Undo happened, and the inspector stops calling a pattern he can see "deleted"."""
    root, lib, db = _library(tmp_path, "PT02 DR")
    db.set_verdict("PT02 DR", SONG, "gone", "too busy")
    L.write_song_feedback(lib, db, SONG, LABEL, going=["PT02 DR"])
    assert "PT02 DR" in _read(root)["gone"]
    lib = L.scan(root, db)                                 # Undo has put the file back
    L.write_song_feedback(lib, db, SONG, LABEL)
    d = _read(root)
    assert "PT02 DR" not in d["gone"] and "PT02 DR" in d["patterns"]
    assert db.verdict("PT02 DR")["verdict"] == "", "the stale verdict is cleared, not left saying deleted"


def test_a_reused_id_keeps_the_old_patterns_reason(tmp_path):
    """1.60 hands a deleted pattern's ID out again (*If a pattern is deleted ... reuse the name*). The new
    pattern under that ID is not the old one come back, so the old one's reason must stay in `gone`, renamed
    so it can sit beside the live entry - it is what stops the next request writing the old pattern again."""
    root, lib, db = _library(tmp_path, "PT02 DR Intro A")
    db.set_verdict("PT02 DR Intro A", SONG, "gone", "too syncopated")
    L.write_song_feedback(lib, db, SONG, LABEL, going=["PT02 DR Intro A"])
    folder = os.path.join(root, "Songs", LABEL)
    os.remove(os.path.join(folder, "PT02 DR Intro A" + m.PATTERN_EXT))      # the delete moved it to the trash
    d = json.load(open(_pmpat(folder, "PT02 DR Intro A"), encoding="utf-8"))  # a NEW pattern, same ID
    d["notes"] = [[0, 6, "kick", 100, 100, None, None], [96, 6, "snare", 100, 100, None, None]]
    json.dump(d, open(os.path.join(folder, "PT02 DR Intro A" + m.PATTERN_EXT), "w", encoding="utf-8"))
    lib = L.scan(root, db)
    L.load_song_verdicts(lib, db)
    L.write_song_feedback(lib, db, SONG, LABEL)
    got = _read(root)
    assert "PT02 DR Intro A" in got["patterns"]
    old = [k for k in got["gone"] if k.startswith("PT02 DR Intro A (gone ")]
    assert old and got["gone"][old[0]]["why"] == "too syncopated"
    assert "too syncopated" in request.build({"song": {"id": SONG, "label": LABEL}, "part": "Drums",
                                              "sections": ["Intro B"], "feedback": got})


# ---------------------------------------------------------------- the file is the copy that counts
def test_a_lost_database_still_knows_what_was_kept_and_what_was_thrown_away(tmp_path):
    root, lib, db = _library(tmp_path, "PT02 DR")
    db.set_verdict("PT02 DR", SONG, "kept", "this is the one")
    db.set_verdict("PT02 DR7", SONG, "gone", "no top end")
    L.write_song_feedback(lib, db, SONG, LABEL)
    fresh = DB(str(tmp_path / "fresh.db"))                 # the database is gone, the library is not
    assert fresh.verdict("PT02 DR")["verdict"] == ""
    lib2 = L.scan(root, fresh)                             # the scan reads each song's feedback.json back
    assert fresh.verdict("PT02 DR")["verdict"] == "kept"
    assert fresh.verdict("PT02 DR")["why"] == "this is the one"
    assert fresh.verdict("PT02 DR7")["verdict"] == "gone"
    assert fresh.verdict("PT02 DR7")["why"] == "no top end"
    assert lib2 is not None


def test_reading_the_file_back_never_undoes_a_newer_verdict(tmp_path):
    """The read fills gaps and takes a NEWER decision; it must not replay a stale one over a verdict given
    here a moment ago, or a rescan would quietly revert him."""
    root, lib, db = _library(tmp_path, "PT02 DR")
    path = L.song_feedback_path(root, SONG, LABEL)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"song": SONG, "patterns": {"PT02 DR": {"verdict": "gone", "why": "old news",
                                                          "decided": "2026-01-01 00:00"}}, "gone": {}}, f)
    db.set_verdict("PT02 DR", SONG, "kept", "changed my mind", "2026-12-12 10:00")
    L.load_song_verdicts(L.scan(root, db), db)
    assert db.verdict("PT02 DR")["verdict"] == "kept", "the newer decision stands"


def test_a_hand_edited_feedback_file_cannot_stop_a_scan(tmp_path):
    root, lib, db = _library(tmp_path, "PT02 DR")
    path = L.song_feedback_path(root, SONG, LABEL)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write("{ this is not json")
    assert L.read_song_feedback(path) == {}
    assert [p.pid for p in L.scan(root, db).copies] == ["PT02 DR"]


# ---------------------------------------------------------------- the next request
def test_the_request_names_what_was_thrown_away_and_why(tmp_path):
    """"Read the feedback.json" is a step that can be done loosely; a line in the request itself cannot be
    missed. The thrown-away ones are the hard constraint, so they are named with his reason."""
    fb = {"patterns": {"PT02 DR": {"verdict": "kept", "why": "nice and sparse"}},
          "gone": {"PT02 DR2": {"why": "hats too busy"}, "PT02 DR3": {"why": "no groove"}}}
    lines = request.verdict_lines(fb)
    text = "\n".join(lines)
    assert "PT02 DR2 (hats too busy)" in text and "PT02 DR3 (no groove)" in text
    assert "don't write these again" in text
    assert "PT02 DR (nice and sparse)" in text


def test_a_song_with_no_verdicts_yet_adds_nothing_to_the_request():
    assert request.verdict_lines({}) == []
    assert request.verdict_lines({"patterns": {"PT02 DR": {"rating": 3}}, "gone": {}}) == []


def test_the_built_request_carries_the_verdicts_and_still_points_at_the_file():
    out = request.build({"song": {"id": SONG, "label": LABEL}, "part": "Drums", "count": 1,
                         "feedback": {"gone": {"PT02 DR2": {"why": "hats too busy"}}, "patterns": {}}})
    assert "hats too busy" in out
    assert "feedback.json in that song's folder" in out
    assert "Studio › Patterns › Songs › " + LABEL in out


def test_a_replace_request_also_carries_them():
    """1.52's variation branch returned early and skipped this; every branch shares the one ending."""
    out = request.build({"song": {"id": SONG, "label": LABEL}, "mode": "replace", "replace": "PT02 DR Break A",
                         "feedback": {"gone": {"PT02 DR3": {"why": "no groove"}}, "patterns": {}}})
    assert "no groove" in out and "feedback.json in that song's folder" in out


# ---------------------------------------------------------------- waiting on a verdict
class _Lib:
    def __init__(self, ps):
        self._ps = ps

    def patterns(self):
        return self._ps


def _song_pattern(pid):
    p = m.pattern_from_dict({"format": m.PATTERN_FORMAT, "schema": 1, "id": pid, "name": "Groove",
                             "part": "drums", "kind": "kit", "bars": 1, "layout": "DRUMS-3", "song": SONG,
                             "notes": [[0, 6, "kick", 100, 100, None, None]]})
    p.source = "song"
    return p


def test_waiting_is_a_song_pattern_on_the_deluge_that_has_not_been_judged(tmp_path):
    """His workflow is to send it and judge it on the instrument, so being ON the card is what makes a verdict
    due. One he has not sent yet is not waiting on him — "notondeluge" already finds those."""
    sent, unsent = _song_pattern("PT02 DR"), _song_pattern("PT02 DR2")
    db = DB(str(tmp_path / "library.db"))
    lib = _Lib([sent, unsent])
    states = {"PT02 DR": "current"}
    assert srch.run(lib, db, states, "waiting") == [sent]
    db.set_verdict("PT02 DR", SONG, "kept", "good")
    assert srch.run(lib, db, states, "waiting") == [], "judged, so no longer waiting"
    assert srch.run(lib, db, states, "kept") == [sent]


def test_a_library_pattern_is_never_waiting_on_a_verdict(tmp_path):
    """The library's own patterns are not auditioned and thrown away; they are the library."""
    p = _song_pattern("PCDR001")
    p.source = "claude"
    db = DB(str(tmp_path / "library.db"))
    assert srch.run(_Lib([p]), db, {"PCDR001": "current"}, "waiting") == []


def test_the_waiting_list_is_offered_first_because_it_is_the_one_with_something_to_do():
    names = [n for n, _q in srch.BUILTIN]
    assert names[0] == "Waiting on a verdict" and "Kept" in names
    assert "waiting" in srch.STATES and "kept" in srch.STATES


# ---------------------------------------------------------------- the window
def _window(tmp_path, qapp, *pids):
    from sm.patterns.ui.main_window import MainWindow
    root, lib, db = _library(tmp_path, *pids)
    w = MainWindow(settings={"library_root": root}, db=db)
    w.lib, w.db = lib, db
    return w, root, lib, db


def test_the_window_writes_a_song_patterns_notes_into_its_songs_folder(tmp_path, qapp):
    """`_write_feedback` returned early for a song pattern, which is the 1.51 gap at its source."""
    w, root, lib, db = _window(tmp_path, qapp, "PT02 DR")
    db.set_meta("PT02 DR", notes="too busy")
    w._write_feedback(lib.copies[0])
    assert _read(root)["patterns"]["PT02 DR"]["notes"] == "too busy"
    w.close()


def test_keeping_is_one_click_and_takes_the_notes_box_as_the_reason(tmp_path, qapp):
    """A pattern that works rarely needs explaining, and asking for a sentence would make the quick half of
    the cycle the slow one."""
    w, root, lib, db = _window(tmp_path, qapp, "PT02 DR")
    w._show_pattern(lib.copies[0])
    w.notes.setText("nice and sparse")
    w._keep_this()
    assert db.verdict("PT02 DR")["verdict"] == "kept"
    assert db.verdict("PT02 DR")["why"] == "nice and sparse"
    assert _read(root)["patterns"]["PT02 DR"]["verdict"] == "kept"
    w.close()


def test_the_verdict_row_is_only_there_for_a_song_pattern(tmp_path, qapp):
    w, root, lib, db = _window(tmp_path, qapp, "PT02 DR")
    w._show_pattern(lib.copies[0])
    assert w.verdict_box.isVisibleTo(w)
    other = _song_pattern("PCDR001")
    other.source = "claude"
    w._show_pattern(other)
    assert not w.verdict_box.isVisibleTo(w)
    w.close()


def test_two_songs_edited_together_both_get_their_file(tmp_path, qapp):
    """A song pattern has no genre or part, so keying the flush on (genre, part) collapsed every song onto one
    entry and only one file was written."""
    root = str(tmp_path / "Patterns")
    _pmpat(os.path.join(root, "Songs", LABEL), "PT02 DR")
    second = "PG01 Ember Gate"
    folder = os.path.join(root, "Songs", second)
    os.makedirs(folder, exist_ok=True)
    d = {"format": m.PATTERN_FORMAT, "schema": 1, "id": "PG01 DR", "name": "G", "part": "drums", "kind": "kit",
         "bars": 1, "layout": "DRUMS-3", "song": "PG01", "notes": [[0, 6, "kick", 100, 100, None, None]]}
    with open(os.path.join(folder, "PG01 DR" + m.PATTERN_EXT), "w", encoding="utf-8") as f:
        json.dump(d, f)
    db = DB(str(tmp_path / "library.db"))
    lib = L.scan(root, db)
    from sm.patterns.ui.main_window import MainWindow
    w = MainWindow(settings={"library_root": root}, db=db)
    w.lib, w.db = lib, db
    a = next(p for p in lib.copies if p.pid == "PT02 DR")
    b = next(p for p in lib.copies if p.pid == "PG01 DR")
    w._edited("notes", "PT02 DR", "too busy", a)
    w._edited("notes", "PG01 DR", "too thin", b)
    w.flush_edits()
    assert _read(root)["patterns"]["PT02 DR"]["notes"] == "too busy"
    got = L.read_song_feedback(L.song_feedback_path(root, "PG01", second))
    assert got["patterns"]["PG01 DR"]["notes"] == "too thin"
    w.close()


def test_the_right_click_delete_also_leaves_a_record(tmp_path, qapp, monkeypatch):
    """Whichever way a song pattern is deleted, the reason survives it. The inspector's button asks for one;
    this path files whatever is already in Your notes rather than nothing."""
    w, root, lib, db = _window(tmp_path, qapp, "PT02 DR", "PT02 DR2")
    db.set_meta("PT02 DR2", notes="no groove")
    from sm.ui import delete_dialog as DD
    monkeypatch.setattr(DD, "studio_root", lambda _w: str(tmp_path))
    monkeypatch.setattr(DD, "do_delete", lambda _w, _plan: True)
    monkeypatch.setattr(w, "scan", lambda *a, **k: None)
    gone = next(p for p in lib.copies if p.pid == "PT02 DR2")
    assert w._delete_patterns([gone]) is True
    assert db.verdict("PT02 DR2")["verdict"] == "gone"
    d = _read(root)
    assert d["gone"]["PT02 DR2"]["why"] == "no groove"
    assert "PT02 DR2" not in d["patterns"]
    w.close()


def test_calling_the_delete_off_puts_the_verdict_back(tmp_path, qapp, monkeypatch):
    w, root, lib, db = _window(tmp_path, qapp, "PT02 DR")
    from sm.ui import delete_dialog as DD
    monkeypatch.setattr(DD, "studio_root", lambda _w: str(tmp_path))
    monkeypatch.setattr(DD, "do_delete", lambda _w, _plan: False)
    assert w._delete_patterns([lib.copies[0]]) is False
    assert db.verdict("PT02 DR")["verdict"] == "", "it is still in the library, so there is no verdict"
    assert "PT02 DR" in _read(root)["patterns"]
    w.close()
