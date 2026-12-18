"""1.67: the Iridium in the window, end to end - a song copy, Sync 7000s twice (the second taking a change made on
the instrument back in), Send to the Iridium and Imported, and Restore a factory slot - through the real Patches
window, the real Studio and Nigel's own factory files. Screenshots of each dialog go to $SM_SHOTS when it is set.
"""
import os
import shutil
import time

import pytest
from PySide6.QtWidgets import QApplication

from sm.instruments.iridium import card as I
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
    from sm.instruments.iridium import window as U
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
    from PySide6.QtWidgets import QMenu
    menus = {}
    for key in ("take5", "sub37", "deluge", "iridium"):   # 1.68: one menu per synth, built without a device
        menus[key] = QMenu()
        pw._fill_synth_menu(key, menus[key])
    texts = {k: [a.text() for a in m.actions() if a.text()] for k, m in menus.items()}
    for k in texts:                                       # the same reads, in the same place, on every synth
        assert texts[k][:3] == ["Get from synth…", "Mark factory presets…", "Back up…"], k
    assert texts["iridium"][3] == "Update the slot list" and texts["take5"][3] == "Update the slot list"
    for t in ("Sync song presets…", "Restore factory presets…", "Song presets not synced yet",
              "Factory presets not marked yet", "Show the loaded preset (USB)"):
        assert t in texts["iridium"], t
    assert "Request a preset…" in texts["sub37"] and "Randomize…" in texts["take5"]
    assert "Check the connection…" in texts["deluge"]
    assert [b.text() for b in pw.pills.values()] == ["○ Take 5 ▾", "○ Sub 37 ▾", "○ Deluge ▾", "● Iridium ▾"] or \
        [b.text()[2:] for b in pw.pills.values()] == ["Take 5 ▾", "Sub 37 ▾", "Deluge ▾", "Iridium ▾"]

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
    dlg._nothing()   # There are no song presets yet
    assert [c.what for c in dlg.plan] == ["from app"] and dlg.go.isEnabled()
    shot(dlg, "sync-first")
    dlg._write()
    on_card = os.listdir(os.path.join(card, I.SYNC_DIR))
    assert on_card == ["07000-PT01.qpat"]
    pw.iridium_apply()
    st.patches = __import__("sm.patches.library.index", fromlist=["build"]).build(pw.db)
    assert st.slot_of(line) == [0, 7000]                     # the card now says where the song's sound is

    # PT01 is changed on the instrument, and an export comes back on the card
    time.sleep(0.05)
    exp = os.path.join(card, I.FROM_SONGS, "export-001"); os.makedirs(exp)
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

    # 1.68.4: no Send and no Imported - song presets go by Sync, factory ones by Restore
    assert not [t for t in texts["iridium"] if t.startswith("Send") or t.startswith("Imported")]

    # Restore a factory slot
    monkeypatch.setattr(U.QInputDialog, "getText", staticmethod(lambda *a, **k: ("202", True)))
    pw.iridium_restore()
    assert "00202-BT Sabers of Sinai.qpat" in os.listdir(os.path.join(card, I.OUTGOING))



def test_targets_iridium_shows_the_slot_and_sorts_by_it(win):
    """1.67.1, Nigel: the patches shown under target for the iridium must show the slot number."""
    from sm.instruments.iridium import card as I2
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
    from sm.instruments.iridium.window import parse_slots, runs_of
    assert parse_slots("202, 1100-1102;7") == [7, 202, 1100, 1101, 1102]
    assert runs_of([202, 203, 204, 900]) == [(202, 204), (900, 900)]
    with pytest.raises(ValueError):
        parse_slots("abc")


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


def _export(card, name, files):
    d = os.path.join(card, "EXPORT", name); os.makedirs(d)
    for f, data in files.items():
        open(os.path.join(d, f), "wb").write(data)
    os.utime(d, (time.time() + 10, time.time() + 10))
    return d


