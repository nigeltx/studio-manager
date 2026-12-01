"""Window behaviour that matters to Nigel's data, offscreen."""
from sm.patterns import library as L
import os
import shutil
import time

from tests.patterns.conftest import DATA


def window(tmp_path, db, hooks=None):
    from PySide6.QtWidgets import QApplication
    from sm.patterns.settings import Settings
    from sm.patterns.ui.main_window import MainWindow
    from tests.patterns.test_library import make_lib
    app = QApplication.instance() or QApplication([])
    lib = make_lib(tmp_path)
    st = Settings.load()
    st.update(library_root=str(lib), deluge=str(tmp_path / "nocard"), first_run_done=True, update_check="manual")
    w = MainWindow(st, db, hooks=hooks)
    w.show()
    end = time.time() + 10
    while time.time() < end and (w.lib is None or w.scanning):
        app.processEvents()
        time.sleep(0.02)
    return app, w, os.path.join(lib, L.CLAUDE, "Psy", "Chill")


def test_library_by_genre_and_part(tmp_path, db):
    app, w, _ = window(tmp_path, db)
    top = [w.tree.topLevelItem(i).text(0) for i in range(w.tree.topLevelItemCount())]
    assert top == ["LIBRARY", "SOURCES", "TARGETS", "SMART LISTS"]
    it = w._find_item(("gp", "Psy Chill", "bass"))
    assert it.text(0) == "Bass  (1)"
    w.tree.setCurrentItem(it)
    app.processEvents()
    assert w.head.text() == "Psy Chill › Bass" and w.current.pid == "PCBS001"
    assert w.table.item(0, 4).text() == "D phrygian" and w.table.item(0, 5).text() == "95–110"
    assert w.show_pattern_id("PCLD001") and w.current.pid == "PCLD001"
    w.close()


def test_notes_typed_then_window_closed_are_kept(tmp_path, db):
    """0.2.0 lost a note typed just before closing the app (saved only on Enter or leaving the box)."""
    from PySide6.QtTest import QTest
    app, w, lib = window(tmp_path, db)
    w.show_pattern_id("PCBS001")
    app.processEvents()
    w.notes.setFocus()
    QTest.keyClicks(w.notes, "a touch busy")
    w.close()
    assert db.meta("PCBS001")["notes"] == "a touch busy"
    import json
    fb = json.load(open(os.path.join(lib, "Bass", "feedback.json")))
    assert fb["patterns"]["PCBS001 Velvet Roll"]["notes"] == "a touch busy"


def test_a_note_stays_with_its_own_pattern(tmp_path, db):
    """Typing on one pattern then choosing another must never put the note on the second one."""
    from PySide6.QtTest import QTest
    app, w, _ = window(tmp_path, db)
    w.show_pattern_id("PCDR001")
    app.processEvents()
    w.notes.setFocus()
    QTest.keyClicks(w.notes, "for DR1")
    w.show_pattern_id("PCDR002")
    app.processEvents()
    assert db.meta("PCDR001")["notes"] == "for DR1"
    assert db.meta("PCDR002")["notes"] == ""
    assert w.notes.text() == ""
    w.close()


def test_make_a_song_copy_from_the_window(tmp_path, db):
    added = []

    class Hooks:
        def deluge_busy(self, who): return False
        def take_deluge(self, who): return True
        def give_deluge(self, who): pass
        def songs(self): return [("PG01", "PG01 Ember Gate")]
        def current_song(self): return "PG01"
        def song_label(self, sid): return "PG01 Ember Gate"
        def songs_using(self, pid): return [("PG01", "PG01 Ember Gate")] if pid in [a[1] for a in added] else []
        def add_to_song(self, sid, pid, origin=""): added.append((sid, pid, origin))
        def remove_from_song(self, sid, pid): added.remove(next(a for a in added if a[1] == pid))
        def open_song(self, sid): pass
        def read_all(self): pass
    app, w, _ = window(tmp_path, db, Hooks())
    pid = w.make_song_copy(w.lib.find("PCDR001"), "PG01")
    assert pid == "PG01 DR" and added == [("PG01", "PG01 DR", "PCDR001")]
    end = time.time() + 5
    while time.time() < end and (w.scanning or not w.lib.find("PG01 DR")):
        app.processEvents(); time.sleep(0.02)
    assert w.current is not None and w.current.pid == "PG01 DR"
    assert "from" in w.song_lbl.text() and "PCDR001" in w.song_lbl.text()
    w._fill_tree()
    assert w._find_item(("smart", "Song copies", "songcopy", True)).text(0) == "Song copies  (1)"
    w.close()


def test_step_view_labels_follow_the_layout():
    from PySide6.QtWidgets import QApplication
    from sm.patterns import model as m
    from sm.patterns.ui.step_view import StepView
    QApplication.instance() or QApplication([])
    p1 = m.Pattern(pid="", name="a", kind="kit", bars=1, notes=[(0, 24, 8, 100, 100, 0, 0)], layout="DRUMS-1")
    p2 = m.Pattern(pid="", name="b", kind="kit", bars=1, notes=[(0, 24, 14, 100, 100, 0, 0)], layout="DRUMS-2")
    r1, r2 = StepView._rows(p1), StepView._rows(p2)
    assert r1[0] == (8, "TRIG") and r1[-1] == (0, "Kick")
    assert r2[0] == (14, "TRIG") and r2[-2] == (1, "Kick 2") and len(r2) == 15
    p3 = m.Pattern(pid="", name="c", kind="kit", bars=1, notes=[(0, 24, 0, 100, 100, 0, 0)])   # a Deluge file
    assert [lab for _, lab in StepView._rows(p3)][:2] == ["Shaker", "Open hat"]   # DRUMS-2 first screen
