"""1.61: a section is one pattern per part, with no letters, and a section can be taken out of a song.

Nigel, 13 Dec 2026: *It's too difficult to keep track of variations on requests. I just want the request to
nail a section, then update the section either by a request or by the deluge section changing. So no more
A, B, C. I also want the ability to remove a section entirely.* For the sections 1.60 had already lettered:
*keep the latest*. Removing a section keeps its clips on the Deluge.
"""
from __future__ import annotations

import json
import os
import time

from sm import deletion as D
from sm import migrations
from sm import song as S
from sm.patterns import library as L


def _pat(folder, pid, section, when, **extra):
    # every file plays something of its own, so none is a duplicate of another unless a test says so
    at = (sum(map(ord, pid)) % 64) * 24
    d = {"format": "pattern-manager-pattern", "schema": 1, "id": pid, "name": section, "part": "drums",
         "kind": "kit", "bars": 4, "layout": "DRUMS-3", "section": section, "song": pid.split()[0],
         "notes": [[at, 24, "kick", 100, 100, None, None]], **extra}
    path = os.path.join(folder, pid + ".pmpat")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.utime(path, (when, when))
    return path


def _studio(tmp_path):
    root = str(tmp_path)
    pf = os.path.join(root, "Patterns", "Songs", "PT02 Fractal Dawn")
    os.makedirs(pf)
    now = time.time()
    _pat(pf, "PT02 DR Intro A", "Intro A", now - 300)
    _pat(pf, "PT02 DR Intro B", "Intro B", now - 100)       # the latest Intro
    _pat(pf, "PT02 DR Intro C", "Intro C", now - 200)
    _pat(pf, "PT02 BS Chorus A", "Chorus A", now - 50, part="bass")
    _pat(pf, "PT02 DR Groove A", "Groove A", now - 50)       # not one of the app's sections: never lettered
    with open(os.path.join(pf, "feedback.json"), "w", encoding="utf-8") as fh:
        json.dump({"song": "PT02", "patterns": {"PT02 DR Intro B": {"verdict": "kept", "why": "tight"}},
                   "gone": {}}, fh)
    sf = os.path.join(root, "Songs", "PT02 Fractal Dawn")
    os.makedirs(sf)
    card = S.new("PT02", "Fractal Dawn", "PT")
    card.d["patterns"] = [{"id": "PT02 DR Intro A"}, {"id": "PT02 DR Intro B"}, {"id": "PT02 BS Chorus A"},
                          {"id": "", "clip": {"n": 1}, "near": {"id": "PT02 DR Intro B", "score": 0.9}},
                          {"id": "", "clip": {"n": 2}, "near": {"id": "PT02 DR Intro A", "score": 0.8}}]
    card.save(os.path.join(sf, "PT02.song"))
    return root, pf, os.path.join(sf, "PT02.song")


def test_the_latest_lettered_section_becomes_the_plain_one(tmp_path):
    root, pf, cardp = _studio(tmp_path)
    said = L.unletter_sections(root)
    have = sorted(f for f in os.listdir(pf) if f.endswith(".pmpat"))
    assert have == ["PT02 BS Chorus.pmpat", "PT02 DR Groove A.pmpat", "PT02 DR Intro.pmpat"]
    d = json.load(open(os.path.join(pf, "PT02 DR Intro.pmpat"), encoding="utf-8"))
    assert d["id"] == "PT02 DR Intro" and d["section"] == "Intro" and d["name"] == "Intro"
    assert d["notes"] and d["layout"] == "DRUMS-3", "everything but the ID, name and section is kept"
    assert any("PT02 DR Intro B is now PT02 DR Intro" in x for x in said)
    fb = json.load(open(os.path.join(pf, "feedback.json"), encoding="utf-8"))
    assert fb["patterns"]["PT02 DR Intro"]["why"] == "tight", "his verdict follows the pattern"


