"""1.67: the Iridium in the window, end to end - a song copy, Sync 7000s twice (the second taking a change made on
the instrument back in), Send to the Iridium and Imported, and Restore a factory slot - through the real Patches
window, the real Studio and Nigel's own factory files. Screenshots of each dialog go to $SM_SHOTS when it is set.
"""
import os
import shutil
import time

import pytest
from PySide6.QtWidgets import QApplication

from sm.patches.library import iridium as I
from tests.conftest import make_song, make_studio

DATA = os.path.join(os.path.dirname(__file__), "patches", "data", "iridium")
SHOTS = os.environ.get("SM_SHOTS", "")


def shot(widget, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        widget.show(); QApplication.instance().processEvents()
        widget.grab().save(os.path.join(SHOTS, name + ".png"))


@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (k.get("text", "") or a[-1], True)))
    monkeypatch.setattr(QDialog, "exec", lambda self: 0)            # each dialog is driven by the test itself
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    root = make_studio(str(tmp_path / "Studio"))
    fac = os.path.join(root, "Patches", "Iridium", "Sources", "Factory", "Iridium_Factories", "Patches+Samples")
    os.makedirs(fac)
    for f in os.listdir(DATA):
        shutil.copy(os.path.join(DATA, f), os.path.join(fac, f))
    card = tmp_path / "E"; card.mkdir()
    I.claim(str(card))
    monkeypatch.setattr(I, "drives", lambda: [str(card)])
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(s)
    w.show(); app.processEvents()
    yield w, str(card)
    w.close()


def _scan(pw):
    from sm.patches.library.scanner import Scanner
    Scanner(pw.db.path, [(pw.db.setting("library_root"), "library")]).run()
    pw.iridium_apply(); pw.fill_tree(); pw.refresh()