def _run_read(pw, card, mode, pick_rel=None):
    from tests.conftest import pump_until
    from sm.instruments.iridium import window as U
    dlg = U.ReadDialog(pw, pw.db, pw.db.setting("library_root"), card, mode, songs=pw.songs)
    if pick_rel:
        dlg.pick.setCurrentIndex(next(i for i in range(dlg.pick.count()) if dlg.pick.itemData(i)["rel"] == pick_rel))
    if mode != "backup":
        dlg._read()
        assert pump_until(QApplication.instance(), lambda: dlg.export is not None, 10)
    shot(dlg, f"read-{mode}")
    dlg._do()
    if mode == "backup":
        assert pump_until(QApplication.instance(), lambda: bool(dlg.said), 10)
    return dlg


def test_reading_the_whole_iridium(win):
    """1.68 (Nigel: the app showed 1,245 and the Iridium holds 3,099): Get from synth, Update the slot list, Back up
    and Mark factory presets, all from an Export of every slot on the card."""
    w, card = win
    pw = w._patches_window()
    root = os.path.join(w.settings["studio_root"], "Patches")
    pw.db.set_setting("library_root", root)
    _scan(pw)
    raw = {f: open(os.path.join(DATA, f), "rb").read() for f in os.listdir(DATA)}
    gal, sab, ppg = (raw["00001-Distant Galaxies Wheel 3.qpat"], raw["00202-BT Sabers of Sinai.qpat"],
                     raw["00403-PPG And Some WMF.qpat"])
    mine, song = I.rename(ppg, "My Lead"), I.rename(gal, "PT01", "Songs")
    # the Iridium now: 184 deleted, a preset of his own at 1300 and a song preset at 7000
    _export(card, "export-001", {"00001-Distant Galaxies Wheel 3.qpat": gal, "00202-BT Sabers of Sinai.qpat": sab,
                                 "00403-PPG And Some WMF.qpat": ppg, "01300-My Lead.qpat": mine, "07000-PT01.qpat": song})
    dlg = _run_read(pw, card, "get")
    assert [x["name"] for x in dlg.items] == ["My Lead", "PT01"]
    assert dlg.kept == 2
    pw.iridium_apply()
    assert {r["slot"] for r in pw.db.slot_rows("iridium")} == {1, 202, 403, 1300, 7000}   # exactly the Iridium
    user = os.path.join(root, "Iridium", "Sources", "User")
    assert any("01300-My Lead.qpat" in fs for _, _, fs in os.walk(user))
    assert any(f == "PT01.qpat" for _, _, fs in os.walk(os.path.join(root, "Iridium", "Songs")) for f in fs)
    # Update the slot list keeps nothing and changes nothing more
    dlg = _run_read(pw, card, "refresh")
    assert dlg.kept == 0 and "5 presets" in dlg.said
    # Back up copies the export whole into Backups, which is never scanned
    dlg = _run_read(pw, card, "backup")
    back = [d for d in os.listdir(os.path.join(root, "Iridium", "Backups"))]
    assert len(back) == 1 and len(os.listdir(os.path.join(root, "Iridium", "Backups", back[0]))) == 5
    # Mark factory presets, from a factory-reset Iridium that holds one factory preset the library hasn't got
    newfac = I.rename(sab, "New Factory Pad")
    _export(card, "export-002", {"00001-Distant Galaxies Wheel 3.qpat": gal, "00184-Roslin Pad.qpat":
                                 raw["00184-Roslin Pad.qpat"], "00202-BT Sabers of Sinai.qpat": sab,
                                 "00403-PPG And Some WMF.qpat": ppg, "00404-New Factory Pad.qpat": newfac})
    rec = I.load(root); rec["sync"] = {"PT01": "x"}; rec["synced_at"] = "then"; I.save(root, rec)
    dlg = _run_read(pw, card, "init", "EXPORT/export-002" if os.sep == "/" else "EXPORT\\export-002")
    assert [x["name"] for x in dlg.items] == ["New Factory Pad"]
    _scan(pw)
    rec = I.load(root)
    assert sorted(int(k) for k in rec["factory"]) == [1, 184, 202, 403, 404] and rec["slots"] == {}
    assert rec["sync"] == {}                              # a reset clears the 7000s: the next sync puts them back
    assert {r["slot"] for r in pw.db.slot_rows("iridium")} == {1, 184, 202, 403, 404}
    assert pw.db.one("SELECT COUNT(*) FROM patch p WHERE p.name='New Factory Pad' AND " + __import__(
        "sm.patches.library.db", fromlist=["FACTORY_SQL"]).FACTORY_SQL) == 1