def test_the_older_ones_go_to_the_trash_where_undo_can_find_them(tmp_path):
    root, pf, _ = _studio(tmp_path)
    L.unletter_sections(root)
    recs = D.history(root)
    assert recs and sorted(os.path.basename(m["rel"]) for m in recs[0].moves) == \
        ["PT02 DR Intro A.pmpat", "PT02 DR Intro C.pmpat"]
    assert not D.undo(root, recs[0])
    assert os.path.exists(os.path.join(pf, "PT02 DR Intro A.pmpat"))


def test_the_card_follows_the_ids(tmp_path):
    root, _, cardp = _studio(tmp_path)
    L.unletter_sections(root)
    lines = S.load(cardp).patterns()
    assert [x["id"] for x in lines] == ["PT02 DR Intro", "PT02 BS Chorus", "", ""]
    assert lines[2]["near"]["id"] == "PT02 DR Intro"
    assert "near" not in lines[3], "a clip that was closest to a deleted pattern no longer points at it"


def test_it_runs_once_and_then_does_nothing(tmp_path):
    root, pf, cardp = _studio(tmp_path)
    L.unletter_sections(root)
    before = (sorted(os.listdir(pf)), open(cardp, encoding="utf-8").read())
    assert L.unletter_sections(root) == []
    assert (sorted(os.listdir(pf)), open(cardp, encoding="utf-8").read()) == before


def test_a_plain_section_already_there_is_never_overwritten(tmp_path):
    root, pf, _ = _studio(tmp_path)
    _pat(pf, "PT02 DR Intro", "Intro", time.time())
    said = L.unletter_sections(root)
    assert os.path.exists(os.path.join(pf, "PT02 DR Intro B.pmpat"))
    assert any("a pattern of its own" in x for x in said)


def test_it_is_a_migration_step():
    assert any(fn.__name__ == "_unletter_sections" for _, fn in migrations.STEPS)
    assert migrations.STEPS[-3][1].__name__ == "_unletter_sections"


# ---------------------------------------------------------------- remove a section
def test_removing_a_section_takes_its_lines_and_its_arrangement_entries():
    card = S.new("PT02", "Fractal Dawn", "PT")
    card.d["patterns"] = [{"id": "PT02 DR Intro"}, {"id": "PT02 BS Intro"}, {"id": "PT02 DR Chorus"},
                          {"id": "", "clip": {"n": 1, "section": "Intro"}}]
    card.d["arrangement"] = [["intro", 16], ["chorus", 32], ["intro-a", 8]]
    card.d["section_names"] = {"intro": "Intro", "chorus": "Chorus", "intro-a": "Intro A"}
    assert S.remove_section(card, "Intro", ["PT02 DR Intro", "PT02 BS Intro"])
    assert [x["id"] for x in card.patterns()] == ["PT02 DR Chorus", ""], \
        "an unmatched clip stays: it is still in the Deluge song"
    assert card.arrangement() == [["chorus", 32]]
    assert card.section_names() == {"chorus": "Chorus"}
    assert not S.remove_section(card, "Intro", []), "nothing left to take"


def test_a_section_of_his_own_is_not_taken_with_a_lettered_one():
    card = S.new("PT02", "Fractal Dawn", "PT")
    card.d["arrangement"] = [["groove-a", 16], ["groove", 8]]
    card.d["section_names"] = {"groove-a": "Groove A", "groove": "Groove"}
    S.remove_section(card, "Groove A", [])
    assert card.arrangement() == [["groove", 8]]


def test_remove_section_never_writes_the_deluge():
    """His choice: the clips stay. The Patterns window's remove goes through the delete path and the card
    hook, and nothing in it sends or writes to the instrument."""
    import inspect
    from sm.patterns.ui.main_window import MainWindow as W
    src = inspect.getsource(W.remove_section)
    assert "do_delete" in src and "remove_section" in src
    for bad in ("send_patterns", "usb", "deluge_xml", "CardTarget", "UsbTarget", "os.remove"):
        assert bad not in src


