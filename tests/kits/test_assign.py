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


# ---------------------------------------------------------------- renaming (1.17.1)
def test_a_kit_is_renamed_and_its_folder_and_guide_follow(tmp_path):
    """Nigel, 1 Dec 2026: "how do i rename a kit". The name is in kit.json and in the folder name, and the
    guide is named after the kit, so all three move together."""
    root = str(tmp_path / "Kits")
    L.make_library(root)
    k = _kit(root, "H01", "My Kit", "psy chill")
    open(os.path.join(k.folder, "H01 My Kit.pdf"), "wb").write(b"%PDF-1.4 ")
    open(os.path.join(k.folder, "notes.pdf"), "wb").write(b"%PDF-1.4 ")
    said = K.retune(k, root, name="Warehouse", others=K.scan(root))
    assert said == ["renamed to Warehouse"]
    folder = os.path.join(L.user_dir(root, "syntakt"), "H01 Warehouse")
    assert k.folder == folder and os.path.isdir(folder)
    assert os.path.isfile(os.path.join(folder, "H01 Warehouse.pdf"))      # the guide came along
    assert os.path.isfile(os.path.join(folder, "notes.pdf"))              # a PDF that isn't ours is left alone
    with open(os.path.join(folder, "kit.json"), encoding="utf-8") as f:
        assert json.load(f)["name"] == "Warehouse"
    again = K.scan(root)[0]
    assert again.name == "Warehouse" and again.kid == k.kid              # the same kit, with the same ID


def test_renaming_and_moving_at_once(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    k = _kit(root, "H01", "My Kit")
    said = K.retune(k, root, slot="H07", name="Warehouse", code="PC", others=K.scan(root))
    assert said == ["renamed to Warehouse", "moved to H07", "set to Psy › Chill"]
    assert os.path.isdir(os.path.join(L.user_dir(root, "syntakt"), "H07 Warehouse"))
    assert [(x.slot, x.name, x.code) for x in K.scan(root)] == [("H07", "Warehouse", "PC")]


def test_a_name_that_would_collide_is_refused(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    mine = _kit(root, "H01", "Mine")
    os.makedirs(os.path.join(L.user_dir(root, "syntakt"), "H01 Taken"))
    with pytest.raises(ValueError, match="already a folder"):
        K.retune(mine, root, name="Taken", others=K.scan(root))
    assert mine.name == "Mine" and os.path.isdir(mine.folder)        # nothing moved, nothing written


def test_a_name_a_folder_cannot_have_is_refused(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    k = _kit(root, "H01", "Mine")
    with pytest.raises(ValueError, match="can't have"):
        K.retune(k, root, name="??///", others=K.scan(root))
    assert k.name == "Mine"


def test_the_kit_page_renames(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    said = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: said.append(a[2])))
    from sm.kits.ui.main_window import MainWindow
    root = str(tmp_path / "Kits")
    w = MainWindow(root)
    w.scan()
    _kit(root, "H01", "My Live Kit")
    w.scan()
    kit = next(k for k in w.kits if k.slot == "H01")
    w.show_kit(kit)
    kv = w.view
    assert kv.name_box.text() == "My Live Kit"

    kv.name_box.setText("Warehouse")
    kv.assign()
    app.processEvents()
    assert "renamed to Warehouse" in kv.status.text()
    assert os.path.isdir(os.path.join(L.user_dir(root, "syntakt"), "H01 Warehouse"))

    # a name already taken is refused, and the box goes back to what the kit really is
    _kit(root, "H02", "Taken")
    w.scan()
    kit = next(k for k in w.kits if k.slot == "H01")
    w.show_kit(kit)
    os.makedirs(os.path.join(L.user_dir(root, "syntakt"), "H01 Taken"), exist_ok=True)
    kv.name_box.setText("Taken")
    kv.assign()
    assert said and "already a folder" in said[0]
    assert kv.name_box.text() == "Warehouse"
    w.deleteLater()


# ---------------------------------------------------------------- TARGETS banks (1.17.2)
def test_a_bank_is_named_after_the_kits_in_it(tmp_path):
    """Nigel, 1 Dec 2026: "Other slots under syntakt in kits should also be under their genres". A bank's name
    comes from the genres of the kits actually in it, so a kit in D or E is under its genre like the rest."""
    root = str(tmp_path / "Kits")
    L.make_library(root)
    _kit(root, "A01", "Psydub", "psy dub")
    _kit(root, "D01", "Dutch Electro", "electro dutch")
    _kit(root, "E01", "Bigbeat", "")                      # no genre at all
    _kit(root, "G01", "Oddity", "dance bigbeat")          # a genre the list hasn't been told about yet
    _kit(root, "F01", "Mixed A", "psy chill")
    _kit(root, "F02", "Mixed B", "idm ambient")
    found = K.scan(root)
    banks = {letter: label for letter, label, _ in K.banks_in_use(found)}
    assert banks["A"] == "Psy"
    assert banks["D"] == "Electro"                        # not "Other slots" any more
    assert banks["E"] == "E"                              # no genre, and E never had a name: just its letter
    assert banks["G"] == "Dance"                          # a genre the list doesn't know still says what it is
    assert banks["F"] == "Psy, IDM"                       # a bank of two genres says both
    assert list(banks) == ["A", "D", "E", "F", "G"]       # only banks that have kits, in order


def test_an_empty_bank_keeps_the_name_it_started_with(tmp_path):
    assert K.bank_label("B", []) == "IDM" and K.bank_label("C", []) == "Techno"
    assert K.bank_label("G", []) == "G"                   # one that never had a name


def test_the_targets_tree_puts_every_kit_under_a_bank(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    app = QApplication.instance() or QApplication([])
    from sm.kits.ui.main_window import MainWindow
    root = str(tmp_path / "Kits")
    w = MainWindow(root)
    w.scan()                                              # the six seeded kits, A01-A06 and B01-B02
    _kit(root, "D01", "Dutch Electro", "electro dutch")
    _kit(root, "E01", "Bigbeat", "dance bigbeat")
    w.scan()

    tg = next(w.tree.topLevelItem(i) for i in range(w.tree.topLevelItemCount())
              if w.tree.topLevelItem(i).text(0) == "TARGETS")
    syn = tg.child(0)
    rows = [syn.child(i).text(0) for i in range(syn.childCount())]
    assert not any("Other slots" in r for r in rows), rows
    assert any(r.startswith("Electro  D01–D16") for r in rows), rows
    assert any(r.startswith("Psy  A01–A16") for r in rows), rows

    counted = 0
    for i in range(syn.childCount()):
        w.tree.setCurrentItem(syn.child(i)); app.processEvents()
        counted += len(w.rows)
    assert counted == len(w.kits)                         # every kit is under exactly one bank
    w.deleteLater()
