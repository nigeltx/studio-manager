"""0.6, the Samples section (spec section 12): the Sample Manager's data copied in (not its caches), the section inside
the window, a card's sample opened in Samples, Used in, the In a song smart list, the Deluge and the Syntakt handed
between sections."""
import os
import time

import pytest
from PySide6.QtWidgets import QApplication

from sm import patchlinks
from tests.conftest import make_song, make_studio
from tests.samples.fixture import write_wav


def _wait(cond, secs=15):
    app = QApplication.instance()
    end = time.time() + secs
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_first_start_copies_the_sample_manager_but_not_its_caches(tmp_path):
    old, new = tmp_path / "SampleManager", tmp_path / "new"
    from sm.samples.library.db import LibraryDB
    os.makedirs(old / "journal"); os.makedirs(old / "usbcache" / "files"); os.makedirs(old / "cache")
    LibraryDB(str(old / "library.db")).con.close()
    (old / "journal" / "2026-11-28.json").write_text("{}")
    (old / "settings.json").write_text("{}")
    assert patchlinks.samples_need_copy(str(new), str(old))
    names = patchlinks.copy_samples(str(new), str(old))
    assert set(names) == {"library.db", "journal", "settings.json"}
    assert os.path.exists(new / "journal" / "2026-11-28.json") and not os.path.exists(new / "usbcache")
    assert not patchlinks.samples_need_copy(str(new), str(old))


@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    from PySide6.QtWidgets import QMessageBox
    for name in ("information", "warning", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    root = make_studio(str(tmp_path / "Studio"), seed=False)
    from sm.samples.library import layout
    layout.make_library(os.path.join(root, "Samples"))
    write_wav(os.path.join(root, "Samples", "Free", "Psy Hats", "Fun Hat.wav"))
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    yield w
    w.close()


def test_samples_section_in_the_window(win):
    w = win
    w.show_section("samples")
    sw = w.samples
    assert sw is not None and w.sections.currentWidget() is sw and not w.tb.isVisible()
    assert sw.settings["library_root"] == os.path.join(w.settings["studio_root"], "Samples")
    assert _wait(lambda: not sw._lib_scanning and any(r["sid"] for r in sw.libdb.query(listed=True)))
    sid = next(r["sid"] for r in sw.libdb.query(listed=True) if r["sid"])
    # a song card that uses it; Songs reads sample IDs from the Samples database
    s = make_song(w.studio, "PC01")
    s.samples().append({"id": sid, "path": f"SAMPLES/DRUMS/HAT/{sid} Fun Hat.wav"})
    s.save()
    w.show_section("songs")                       # rescans with the Samples database
    assert w.studio.sample(sid) is not None
    # the card opens it in Samples, whatever the left pane had selected (0.6.2); Used in links back
    sw._build_library_root()
    lib = next(sw.tree.topLevelItem(i) for i in range(sw.tree.topLevelItemCount())
               if sw.tree.topLevelItem(i).text(0).startswith("TARGETS"))
    sw.tree.setCurrentItem(lib.child(0))
    # the case that came up empty on the studio: the list showed some of the card's files, and the search box only
    # looks inside the list it is showing
    sw.search_base = ([{"where": "card", "rel": "SAMPLES/DRUMS/KICK/KK0001 Other.wav"}], "Deluge › Kick")
    w.open_sample(sid)
    assert w.sections.currentWidget() is sw and sw.current and sw._sid_of(sw.current) == sid
    assert "PC01 Velvet Dusk" in sw.f_songs.text()
    sw.f_songs.linkActivated.emit("PC01")
    assert w.sections.currentIndex() == 0 and w.current == ("song", "PC01")
    # SMART LISTS › In a song
    assert sw.hooks.used_sample_ids() == {sid}
    sw._build_library_root()
    names = [sw.tree.topLevelItem(i) for i in range(sw.tree.topLevelItemCount())]
    smart = next(i for i in names if i.text(0).startswith("SMART LISTS"))
    assert any(smart.child(k).text(0).startswith("In a song  (1)") for k in range(smart.childCount()))


def test_devices_handed_between_sections(win, monkeypatch):
    w = win
    w._samples_window()
    sw = w.samples
    # Samples holds the Syntakt; Songs or Patterns asking gets it if Samples can let go
    released = []
    monkeypatch.setattr(sw, "release", lambda dev: released.append(dev) or True)
    w.holders["syntakt"] = "samples"
    assert w.take_device("syntakt", "patterns") and released == ["syntakt"]
    assert w.holders["syntakt"] == "patterns"
    w.give_device("syntakt", "patterns")
    assert w.holders["syntakt"] is None
    # ... and doesn't when it has changes waiting
    monkeypatch.setattr(sw, "release", lambda dev: False)
    w.holders["deluge"] = "samples"
    assert not w.take_deluge("songs") and w.deluge_user == "samples"
    w.holders["deluge"] = None
    # the real release: no USB card open, so nothing to hand over
    monkeypatch.undo()
    assert sw.release("deluge") and sw.release("syntakt")
    # the hooks speak for Samples
    assert sw.hooks.take("deluge") and w.deluge_user == "samples"
    assert sw.hooks.holder("deluge") == "another section"
    sw.hooks.give("deluge")
    assert w.deluge_user is None


def test_set_type_refreshes_the_labels_the_window_holds(win):
    """1.19.2, Nigel: *when i rename sample ids, the name is not refreshed on the list*. A type change gives the
    sample a new ID (db.assign_ids), and the window keeps its own copy of the labels for the list and the left pane."""
    w = win
    w.show_section("samples")
    sw = w.samples
    assert _wait(lambda: not sw._lib_scanning and sw.libdb.id_labels())
    audio, before = next(iter(sw.libdb.id_labels().items()))
    assert sw.id_labels.get(audio) == before
    sw.libdb.set_user_type([audio], ["Kick"], False)
    after = sw.libdb.id_labels()[audio]
    assert after != before and after.startswith("KK")      # the database renamed it
    sw._refresh_devices()                                   # what _set_type now calls
    assert sw.id_labels.get(audio) == after


def test_the_list_itself_shows_the_new_id(win):
    """The fault as Nigel saw it: the list went on showing the old ID. LIBRARY (every sample) was the one listing
    the tree rebuild never reselected, so it never refilled — and it is the listing a retyped sample stays in."""
    w = win
    w.show_section("samples")
    sw = w.samples
    assert _wait(lambda: not sw._lib_scanning and sw.libdb.id_labels())
    sw._build_library_root()
    lib = next(sw.tree.topLevelItem(i) for i in range(sw.tree.topLevelItemCount())
               if sw.tree.topLevelItem(i).text(0).startswith("LIBRARY"))
    sw.tree.setCurrentItem(lib)
    assert _wait(lambda: sw.table.rowCount() >= 1)
    before = sw.table.item(0, 0).text()
    audio = next(iter(sw.libdb.id_labels()))
    sw.libdb.set_user_type([audio], ["Kick"], False)
    sw._refresh_devices()
    sw._loop_filter_changed()                     # exactly what _set_type does
    assert _wait(lambda: sw.table.rowCount() >= 1 and sw.table.item(0, 0).text() != before)
    assert sw.table.item(0, 0).text() == sw.libdb.id_labels()[audio]
