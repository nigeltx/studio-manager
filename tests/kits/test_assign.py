"""Which slot a kit lives in, and which genre it is for (1.16, Nigel 1 Dec 2026: "how do i indicate to the app
which syntakt slots are assigned to which genre").

Both are in the kit's own kit.json, and the slot is its folder name too, so the two must never disagree.
"""
from __future__ import annotations

import json
import os

import pytest

from sm import genres
from sm.kits.library import kits as K
from sm.kits.library import layout as L


def _kit(root, slot, name, genre="", kind="user"):
    k = K.Kit(slot, name, genre, tracks=[{"track": 1, "voice": "Kick", "machine": "BD Hard", "values": {}}])
    K.save(k, root, kind=kind)
    return k


def test_a_kit_moves_slot_and_its_folder_follows(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    k = _kit(root, "H01", "My Kit", "psy chill")
    old_folder = k.folder
    said = K.retune(k, root, slot="H05", others=K.scan(root))
    assert "moved to H05" in said and k.slot == "H05"
    assert not os.path.isdir(old_folder)
    assert os.path.isdir(os.path.join(L.user_dir(root, "syntakt"), "H05 My Kit"))
    with open(os.path.join(k.folder, "kit.json"), encoding="utf-8") as f:
        assert json.load(f)["slot"] == "H05"          # the file and the folder say the same thing
    assert [x.slot for x in K.scan(root)] == ["H05"]


def test_a_kit_takes_a_genre_and_the_mapping_follows(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    k = _kit(root, "H01", "My Kit")
    assert not k.code
    said = K.retune(k, root, code="PC", others=K.scan(root))
    assert "set to Psy › Chill" in said[0]
    found = K.scan(root)
    names, by_genre = K.genre_kits(found)
    assert by_genre["psy chill"] == "H01" and names["H01"] == "My Kit"
    genres.set_kits(names, by_genre)
    assert genres.kit_for("psy chill") == "H01"       # which is what a song card and a pattern ask


def test_a_slot_another_kit_has_is_refused(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    mine = _kit(root, "H01", "Mine")
    _kit(root, "H02", "Yours")
    with pytest.raises(ValueError, match="already Yours"):
        K.retune(mine, root, slot="H02", others=K.scan(root))
    assert mine.slot == "H01" and os.path.isdir(mine.folder)      # nothing moved


def test_a_slot_that_is_not_a_slot_is_refused(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    k = _kit(root, "H01", "Mine")
    for bad in ("J01", "H17", "H00", "hello", ""):
        with pytest.raises(ValueError):
            K.retune(K.Kit(bad, "x"), root, slot=bad)
    assert k.slot == "H01"


def test_who_else_wants_this_genre(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    a = _kit(root, "A03", "Psychill", "psy chill", kind="ai")
    mine = _kit(root, "H01", "Mine", "psy chill")
    found = K.scan(root)
    assert K.genre_clash(mine, "PC", found) == "A03 Psychill"     # the lowest slot is the one that is used
    assert K.genre_clash(a, "PC", found) == "H01 Mine"
    assert K.genre_clash(mine, "PT", found) == ""
    assert K.genre_kits(found)[1]["psy chill"] == "A03"


def test_the_kit_page_sets_slot_and_genre(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    from sm.kits.ui.main_window import MainWindow
    root = str(tmp_path / "Kits")
    w = MainWindow(root)
    w.scan()
    mine = _kit(root, "H01", "My Live Kit")
    w.scan()
    kit = next(k for k in w.kits if k.label == "H01 My Live Kit")
    w.show_kit(kit)
    kv = w.view
    assert kv.slot_box.currentText() == "H01"
    assert "no genre yet" in kv.where_lbl.text()

    kv.slot_box.setCurrentText("H04")
    kv.fam_box.setCurrentIndex(kv.fam_box.findData("P"))
    kv.sub_box.setCurrentIndex(kv.sub_box.findData("PC"))
    kv.assign()
    app.processEvents()
    assert "moved to H04" in kv.status.text() and "Psy › Chill" in kv.status.text()
    again = next(k for k in w.kits if k.kid == kit.kid)
    assert again.slot == "H04" and again.code == "PC"
    assert os.path.isdir(os.path.join(L.user_dir(root, "syntakt"), "H04 My Live Kit"))

    w.show_kit(again)
    assert "already goes to" in kv.where_lbl.text()       # A03 Psychill is the seeded kit for Psy › Chill
    w.deleteLater()
