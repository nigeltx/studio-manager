"""Effects (1.62, spec section 30): the library, the card's lines, the song sheet's page, Delete and Change genre —
driven through the real window wherever a window is involved."""
from __future__ import annotations

import json
import os

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from tests.conftest import make_studio
from sm.effects import devices as DV
from sm.effects import library as L


# ------------------------------------------------------------------------------------------------ the library
def test_five_devices_with_studio_defaults(tmp_path):
    lib = L.Library(str(tmp_path))
    assert [d.code for d in lib.devices] == ["JU", "MR", "SL", "MX", "CQ"]
    for d in lib.devices:
        s = lib.defaults[d.code]
        assert os.path.isfile(s.path) and s.sid == f"{d.code}000"
    mr = lib.defaults["MR"]
    assert mr.get("Mix") == "5:00" and mr.get("MIDI channel") == "16"     # Setup Guide chapter 7
    assert "Mod rate L" in lib.not_noted(mr)                               # never guessed
    assert lib.defaults["JU"].get("D-C-V") == "12:00"          # in line since 21 Dec
    assert lib.defaults["CQ"].get(DV.cq_key("CHORUS", "To delay")) == "−∞"


def test_every_builtin_definition_is_valid():
    for d in DV.builtin():
        assert DV.check(d) == "", d.name


def test_song_copy_is_a_full_copy_and_follows_nothing(tmp_path):
    lib = L.Library(str(tmp_path))
    c = lib.make_song_copy(lib.defaults["MR"], "PG04", "PG04 Ember Gate")
    assert c.path.endswith(os.path.join("Meraki", "Songs", "PG04 Ember Gate", "PG04.json"))
    assert "id" not in c.d                                  # the ID is the FILE name, so regenre can rename it
    c.values["Tone"] = "1:00"; c.save()
    base = lib.defaults["MR"]; base.values["Mix"] = "4:00"; base.save()
    lib.scan()
    c = lib.song_copy("MR", "PG04")
    assert c.get("Mix") == "5:00"                           # the default changing does not reach a copy
    assert set(lib.differs(c)) == {"Tone", "Mix"}
    assert lib.default_moved(c) == ["Mix"]
    with pytest.raises(FileExistsError):
        lib.make_song_copy(lib.defaults["MR"], "PG04", "PG04 Ember Gate")


def test_your_own_settings_take_numbers_that_are_never_reused(tmp_path):
    lib = L.Library(str(tmp_path))
    a = lib.save_as(lib.defaults["SL"], "Big hall")
    b = lib.save_as(lib.defaults["SL"], "Small room")
    assert (a.sid, b.sid) == ("SL001", "SL002")
    os.replace(b.path, b.path + ".gone")                    # as if it went to the trash
    lib.scan()
    assert lib.save_as(lib.defaults["SL"], "Plate").sid == "SL003"


def test_for_song_falls_back_to_the_default(tmp_path):
    lib = L.Library(str(tmp_path))
    assert lib.for_song({"MR": "song"}, "MR", "PG04").kind == "default"     # says song, has none
    mine = lib.save_as(lib.defaults["MR"], "Slapback")
    assert lib.for_song({"MR": mine.sid}, "MR", "PG04").sid == mine.sid


def test_fx_unit_values_are_kept_when_the_model_changes(tmp_path):
    lib = L.Library(str(tmp_path))
    s = lib.save_as(lib.defaults["CQ"], "Test")
    s.values["FX 1 · Model"] = "Space Verb"
    s.values["FX 1 · Space Verb · Decay Time"] = "2.4 s"
    keys = {c["key"] for c in DV.shown(s.device, s.values)}
    assert "FX 1 · Space Verb · Decay Time" in keys and "FX 1 · Echo · Intensity" not in keys
    s.values["FX 1 · Model"] = "Echo"
    keys = {c["key"] for c in DV.shown(s.device, s.values)}
    assert "FX 1 · Space Verb · Decay Time" not in keys
    assert s.values["FX 1 · Space Verb · Decay Time"] == "2.4 s"