def test_the_iridium_end_to_end(win, monkeypatch):
    from sm.patches.ui import iridium_ui as U
    w, card = win
    st = w.studio
    song = make_song(st, "PT01")
    root = w.settings["studio_root"]
    pw = w._patches_window()
    pw.db.set_setting("library_root", os.path.join(root, "Patches"))
    pw.db.set_setting("reorganize_offered", "1")
    _scan(pw)
    rows = {r["slot"]: r for r in pw.db.slot_rows("iridium")}
    assert set(rows) == {1, 184, 202, 403}                   # the factory slots, from the file names
    shot(pw, "patches-window")
    import inspect
    assert "self.iridium_menu(" in inspect.getsource(pw._fill_synths_menu)
    from PySide6.QtWidgets import QMenu
    sub = QMenu()                                             # Synths ▾ › Iridium is built without a device
    pw.iridium_menu(sub)
    texts = [a.text() for a in sub.actions()]
    assert "Sync 7000s…" in texts and "Restore factory slots…" in texts and "7000s not synced yet" in texts

    # a song copy, renamed on its first layer and put in bank Songs
    from sm.patches.library import ids as pids
    row = dict(pw.db.q("SELECT hash, synth, name, kind FROM patch WHERE name='BT Sabers of Sinai'")[0])
    pr = pw.db.q("SELECT code, num FROM pid WHERE hash=?", (row["hash"],))[0]
    row["pid"] = pids.fmt(pr["code"], pr["num"])
    assert pw.make_song_copy(row, "PT01") == "PT01"
    line = next(x for x in song.sounds() if x["synth"] == "iridium")
    assert st.patch(line["origin"])["name"] == "PT01"

    # Sync 7000s, the first time: nothing exported, the 7000s said to be empty
    dlg = U.SyncDialog(pw, pw.db, pw.db.setting("library_root"), card, songs=pw.songs)
    shot(dlg, "sync-no-export")
    assert not dlg.go.isEnabled()
    dlg._nothing()
    assert [c.what for c in dlg.plan] == ["from app"] and dlg.go.isEnabled()
    shot(dlg, "sync-first")
    dlg._write()
    on_card = os.listdir(os.path.join(card, I.HOME, I.SYNC_DIR))
    assert on_card == ["07000-PT01.qpat"]
    pw.iridium_apply()
    st.patches = __import__("sm.patches.library.index", fromlist=["build"]).build(pw.db)
    assert st.slot_of(line) == [0, 7000]                     # the card now says where the song's sound is

    # PT01 is changed on the instrument, and an export comes back on the card
    time.sleep(0.05)
    exp = os.path.join(card, "EXPORT", "export-001"); os.makedirs(exp)
    with open(os.path.join(DATA, "00001-Distant Galaxies Wheel 3.qpat"), "rb") as f:
        changed = I.rename(f.read(), "PT01", "Songs")
    open(os.path.join(exp, "07000-PT01.qpat"), "wb").write(changed)
    os.utime(exp, (time.time() + 5, time.time() + 5))
    dlg = U.SyncDialog(pw, pw.db, pw.db.setting("library_root"), card, songs=pw.songs)
    assert [c.what for c in dlg.plan] == ["from iridium"]
    shot(dlg, "sync-from-iridium")
    old = line["hash"]
    dlg._write()
    assert dlg.took_in == 1 and dlg.replaced == {old: I.sha(changed)}
    pw.songs.replaced(dlg.replaced)
    _scan(pw)
    assert line["hash"] == I.sha(changed)                     # the card follows the new version
    songs_dir = os.path.join(root, "Patches", "Iridium", "Songs")
    files = [f for _, _, fs in os.walk(songs_dir) for f in fs]
    assert files == ["PT01.qpat"]                             # the old copy is in the library's trash, not beside it
    # the same export again says nothing about the Iridium now
    dlg = U.SyncDialog(pw, pw.db, pw.db.setting("library_root"), card, songs=pw.songs)
    assert dlg.plan == [] and not dlg.go.isEnabled()

    # Send to the Iridium, then Imported
    gal = dict(pw.db.q("SELECT hash, name FROM patch WHERE name='Roslin Pad'")[0])
    gal["data"] = pw.db.one("SELECT data FROM patch WHERE hash=?", (gal["hash"],))
    dlg = U.SendDialog(pw, pw.db, pw.db.setting("library_root"), card, [gal])
    assert dlg.start.value() == 1300 and [p["file"] for p in dlg.plan] == ["01300-Roslin Pad.qpat"]
    shot(dlg, "send")
    dlg._write()
    assert os.listdir(os.path.join(card, I.HOME, I.OUTGOING)) == ["01300-Roslin Pad.qpat"]
    imp = U.ImportedDialog(pw, pw.db, pw.db.setting("library_root"))
    imp.spins[0].setValue(1301)                               # the Iridium put it one along
    shot(imp, "imported")
    imp._record()
    pw.iridium_apply()
    assert [r["place"] for r in pw.db.slots_of(gal["hash"])] == ["184", "1301"]

    # Restore a factory slot
    monkeypatch.setattr(U.QInputDialog, "getText", staticmethod(lambda *a, **k: ("202", True)))
    pw.iridium_restore()
    assert "00202-BT Sabers of Sinai.qpat" in os.listdir(os.path.join(card, I.HOME, I.OUTGOING))

    # Get from the card: the export's file is in the library already, and its slot is recorded
    get = U.GetDialog(pw, pw.db, pw.db.setting("library_root"), card)
    shot(get, "get-from-card")
    assert not any(cb.isChecked() for cb in get.ticks)


def test_targets_iridium_shows_the_slot_and_sorts_by_it(win):
    """1.67.1, Nigel: the patches shown under target for the iridium must show the slot number."""
    from sm.patches.library import iridium as I2
    from sm.patches.ui.models import C_SLOT, COLUMNS
    w, card = win
    pw = w._patches_window()
    pw.db.set_setting("library_root", os.path.join(w.settings["studio_root"], "Patches"))
    _scan(pw)
    rec = I2.load(pw.db.setting("library_root"))
    h = pw.db.one("SELECT hash FROM patch WHERE name='Roslin Pad'")
    I2.mark(rec, 1301, h, "Roslin Pad")
    I2.save(pw.db.setting("library_root"), rec)
    pw.iridium_apply(); pw.fill_tree()
    it = next(pw.tree.topLevelItem(i) for i in range(pw.tree.topLevelItemCount())
              if pw.tree.topLevelItem(i).text(0).startswith("TARGETS"))
    node = next(it.child(i) for i in range(it.childCount()) if it.child(i).text(0).startswith("IRIDIUM"))
    pw.tree.setCurrentItem(node)
    QApplication.instance().processEvents()
    assert COLUMNS[C_SLOT] == "Slot"
    shown = [(pw.proxy.index(r, C_SLOT).data(), pw.proxy.index(r, 2).data()) for r in range(pw.proxy.rowCount())]
    assert shown == [("1", "Distant Galaxies Wheel 3"), ("184, 1301", "Roslin Pad"), ("202", "BT Sabers of Sinai"),
                     ("403", "PPG And Some WMF")]
    assert pw.table.horizontalHeader().visualIndex(C_SLOT) == 2           # beside the name, not off the edge
    shot(pw, "targets-iridium")