def test_change_genre_renames_the_iridium_preset_inside(win):
    """1.68.1 (Nigel, of sketch songs: a ZZ that gets its genre): the name the Iridium shows is inside the file, so
    Change genre renames it there too, and the card follows the renamed preset."""
    from sm import regenre
    w, card = win
    st = w.studio
    song = make_song(st, "PT01")
    pw = w._patches_window()
    pw.db.set_setting("library_root", os.path.join(w.settings["studio_root"], "Patches"))
    _scan(pw)
    from sm.patches.library import ids as pids
    row = dict(pw.db.q("SELECT hash, synth, name, kind FROM patch WHERE name='BT Sabers of Sinai'")[0])
    pr = pw.db.q("SELECT code, num FROM pid WHERE hash=?", (row["hash"],))[0]
    row["pid"] = pids.fmt(pr["code"], pr["num"])
    assert pw.make_song_copy(row, "PT01") == "PT01"
    line = next(x for x in song.sounds() if x["synth"] == "iridium")
    p = regenre.plan(st, song, "PC")
    assert p.ok and p.presets and p.presets[0][1:] == ("PT01", p.new_id)
    assert "Iridium preset renamed inside" in p.summary()
    old_hash = line["hash"]
    regenre.run(st, p)
    folder = next(d for what, d in __import__("sm.songcopies", fromlist=["x"]).copy_dirs(
        w.settings["studio_root"], p.new_id) if what == "Patches (Iridium)")
    [f] = os.listdir(folder)
    data = open(os.path.join(folder, f), "rb").read()
    assert f == f"{p.new_id}.qpat" and I.name_of(data) == p.new_id
    assert I.qpat.layers(data)[1].name == "BT Sabers of Sinai"          # the second layer is left alone
    assert line["hash"] == I.sha(data) != old_hash and "origin" not in line
    _scan(pw)
    st.patches = __import__("sm.patches.library.index", fromlist=["build"]).build(pw.db)
    st.follow_ids()
    assert st.patch(line["origin"])["name"] == p.new_id                    # the card finds the renamed preset


def test_presets_under_an_old_song_id_catch_up(win):
    """1.68.2 (Nigel, 17 Dec 2026: *preset zz06 still has its old name*): ZZ06 became ER01 before 1.68.1 renamed
    presets with their song, and Get from synth then filed the Iridium's ZZ06 under Songs › ZZ06, a song with no
    card. The history says where ZZ06 went, so the library copy, Get from synth and Sync song presets all follow."""
    from sm.instruments.iridium import window as U
    w, card = win
    st = w.studio
    song = make_song(st, "PT01")                         # the song ZZ06 became (PT01 stands in for ER01)
    st.journal("change genre", "ZZ06 -> PT01", song.path)
    pw = w._patches_window()
    root = os.path.join(w.settings["studio_root"], "Patches")
    pw.db.set_setting("library_root", root)
    gal = open(os.path.join(DATA, "00001-Distant Galaxies Wheel 3.qpat"), "rb").read()
    zz = I.rename(gal, "ZZ06", "Songs")
    old_dir = os.path.join(root, "Iridium", "Songs", "ZZ06")
    os.makedirs(old_dir)
    open(os.path.join(old_dir, "ZZ06.qpat"), "wb").write(zz)
    _scan(pw)
    ids, cards = pw.songs.id_moves()
    assert ids["ZZ06"] == "PT01" and "PT01" in cards
    assert I.follow_name("ZZ06A", ids, cards) == "PT01A" and I.follow_name("PT01", ids, cards) == ""
    assert I.follow_name("My Lead", ids, cards) == ""
    # the catch-up: renamed inside, moved into PT01's presets, the old folder to the trash, the card line on it
    assert pw.iridium_catch_up() == 1
    assert not os.path.exists(old_dir)
    from sm.patches.library import songcopy
    new = os.path.join(songcopy.folder_for(root, "iridium", "PT01"), "PT01.qpat")
    data = open(new, "rb").read()
    assert I.name_of(data) == "PT01" and I.qpat.layers(data)[0].bank == "Songs"
    assert I.behind(I.app_songs(pw.db, root), ids, cards) == []
    assert pw.iridium_catch_up() == 0                    # nothing behind: says nothing
    assert any(x.get("hash") == I.sha(data) for x in song.sounds())
    # Sync song presets: the Iridium still holds ZZ06 at 7000 - it is PT01's, renamed, and in step with the app
    _export(card, "export-001", {"07000-ZZ06.qpat": zz})
    dlg = U.SyncDialog(pw, pw.db, root, card, songs=pw.songs, moves=pw._id_moves())
    assert [(c.name, c.what) for c in dlg.plan] == [("PT01", "in step")]
    assert "ZZ06 on the Iridium becomes PT01" in dlg.t.item(0, 3).text()
    shot(dlg, "sync-renamed")
    assert I.result_set(dlg.plan) == [("PT01", data)]
    # Get from synth from an Iridium holding a ZZ06A the library has never seen: kept as PT01A, in PT01's presets
    other = I.rename(gal, "ZZ06A", "Songs")
    _export(card, "export-002", {"07000-ZZ06.qpat": zz, "07001-ZZ06A.qpat": other})
    rd = U.ReadDialog(pw, pw.db, root, card, "get", songs=pw.songs, moves=pw._id_moves())
    rd.pick.setCurrentIndex(next(i for i in range(rd.pick.count()) if rd.pick.itemData(i)["rel"].endswith("002")))
    rd._read()
    from tests.conftest import pump_until
    assert pump_until(QApplication.instance(), lambda: rd.export is not None, 10)
    assert [(x["name"], x["was"]) for x in rd.items] == [("PT01A", "ZZ06A")]
    assert "renamed from ZZ06A" in rd.t.item(0, 3).text()
    rd._do()
    assert os.path.isfile(os.path.join(os.path.dirname(new), "PT01A.qpat"))
    assert I.load(root)["slots"]["7001"]["name"] == "ZZ06A"   # the slot list still says what the Iridium holds