def test_the_window_removes_every_part_of_a_section_and_nothing_else(tmp_path, monkeypatch):
    """Driven through the real Patterns window and the real delete path; only the confirmation is answered."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm.patterns.db import DB
    from sm.patterns.ui.main_window import MainWindow
    from sm.ui import delete_dialog as DD
    root = str(tmp_path)
    pf = os.path.join(root, "Patterns", "Songs", "PT02 Fractal Dawn")
    os.makedirs(pf)
    now = time.time()
    _pat(pf, "PT02 DR Intro", "Intro", now)
    _pat(pf, "PT02 BS Intro", "Intro", now, part="bass")
    _pat(pf, "PT02 DR Chorus", "Chorus", now)
    db = DB(str(tmp_path / "library.db"))
    lib = L.scan(os.path.join(root, "Patterns"), db)
    w = MainWindow(settings={"library_root": os.path.join(root, "Patterns")}, db=db)
    w.lib, w.db = lib, db
    told = []

    class Hooks:
        def song_label(self, sid):
            return "PT02 Fractal Dawn"

        def remove_section(self, sid, sec, pids):
            told.append((sid, sec, sorted(pids)))
    w.hooks = Hooks()
    monkeypatch.setattr(DD, "studio_root", lambda _w: root)
    monkeypatch.setattr(DD, "confirm", lambda _w, _plan: True)
    monkeypatch.setattr(w, "scan", lambda *a, **k: None)
    assert w._sections_of("PT02") == ["Intro", "Chorus"]
    assert w.remove_section("PT02", "Intro") is True
    assert sorted(f for f in os.listdir(pf) if f.endswith(".pmpat")) == ["PT02 DR Chorus.pmpat"]
    assert told == [("PT02", "Intro", ["PT02 BS Intro", "PT02 DR Intro"])]
    assert not db.verdict("PT02 DR Intro")["verdict"], "taking a section out is not a verdict on it"
    assert D.history(root)[0].moves, "Undo can put it back"
    w.close()


# ---------------------------------------------------------------- 1.61.1: Glass Choir, as it really was
# Nigel, 13 Dec 2026: *I still have a ton of duplicate patterns in Glass Choir*. The files are his own, off
# Drive. 1.60's rename wrote the lettered files BESIDE the old ones, so the folder held four patterns twice
# over, and 1.61.0 saw "IM02 DR Chorus" already there and left the whole group alone. Modified times are
# Drive's: the lettered copies are all 14:45, the old names earlier.
GLASS = {
    "IM02 DR.pmpat": "2026-12-13T14:25:06", "IM02 DR Chorus.pmpat": "2026-12-13T14:25:06",
    "IM02 DR Intro.pmpat": "2026-12-13T14:25:06", "IM02 DR Chorus2.pmpat": "2026-12-13T13:55:07",
    "IM02 DR Chorus A.pmpat": "2026-12-13T14:45:51.1", "IM02 DR Chorus B.pmpat": "2026-12-13T14:45:52.0",
    "IM02 DR Intro A.pmpat": "2026-12-13T14:45:52.2", "IM02 DR Intro B.pmpat": "2026-12-13T14:45:52.3",
}


def _glass(tmp_path):
    import shutil
    from datetime import datetime
    root = str(tmp_path)
    here = os.path.join(os.path.dirname(__file__), "data", "glass_choir")
    pf = os.path.join(root, "Patterns", "Songs", "IM02 Glass Choir")
    os.makedirs(os.path.join(pf, "Archive"))
    for f, when in GLASS.items():
        shutil.copy(os.path.join(here, f), os.path.join(pf, f))
        t = datetime.fromisoformat(when).timestamp()
        os.utime(os.path.join(pf, f), (t, t))
    shutil.copy(os.path.join(here, "feedback.json"), os.path.join(pf, "feedback.json"))
    sf = os.path.join(root, "Songs", "IM02 Electric Choir")
    os.makedirs(sf)
    card = S.new("IM02", "Electric Choir", "IM")
    card.d["patterns"] = [{"id": x[:-6]} for x in sorted(GLASS)]
    card.save(os.path.join(sf, "IM02.song"))
    return root, pf, os.path.join(sf, "IM02.song")


def _notes(path):
    from sm.patterns import model as m
    return m.load_pattern(path).hash


def test_glass_choir_ends_with_one_chorus_and_one_intro(tmp_path):
    root, pf, cardp = _glass(tmp_path)
    want_chorus = _notes(os.path.join(pf, "IM02 DR Chorus B.pmpat"))
    want_intro = _notes(os.path.join(pf, "IM02 DR Intro B.pmpat"))     # "Intro (steady)", revision 3
    L.unletter_sections(root)
    left = sorted(f for f in os.listdir(pf) if f.endswith(".pmpat"))
    assert left == ["IM02 DR Chorus.pmpat", "IM02 DR Intro.pmpat"]
    assert _notes(os.path.join(pf, "IM02 DR Chorus.pmpat")) == want_chorus, "the latest Chorus, B"
    assert _notes(os.path.join(pf, "IM02 DR Intro.pmpat")) == want_intro, "the latest Intro, B"
    d = json.load(open(os.path.join(pf, "IM02 DR Intro.pmpat"), encoding="utf-8"))
    assert d["id"] == "IM02 DR Intro" and d["section"] == "Intro"
    assert d["from_deluge"], "what was taken in from the Deluge stays with it"
    # The old "IM02 DR Chorus" and "IM02 DR Intro" were the same notes as Chorus A and Intro A, so writing B
    # over them loses nothing: A goes to the trash, and Undo has every take there is.
    moved = sorted(os.path.basename(x["rel"]) for x in D.history(root)[0].moves)
    assert moved == ["IM02 DR Chorus A.pmpat", "IM02 DR Chorus2.pmpat", "IM02 DR Intro A.pmpat",
                     "IM02 DR.pmpat"]
    assert {_notes(os.path.join(root, "Patterns", x["trash"])) for x in D.history(root)[0].moves} >= \
        {_notes(os.path.join(os.path.dirname(__file__), "data", "glass_choir", f))
         for f in ("IM02 DR Chorus.pmpat", "IM02 DR Intro.pmpat")}, "every take is still somewhere"
    ids = [x["id"] for x in S.load(cardp).patterns()]
    assert set(ids) == {"IM02 DR Chorus", "IM02 DR Intro"}, ids


def test_glass_choir_twice_changes_nothing_more(tmp_path):
    root, pf, cardp = _glass(tmp_path)
    L.unletter_sections(root)
    before = (sorted(os.listdir(pf)), open(cardp, encoding="utf-8").read(), len(D.history(root)))
    assert L.unletter_sections(root) == []
    assert (sorted(os.listdir(pf)), open(cardp, encoding="utf-8").read(), len(D.history(root))) == before


def test_a_different_pattern_under_the_plain_name_is_never_touched(tmp_path):
    """Same notes is the whole test: a plain Intro with notes of its own is his, letters or not."""
    root, pf, _ = _studio(tmp_path)
    _pat(pf, "PT02 DR Intro", "Intro", time.time(), notes=[[0, 24, "snare", 100, 100, None, None]])
    L.unletter_sections(root)
    assert os.path.exists(os.path.join(pf, "PT02 DR Intro B.pmpat"))
    assert _notes(os.path.join(pf, "PT02 DR Intro.pmpat")) != _notes(os.path.join(pf, "PT02 DR Intro B.pmpat"))


def test_the_duplicate_step_is_a_migration_of_its_own():
    """A PC that ran 1.61.0 has the first step marked done, so the fix needs its own step to run there."""
    names = [w for w, _ in migrations.STEPS]
    assert names[-2] == "a song's duplicate patterns down to one"
