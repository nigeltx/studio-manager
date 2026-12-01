"""The Kits section inside Studio Manager (1.14, Nigel 1 Dec 2026: "make Kits a separate item at the same level
as samples and patches"): the rail, the one-time move out of the patch library, and the kit page."""
from __future__ import annotations

import json
import os

import pytest
from PySide6.QtWidgets import QApplication

from sm.kits.library import kits as K
from sm.kits.library import layout as L
from sm.kits.library import move
from tests.conftest import make_studio


@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    from PySide6.QtWidgets import QMessageBox
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No))
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    root = make_studio(str(tmp_path / "Studio"))
    # a kit where they all lived before 1.14
    old = os.path.join(root, "Patches", "Syntakt", "Kits", "A02 Psybient")
    os.makedirs(os.path.join(old, "Read"))
    with open(os.path.join(old, "kit.json"), "w", encoding="utf-8") as f:
        json.dump({"format": K.FORMAT, "schema": 1, "slot": "A02", "name": "Psybient", "genre": "psy ambient",
                   "tracks": [{"track": 1, "machine": "BD Hard", "values": {}}]}, f)
    open(os.path.join(old, "A02 Psybient.pdf"), "wb").write(b"%PDF-1.4 ")
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(tmp_path / "nocard"),
              "update_check": "manual"})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    yield w
    w.close()


def test_kits_is_on_the_rail_between_patches_and_samples(win):
    w = win
    order = [getattr(w, f"rail_{k}").text() for k in ("songs", "patterns", "patches", "kits", "samples")]
    assert order == ["SONGS", "PATTERNS", "PATCHES", "KITS", "SAMPLES"]
    ys = [getattr(w, f"rail_{k}").mapTo(w, getattr(w, f"rail_{k}").rect().topLeft()).y()
          for k in ("patches", "kits", "samples")]
    assert ys == sorted(ys)                                   # KITS really is between them on screen


def test_the_old_kits_move_in_and_open(win):
    w = win
    app = QApplication.instance()
    root = w.settings["studio_root"]
    assert not os.path.isdir(move.old_dir(root))              # moved at start-up, before anything read either folder
    w.show_section("kits")
    app.processEvents()
    kw = w.kits
    assert w.sections.currentWidget() is kw
    labels = {k.label for k in kw.kits}
    assert "A02 Psybient" in labels and len(labels) == 7      # the one that moved, plus the six seeded
    psy = next(k for k in kw.kits if k.label == "A02 Psybient")
    assert psy.kind == "ai" and psy.who == "Claude" and psy.kid == "PASY001"
    assert os.path.isfile(os.path.join(psy.folder, "A02 Psybient.pdf"))     # its guide came with it
    kw.show_kit(psy)
    assert kw.center.currentIndex() == 1 and kw.view.kit.slot == "A02"


def test_the_rail_marks_kits_when_you_are_in_it(win):
    from sm.ui import style
    w = win
    app = QApplication.instance()
    w.show_section("kits"); app.processEvents()
    sel = style.grey("select", dark=False)
    assert sel in w.rail_kits.styleSheet() and w.rail_kits.isChecked()
    assert sel not in w.rail_songs.styleSheet()


def test_the_list_filters_by_what_you_pick(win):
    w = win
    app = QApplication.instance()
    w.show_section("kits"); app.processEvents()
    kw = w.kits
    assert len(kw.rows) == 7
    kw.scope = {"smart": "ai"}; kw.refresh()
    assert len(kw.rows) == 7                                  # they are all Claude's to begin with
    kw.scope = {"smart": "user"}; kw.refresh()
    assert kw.rows == []
    K.save(K.Kit("H01", "Mine", "psy chill", tracks=[]), kw.root, kind="user")
    kw.scan()
    kw.scope = {"smart": "user"}; kw.refresh()
    assert [k.label for k in kw.rows] == ["H01 Mine"] and kw.rows[0].kid.endswith("SY001") is False
    kw.scope = {"synth": "syntakt", "bank": "A"}; kw.refresh()
    assert len(kw.rows) == 6 and all(k.slot[0] == "A" for k in kw.rows)
    kw.scope = {}; kw.search.setText("psybient"); kw.refresh()
    assert [k.label for k in kw.rows] == ["A02 Psybient"]