def test_sync_without_an_export_when_nothing_changed_on_the_iridium(win):
    """1.68.3 (Nigel: *it identified a song being renamed, but then it doesn't try to send it*): the ALL export was
    spent by the 21:06 sync, so the dialog wanted a new one. When nothing has changed on the Iridium since, the set
    the last sync wrote - still in the card's 7000s folder - stands in for it, and the rename goes out."""
    from sm.instruments.iridium import window as U
    w, card = win
    st = w.studio
    song = make_song(st, "PT01")
    st.journal("change genre", "ZZ06 -> PT01", song.path)
    pw = w._patches_window()
    root = os.path.join(w.settings["studio_root"], "Patches")
    pw.db.set_setting("library_root", root)
    gal = open(os.path.join(DATA, "00001-Distant Galaxies Wheel 3.qpat"), "rb").read()
    zz = I.rename(gal, "ZZ06", "Songs")
    os.makedirs(os.path.join(root, "Iridium", "Songs", "ZZ06"))
    open(os.path.join(root, "Iridium", "Songs", "ZZ06", "ZZ06.qpat"), "wb").write(zz)
    _scan(pw)
    # the 21:06 sync: its set on the card, and the record saying so
    rec = I.load(root)
    I.write_set(card, [("ZZ06", zz)])
    I.after_sync(rec, [("ZZ06", zz)], os.path.join("ALL", "export-001"))
    I.save(root, rec)
    assert pw.iridium_catch_up() == 1
    dlg = U.SyncDialog(pw, pw.db, root, card, songs=pw.songs, moves=pw._id_moves())
    assert dlg.plan == [] and not dlg.same.isHidden() and "Nothing has changed" in dlg.head.text()
    shot(dlg, "sync-no-export")
    dlg._unchanged()
    assert dlg.same.isHidden() and "last sync gave it" in dlg.head.text()
    assert [(c.name, c.what) for c in dlg.plan] == [("PT01", "in step")]
    dlg._write()
    assert [os.path.basename(p) for p in os.listdir(os.path.join(card, I.SYNC_DIR))] == ["07000-PT01.qpat"]
    assert I.load(root)["sync"] == {"PT01": I.sha(I.rename(zz, "PT01"))}
    # a set on the card that no longer matches the record is never taken for the Iridium
    open(os.path.join(card, I.SYNC_DIR, "07001-PT01A.qpat"), "wb").write(I.rename(gal, "PT01A"))
    assert I.last_set(card, I.load(root)) == ""