def test_slot_text_helpers():
    from sm.patches.ui.iridium_ui import parse_slots, runs_of
    assert parse_slots("202, 1100-1102;7") == [7, 202, 1100, 1101, 1102]
    assert runs_of([202, 203, 204, 900]) == [(202, 204), (900, 900)]
    with pytest.raises(ValueError):
        parse_slots("abc")


def test_factory_slots_are_locked_against_overwrite(win):
    from sm.patches.ui import iridium_ui as U
    w, card = win
    root = w.settings["studio_root"]
    pw = w._patches_window()
    pw.db.set_setting("library_root", os.path.join(root, "Patches"))
    _scan(pw)
    r = dict(pw.db.q("SELECT hash, name, data FROM patch WHERE name='Roslin Pad'")[0])
    dlg = U.SendDialog(pw, pw.db, pw.db.setting("library_root"), card, [r])
    dlg.start.setValue(202); dlg.over.setChecked(True)
    assert not dlg.go.isEnabled() and "factory" in dlg.warn.text()
    dlg.over.setChecked(False)                       # without overwrite the Iridium passes over a taken slot
    assert dlg.go.isEnabled() and dlg.plan[0]["slot"] == 203


def test_dark_mode_rows_are_dark_greys(win):
    """1.67.1, Nigel: the alternating rows have too much contrast in dark mode - dark grey, matching the system,
    not white. Both the stripe and the "on the synth" shade (every row under TARGETS › IRIDIUM) were light."""
    from PySide6.QtGui import QColor, QPalette
    from sm.patches.ui import theme
    from sm.patches.ui.models import picked_bg
    from sm.ui.style import no_blue
    app = QApplication.instance()
    keep = QPalette(app.palette())
    try:
        pal = QPalette(app.palette())
        for role, c in ((QPalette.Window, "#202020"), (QPalette.Base, "#1c1c1c"), (QPalette.Text, "#ffffff"),
                        (QPalette.WindowText, "#ffffff")):
            pal.setColor(role, QColor(c))
        app.setPalette(pal)
        no_blue(app)
        stripe = app.palette().color(QPalette.AlternateBase)
        on = picked_bg()
        for c in (stripe, on):
            assert c.red() == c.green() == c.blue() and c.lightness() < 70, c.name()
        assert stripe.lightness() > 0x1c and on.lightness() > stripe.lightness()
        w, card = win
        pw = w._patches_window()
        pw.db.set_setting("library_root", os.path.join(w.settings["studio_root"], "Patches"))
        _scan(pw)
        it = next(pw.tree.topLevelItem(i) for i in range(pw.tree.topLevelItemCount())
                  if pw.tree.topLevelItem(i).text(0).startswith("TARGETS"))
        pw.tree.setCurrentItem(next(it.child(i) for i in range(it.childCount())
                                    if it.child(i).text(0).startswith("IRIDIUM")))
        QApplication.instance().processEvents()
        from PySide6.QtCore import Qt
        bg = pw.proxy.index(0, 2).data(Qt.BackgroundRole)
        assert bg.lightness() < 70
        assert pw.proxy.index(0, 2).data(Qt.ForegroundRole) is None       # the system's own light text
        shot(pw, "targets-iridium-dark")
        assert theme.picked() == on.name()
    finally:
        app.setPalette(keep)