def test_a_device_of_his_own_needs_no_release(tmp_path):
    root = L.effects_root(str(tmp_path))
    dev = DV.Device({"device": "Big Muff", "code": "BM", "role": "fuzz",
                     "controls": [{"name": "Sustain"}, {"name": "Tone"},
                                  {"name": "Mode", "kind": "switch", "positions": ["Normal", "Tone bypass"]}]})
    DV.save_user(root, dev)
    lib = L.Library(str(tmp_path))
    assert lib.device("BM") is not None and lib.defaults["BM"].values == {}
    fixed = DV.Device({**DV.builtin()[1].d, "note": "corrected"})     # his Meraki wins over the built-in
    DV.save_user(root, fixed)
    assert L.Library(str(tmp_path)).device("MR").note == "corrected"


def test_a_bad_definition_is_named_not_half_read(tmp_path):
    root = L.effects_root(str(tmp_path))
    os.makedirs(DV.devices_dir(root))
    with open(os.path.join(DV.devices_dir(root), "XX.json"), "w") as f:
        json.dump({"device": "Bad", "code": "x1", "controls": []}, f)
    lib = L.Library(str(tmp_path))
    assert lib.device("X1") is None and any("XX.json" in p for p in lib.problems)


# ------------------------------------------------------------------------------------------------ the window
@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    from sm.studio import open_studio
    root = make_studio(str(tmp_path / "Studio"))
    from sm.samples.library import layout
    layout.make_library(os.path.join(root, "Samples"))
    open_studio(root).new_song("PC", "Velvet Dusk").save()
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(tmp_path / "nocard"),
              "update_check": "manual"})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    yield w
    w.close()


def open_card(w, sid):
    w._go_song(sid)
    QApplication.processEvents()
    assert w.card.card is not None and w.card.card.sid == sid


def test_card_lines_make_song_copy_and_back_to_default(win):
    open_card(win, "PC01")
    assert win.card.fx.rowCount() == 5
    assert win.card.fx.item(1, 0).text() == "Meraki"
    assert win.card.fx.item(1, 1).text() == "Studio default"
    win.card.fx.selectRow(1)
    win.card.fx_copy.click()
    s = win.studio.song("PC01")
    assert s.d["effects"] == {"MR": "song"}
    assert win.card.fx.item(1, 1).text() == "Song copy"
    path = os.path.join(win.settings["studio_root"], "Effects", "Meraki", "Songs")
    assert any(n.startswith("PC01") for n in os.listdir(path))
    win.card.fx.selectRow(1)
    win.card.fx_default.click()
    assert "MR" not in win.studio.song("PC01").d["effects"]


def test_make_song_copy_adopts_a_copy_already_on_drive(win):
    """1.66.1: a song copy put on Drive from elsewhere (ER01's, 17 Dec 2026) while the card's library was already
    read. The button pointed the card at it but never read the folder again, so the line said the copy wasn't
    there."""
    open_card(win, "PC01")
    win.effects_lib()                                     # read before the file arrives, as on Nigel's PC
    folder = os.path.join(win.settings["studio_root"], "Effects", "Meraki", "Songs", "PC01 Glass")
    os.makedirs(folder)
    with open(os.path.join(folder, "PC01.json"), "w", encoding="utf-8") as f:
        json.dump({"values": {"Tone": "10:00"}, "from": "MR000", "format": L.FORMAT, "device": "MR"}, f)
    win.card.fx.selectRow(1)
    win.card.fx_copy.click()
    assert win.card.fx.item(1, 1).text() == "Song copy"
    assert win.effects_lib().song_copy("MR", "PC01").get("Tone") == "10:00", "his copy, not a new one"


def test_effects_section_opens_on_the_rail_and_edits_save(win):
    win.show_section("effects")
    QApplication.processEvents()
    assert win._section_on_screen() == "effects" and win.rail_effects.isChecked()
    e = win.effects
    e.show_setting("MR")
    assert e.selected().kind == "default"
    e.editor._changed("Mod rate L", "10:00")
    assert L.Library(win.settings["studio_root"]).defaults["MR"].get("Mod rate L") == "10:00"


def test_song_copy_from_the_section_points_the_card(win, monkeypatch):
    win.show_section("effects")
    e = win.effects
    e.show_setting("SL")
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **k: (a[3][0], True)))
    songs = e.hooks.songs()
    s = e.make_song_copy(sid="PC01")
    assert s is not None and s.kind == "song"
    assert win.studio.song("PC01").d["effects"]["SL"] == "song"
    assert songs