def test_the_card_layout_and_the_one_time_tidy(win, monkeypatch):
    """1.68.4 (Nigel: *the structure of the iridium card is confusing*): you Import from 1 To Iridium and Export into
    2 From Iridium. A card laid out by 1.67-1.68.3 - his own ALL / FACTORY / SONGS exports at the root, the app's
    7000s and To Iridium under Studio Manager, SM_TRASH at the root - is moved into it once; nothing is deleted, and
    the record's last-sync export follows its folder. A read is never offered the app's own files."""
    from sm.instruments.iridium import window as U
    w, card = win
    pw = w._patches_window()
    root = os.path.join(w.settings["studio_root"], "Patches")
    pw.db.set_setting("library_root", root)
    _scan(pw)
    gal = open(os.path.join(DATA, "00001-Distant Galaxies Wheel 3.qpat"), "rb").read()
    old = {"ALL/export-001/00001-Distant Galaxies Wheel 3.qpat": gal,
           "FACTORY/export-001/00001-Distant Galaxies Wheel 3.qpat": gal,
           "SONGS/export-001/07000-PT01.qpat": I.rename(gal, "PT01"),
           "Studio Manager/7000s/07000-PT01.qpat": I.rename(gal, "PT01"),
           "Studio Manager/To Iridium/00175-Arp Mech Bot.qpat": gal,
           "SM_TRASH/2026-12-17 210000/x.qpat": gal,
           "1 To Iridium/Restore a factory preset/00202-BT Sabers of Sinai.qpat": gal}
    for rel, data in old.items():
        os.makedirs(os.path.join(card, os.path.dirname(rel)), exist_ok=True)
        open(os.path.join(card, rel), "wb").write(data)
    rec = I.load(root); rec["sync_export"] = os.path.join("ALL", "export-001"); I.save(root, rec)
    said = []
    monkeypatch.setattr(U.QMessageBox, "information", staticmethod(lambda *a, **k: said.append(a[2])))
    assert pw._tidied(card) == card and "clearer layout" in said[0]
    have = sorted(os.path.relpath(os.path.join(dp, f), card).replace(os.sep, "/")
                  for dp, _, fs in os.walk(card) for f in fs)
    assert have == ["1 To Iridium/Factory presets/00175-Arp Mech Bot.qpat",
                    "1 To Iridium/Factory presets/00202-BT Sabers of Sinai.qpat",
                    "1 To Iridium/Song presets/07000-PT01.qpat",
                    "2 From Iridium/All presets/export-001/00001-Distant Galaxies Wheel 3.qpat",
                    "2 From Iridium/Factory presets/export-001/00001-Distant Galaxies Wheel 3.qpat",
                    "2 From Iridium/Song presets/export-001/07000-PT01.qpat",
                    "Studio Manager/Trash/2026-12-17 210000/x.qpat",
                    "Studio Manager/studio-manager-card.json"]
    assert not {"ALL", "FACTORY", "SONGS", "SM_TRASH"} & set(os.listdir(card))
    assert sorted(os.listdir(os.path.join(card, I.TO))) == ["Factory presets", "Song presets"]   # 1.68.5's name
    assert I.load(root)["sync_export"] == os.path.join(I.FROM_ALL, "export-001")
    assert pw._tidied(card) == card and len(said) == 1          # once: a tidy card says nothing
    # the reads see only the exports, and each starts on the one in its own folder
    assert sorted(e["rel"].replace(os.sep, "/") for e in I.exports(card)) == [
        "2 From Iridium/All presets/export-001", "2 From Iridium/Factory presets/export-001",
        "2 From Iridium/Song presets/export-001"]
    for mode, where in (("get", I.FROM_ALL), ("init", I.FROM_FACTORY), ("backup", I.FROM_ALL)):
        dlg = U.ReadDialog(pw, pw.db, root, card, mode)
        assert dlg.pick.currentData()["rel"].startswith(where), mode
        assert I.show(where) in "".join(l.text() for l in dlg.findChildren(U.QLabel))
    shot(dlg, "read-backup-layout")
    assert I.newest_export(card).startswith(os.path.join(card, I.FROM))
