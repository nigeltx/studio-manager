"""1.0 (spec section 13): IDs kept on Drive for samples and patterns, the old apps retired, the index files archived,
Settings / History / Help on the rail, a new PC built from Drive alone."""
import json
import os

import pytest
from PySide6.QtWidgets import QApplication

from sm import idfile, retire
from tests.conftest import make_studio, old_index_files
from tests.samples.fixture import write_wav
from sm import marker


def test_idfile_merges_and_never_lowers_last(tmp_path):
    p = str(tmp_path / "ids.json")
    assert idfile.save(p, {"a": "HO0001", "b": "KK0002"}, {"HO": 1, "KK": 2})
    assert idfile.save(p, {"c": "HO0005"}, {"HO": 5})                 # another PC: keeps a and b
    ids, last = idfile.read(p)
    assert ids == {"a": "HO0001", "b": "KK0002", "c": "HO0005"} and last == {"HO": 5, "KK": 2}
    assert not idfile.save(str(tmp_path / "nowhere" / "ids.json"), {}, {})


def _samples_library(root):
    from sm.samples.library import layout
    layout.make_library(root)
    write_wav(os.path.join(root, "Free", "Psy Hats", "Fun Hat.wav"))
    write_wav(os.path.join(root, "Free", "Psy Hats", "Kick Thump.wav"), n=8820)


def test_sample_ids_come_from_drive_on_a_second_pc(tmp_path):
    from sm.samples.library import scanner
    from sm.samples.library.db import LibraryDB
    root = str(tmp_path / "Samples")
    _samples_library(root)
    a = LibraryDB(str(tmp_path / "a.db"))
    scanner.scan(a, root)
    first = a.id_labels()
    path = os.path.join(root, marker.NAME, "ids.json")
    assert os.path.isfile(path) and set(idfile.read(path)[0]) == set(first)
    # PC A had handed out more numbers than this library shows (say on samples since removed)
    data = json.load(open(path)); data["last"] = {k: v + 10 for k, v in data["last"].items()}
    json.dump(data, open(path, "w"))
    b = LibraryDB(str(tmp_path / "b.db"))                               # a new PC: same library, empty database
    scanner.scan(b, root)
    assert b.id_labels() == first                                       # the same IDs, from Drive
    write_wav(os.path.join(root, "Free", "Psy Hats", "Fun Hat 2.wav"), n=13230)
    scanner.scan(b, root)
    new = set(b.id_labels().values()) - set(first.values())
    assert len(new) == 1 and int(next(iter(new)).split()[0][2:]) > 10   # numbered after PC A's last


def test_pattern_ids_come_from_drive(tmp_path):
    from sm.patterns.db import DB
    os.makedirs(tmp_path / marker.NAME)
    a = DB(str(tmp_path / "a.db")); a.ids_path = str(tmp_path / marker.NAME / "ids.json")
    assert a.id_for("h1", "IM", "imported") == "IM0001" and a.id_for("h2", "US", "user") == "US0001"
    b = DB(str(tmp_path / "b.db")); b.ids_path = a.ids_path
    assert b.id_for("h2", "US", "user") == "US0001"                     # the ID PC A gave
    assert b.id_for("h3", "US", "user") == "US0002"                     # and the next number after it
    assert idfile.read(a.ids_path)[0] == {"h1": "IM0001", "h2": "US0001", "h3": "US0002"}


def test_old_apps_found_and_uninstalled(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    d = tmp_path / "Programs" / "Pattern Manager"
    d.mkdir(parents=True)
    (d / "PatternManager.exe").write_text(""); (d / "unins000.exe").write_text("")
    left = retire.installed()
    assert [n for n, _ in left] == ["Pattern Manager"]
    calls = []

    class R:
        returncode = 0
    assert retire.uninstall(left, run=lambda cmd, timeout: calls.append(cmd) or R()) == [("Pattern Manager", "")]
    assert calls[0][1:] == ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]


def test_index_files_archived(tmp_path):
    """A PC that never ran 1.0's tidy: the index files are still in the old apps' own folders."""
    root = make_studio(str(tmp_path / "Studio"))
    old_index_files(root)
    assert os.path.isfile(os.path.join(root, "Patches", "_Patch Manager", "index.json"))
    moved = retire.archive_index_files(root)
    assert len(moved) == 2 and not any(os.path.exists(p) for p in moved)
    assert os.listdir(os.path.join(root, "Patches", "_Patch Manager", "Archive"))


def test_index_files_archived_after_the_folder_was_renamed(tmp_path):
    """1.19 renamed those folders to _Studio Manager, and marker.adopt() runs before this tidy, so the index
    file can be under either name by the time we look for it."""
    root = make_studio(str(tmp_path / "Studio"))
    old_index_files(root)
    for lib in ("Patches", "Samples"):
        marker.adopt(os.path.join(root, lib))
    assert os.path.isfile(os.path.join(root, "Patches", marker.NAME, "index.json"))
    moved = retire.archive_index_files(root)
    assert len(moved) == 2 and not any(os.path.exists(p) for p in moved)
    assert os.listdir(os.path.join(root, "Patches", marker.NAME, "Archive"))


@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    from PySide6.QtWidgets import QMessageBox
    shown = []
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: shown.append(a[2] if len(a) > 2 else "")
                                                             or QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    root = make_studio(str(tmp_path / "Studio"))
    from sm.samples.library import layout
    layout.make_library(os.path.join(root, "Samples"))
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    w.shown = shown
    yield w
    w.close()


def test_rail_has_settings_history_help(win):
    w = win
    for k in ("settings", "history", "help"):
        assert getattr(w, f"rail_{k}").isVisible()
    w.show_section("patterns")
    assert w.rail_settings.isVisible() and w.rail_help.isVisible()     # whichever section is open
    import time
    end = time.time() + 15                     # let Patterns finish reading its library before the window closes
    while time.time() < end and (w.patterns.lib is None or w.patterns.scanning):
        QApplication.instance().processEvents(); time.sleep(0.02)
    texts = [a.text() for a in w.rail_help.menu().actions()]
    assert "Check for updates…" in texts and any(t.startswith("About") for t in texts)
    assert not any(a.text() in ("History", "Settings") for a in w.tb.actions())


def test_retire_once(tmp_path, monkeypatch):
    root = make_studio(str(tmp_path / "Studio"))
    old_index_files(root)

    class S(dict):
        saved = 0

        def save(self):
            S.saved += 1
    settings = S(studio_root=root)
    monkeypatch.setattr(retire, "installed", lambda: [("Patch Manager", "x"), ("Sample Manager", "y")])
    done, notes = [], []
    monkeypatch.setattr(retire, "uninstall", lambda apps, run=None: done.append(apps) or
                        [("Patch Manager", ""), ("Sample Manager", "its uninstaller returned 2")])
    bad = retire.run_once(settings, lambda names, n: n == 2, lambda *a: notes.append(a))
    assert done and bad == ["Sample Manager: its uninstaller returned 2"]
    assert ("old app uninstalled", "", "Patch Manager") in notes
    assert not os.path.exists(os.path.join(root, "Patches", marker.NAME, "index.json"))
    assert settings["one_oh_done"] and S.saved == 1
    done.clear()
    assert retire.run_once(settings, lambda *a: True, lambda *a: None) == [] and not done      # only once