def test_song_sheet_has_an_effects_page(win, tmp_path):
    open_card(win, "PC01")
    win.card.fx.selectRow(1)
    win.card.fx_copy.click()
    lib = win.effects_lib()
    c = lib.song_copy("MR", "PC01")
    c.values["Tone"] = "1:00"; c.save()
    from sm import sheet
    html = sheet.build_html(win.studio.song("PC01"), win.studio, lib)
    assert "page-break-before:always" in html and "— Effects" in html
    assert "<b>1:00</b></td><td align='right' class='was'>12:00</td>" in html   # differs: bold, default in grey
    assert sheet.BOX in html                                               # not noted prints a box
    assert "X (vibrato)" in html                                           # Slöer's X says what it does
    path = sheet.write_pdf(win.studio.song("PC01"), win.studio, str(tmp_path / "s.pdf"), effects=lib)
    assert os.path.getsize(path) > 1000


def test_delete_song_takes_its_effects_copies(win):
    open_card(win, "PC01")
    win.card.fx.selectRow(0)
    win.card.fx_copy.click()
    from sm import deletion as D
    s = win.studio.song("PC01")
    plan = D.plan_song(win.settings["studio_root"], s.sid, s.label, s.folder)
    assert any(i.what == "Effects (Julianna)" and i.ok for i in plan.items)


def test_change_genre_carries_the_copies(win):
    from sm import regenre
    open_card(win, "PC01")
    win.card.fx.selectRow(2)
    win.card.fx_copy.click()
    s = win.studio.song("PC01")
    p = regenre.plan(win.studio, s, "PT")
    regenre.run(win.studio, p)
    lib = L.Library(win.settings["studio_root"])
    assert lib.song_copy("SL", p.new_id) is not None and lib.song_copy("SL", "PC01") is None


def test_devices_dialog_saves_his_own_definition(tmp_path):
    app = QApplication.instance() or QApplication([])
    from sm.effects.devices_ui import DevicesDialog
    d = DevicesDialog(None, str(tmp_path))
    d._new()
    d.name.setText("Big Muff"); d.code.setText("bm"); d.role.setText("fuzz")
    d._add()
    d.table.item(0, 0).setText("Sustain")
    d._save()
    app.processEvents()
    lib = L.Library(str(tmp_path))
    assert lib.device("BM") is not None and lib.device("BM").keys() == ["Sustain"]
    assert os.path.isfile(os.path.join(DV.devices_dir(lib.root), "BM.json"))


def test_retire_a_device_and_bring_it_back(tmp_path, monkeypatch):
    """1.69 (spec 33.5): a retired device leaves the card, the list and the sheet; every setting stays on Drive and
    Bring back puts them all back. Its song copies still move with the song (songcopies reads all_devices)."""
    app = QApplication.instance() or QApplication([])
    from sm.effects.devices_ui import DevicesDialog
    lib = L.Library(str(tmp_path))
    c = lib.make_song_copy(lib.defaults["MR"], "PG04", "PG04 Ember Gate")
    mine = lib.save_as(lib.defaults["MR"], "Wide")
    d = DevicesDialog(None, str(tmp_path))
    d.list.setCurrentRow([x.code for x in d.devices].index("MR"))
    assert d.retire.text() == "Retire"
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    d._retire()
    assert "retired" in d.list.currentItem().text() and d.retire.text() == "Bring back"
    lib.scan()
    assert [x.code for x in lib.devices] == ["JU", "SL", "MX", "CQ"]
    assert "MR" in [x.code for x in lib.all_devices]
    assert os.path.isfile(c.path) and os.path.isfile(mine.path) and os.path.isfile(lib.defaults["MR"].path)
    assert lib.song_copy("MR", "PG04") is not None                  # still read, for a genre change to move
    card = type("Card", (), {"d": {"effects": {"MR": "song"}}, "sid": "PG04"})()
    assert [x["code"] for x in L.card_lines(lib, card)] == ["JU", "SL", "MX", "CQ"]     # off the song card
    d._retire()                                                     # Bring back
    lib.scan()
    assert [x.code for x in lib.devices] == ["JU", "MR", "SL", "MX", "CQ"]
    assert lib.song_copy("MR", "PG04").path == c.path
