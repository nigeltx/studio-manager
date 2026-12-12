"""0.4, the Patches section (spec section 10): the database copied in, patches read from it, IDs followed, the Songs
smart lists, Used in, the window inside Studio Manager, the Deluge's ports lent, the background-read setting."""
import os
import sqlite3

import pytest
from PySide6.QtWidgets import QApplication

from sm import patchlinks
from sm import studio as ST
from sm.patches.library.db import DB
from tests.conftest import make_song, make_studio
from tests.conftest import pump_until


def _patch_db(path, root):
    """A small Patches database: PT01A (Take 5, U16-15), PT01 (Sub 37, 16-16), Glass Choir (no slot)."""
    db = DB(path)
    db.set_setting("library_root", os.path.join(root, "Patches"))
    for h, synth, name, code, num, place in (("h1", "take5", "PT01A", "UN", 1559, "U16-15"),
                                             ("h2", "sub37", "PT01", "BS", 218, "16-16"),
                                             ("h3", "take5", "Glass Choir", "PD", 3, None)):
        db.con.execute("INSERT INTO patch(synth, name, hash, data, fmt, kind, first_seen) VALUES(?,?,?,?,?,?,0)",
                       (synth, name, h, b"x", "program", "sound"))
        db.con.execute("INSERT INTO pid(hash, code, num) VALUES(?,?,?)", (h, code, num))
        if place:
            db.con.execute("INSERT INTO slot_state(synth, bank, slot, hash, read_at, place, name) VALUES(?,?,?,?,0,?,?)",
                           (synth, 15, 14, h, place, name))
    db.con.commit()
    return db


def test_first_start_copies_the_patch_manager_database(tmp_path):
    old = tmp_path / "old.db"
    _patch_db(str(old), str(tmp_path))
    new = tmp_path / "new.db"
    assert patchlinks.needs_copy(str(new), str(old))
    assert patchlinks.copy_db(str(new), str(old)) == 3
    assert not patchlinks.needs_copy(str(new), str(old))           # only once
    assert sqlite3.connect(str(new)).execute("SELECT COUNT(*) FROM pid").fetchone()[0] == 3
    assert os.path.exists(old)                                       # the Patch Manager's copy is left alone


def test_patches_from_the_database_and_ids_followed(tmp_path):
    root = make_studio(str(tmp_path / "Studio"))
    db = _patch_db(str(tmp_path / "p.db"), root)
    st = ST.open_studio(root, db)
    assert {p["id"] for p in st.patches} == {"UN1559", "BS218", "PD003"}
    s = make_song(st, "PT01")
    s.sounds().append({"synth": "take5", "origin": "UN1559", "role": "pad", "plays_in": []})
    s.save()
    st = ST.open_studio(root, db)
    line = st.song("PT01").sounds()[0]
    assert line["hash"] == "h1" and st.slot_of(line) == [16, 15] and st.name_of(line) == "PT01A"
    # Set type gives PT01A a new ID: the card follows it by its sound hash, and History says so
    db.con.execute("UPDATE pid SET code='PD', num=91 WHERE hash='h1'"); db.con.commit()
    st = ST.open_studio(root, db)
    assert st.song("PT01").sounds()[0]["origin"] == "PD091"
    assert any("PD091" in h for h in st.history())


def test_song_links(tmp_path):
    root = make_studio(str(tmp_path / "Studio"))
    db = _patch_db(str(tmp_path / "p.db"), root)
    st = ST.open_studio(root, db)
    s = make_song(st, "PT01")
    s.sounds().append({"synth": "take5", "origin": "UN1559", "hash": "h1", "role": "pad", "plays_in": []})
    links = patchlinks.SongLinks(lambda: st)
    assert links.using("UN1559") == [("PT01", s.label)] and links.using("PD003") == []
    rows = [{"name": "PT01A", "pid": "UN1559", "hash": "h1", "kind": "sound"},
            {"name": "PT01", "pid": "BS218", "hash": "h2", "kind": "sound"},
            {"name": "Glass Choir", "pid": "PD003", "hash": "h3", "kind": "sound"}]
    assert [r["name"] for r in links.filter("sounds", rows)] == ["PT01A", "PT01"]
    assert [r["name"] for r in links.filter("in", rows)] == ["PT01A"]
    assert [r["name"] for r in links.filter("none", rows)] == ["PT01", "Glass Choir"]


@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    from PySide6.QtWidgets import QMessageBox
    shown = []
    for name in ("information", "warning", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: shown.append(a[2] if len(a) > 2 else "")
                                                             or QMessageBox.Ok))
    from sm import migrations
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    root = make_studio(str(tmp_path / "Studio"), seed=False)
    # the Patch Manager's database, where Studio Manager 0.4 copies it from
    pm = tmp_path / "appdata" / "PatchManager"
    pm.mkdir(parents=True)
    _patch_db(str(pm / "library.db"), root)
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(tmp_path), "update_check": "manual",
              # 1.50: this Studio is already up to date, so the window under test is not in its first run
              # after an update. `_migrate` marks every section stale when a migration reports a change, so
              # without this the freshness test below fails whenever a migration is ADDED — which is what
              # happened when the TRIG strip went in, and would happen again for the next one.
              migrations.KEY: migrations.LEVEL})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    w.shown = shown
    yield w
    w.close()


def test_patches_section_in_the_window(win):
    w = win
    app = QApplication.instance()
    assert os.path.exists(os.path.join(os.environ["LOCALAPPDATA"], "StudioManager", "patches.db"))
    assert {p["id"] for p in w.studio.patches} == {"UN1559", "BS218", "PD003"}
    app.processEvents()
    assert any("copied in (3 patches)" in t for t in w.shown)
    s = make_song(w.studio, "PT01")
    s.sounds().append({"synth": "take5", "origin": "UN1559", "hash": "h1", "role": "pad", "plays_in": []})
    s.save()
    w.show_section("patches")
    app.processEvents()
    p = w.patches
    assert w.sections.currentWidget() is p and not w.tb.isVisible()
    assert not p.read_on_connect()                         # off by default (spec 10.3)
    # SONGS › Song sounds in the Patches left pane
    item = next(p.tree.topLevelItem(i) for i in range(p.tree.topLevelItemCount())
                if p.tree.topLevelItem(i).text(0) == "SMART LISTS")
    texts = [item.child(k).text(0) for k in range(item.childCount())]
    assert texts[:3] == ["In a song  (1)", "In no song  (2)", "Song sounds  (2)"]      # 1.0.1: counts, in this order
    p.tree.setCurrentItem(item.child(2)); app.processEvents()
    assert sorted(r["name"] for r in p.model.rows) == ["PT01", "PT01A"]
    # Open in Patches from the card, and Used in on the patch
    w.open_song("PT01")
    w.open_patch("UN1559"); app.processEvents()
    assert p.details.row and p.details.row["pid"] == "UN1559"
    assert "PT01 Obsidian Current" in p.details.usedin.text()
    p.details.usedin.linkActivated.emit("PT01"); app.processEvents()
    assert w.sections.currentIndex() == 0 and w.current == ("song", "PT01") and w.tb.isVisible()
    # Read Deluge borrows the Deluge's ports from Patches
    assert w.take_deluge("songs")
    assert "deluge" in p.session.paused and not w.take_deluge("patterns")
    w.give_deluge("songs")
    assert "deluge" not in p.session.paused and w.deluge_user is None
    # 1.1.1: an initialized synth never gets the "has not been initialized" banner, read on connect or not
    from sm.patches.drivers.take5 import Preflight
    pf = Preflight(True)
    pf.ok = True
    pf.lines.append(("ok", "Take 5 found"))
    refreshed = []
    p.background_refresh = refreshed.append
    p.db.con.execute("INSERT INTO synth_init(synth, model, firmware, run_at, slots_read, marked_factory, backup) "
                     "VALUES ('take5','Take 5','2.1.0',1,512,256,'')")
    p.db.con.commit()
    p._preflight("take5", pf)
    assert p.banner.isHidden() and refreshed == []
    p._preflight("sub37", pf)                              # never initialized: offered
    assert not p.banner.isHidden() and p.banner_synth == "sub37"
    # the setting
    w.settings["read_synths_on_connect"] = True
    assert p.read_on_connect()
    p._preflight("take5", pf)
    assert refreshed == ["take5"]


def test_sound_picker_hooks(win):
    from sm.ui.dialogs import SoundDialog
    w = win
    s = make_song(w.studio, "PT01")
    d = SoundDialog(w, w.studio, s, **w._picker_hooks())
    d.synth.setCurrentIndex(d.synth.findData("take5"))
    assert not d.play_btn.isHidden() and not d.get_btn.isHidden()
    assert d.list.item(1).data(256) == "UN1559"           # PT01A, the song's own, at the top
    d.list.setCurrentRow(1)
    d._play()
    assert "isn't connected" in d.note.text()
    d._ok()
    assert d.line["origin"] == "UN1559" and d.line["hash"] == "h1"


def test_sections_reread_their_folder_when_something_else_changed_it(win, monkeypatch):
    """1.13.1 (Nigel: "changes from one are not being seen in the other"). Opening a section rereads its folder
    when something wrote there since the section last looked — either because a writer said so (mark_stale),
    or because the folder itself no longer matches. Nothing else triggers a reread, so switching back and
    forth does not rescan over and over."""
    w = win
    app = QApplication.instance()
    done = []
    monkeypatch.setattr(w, "_rescan_section", lambda key: done.append(key))

    w.show_section("patches"); app.processEvents()
    assert w.watch["patches"].root.endswith(os.path.join("Studio", "Patches"))
    for _ in range(40):                                    # the first look only records where things stand
        app.processEvents()
        if w.watch["patches"].last is not None:
            break
    assert w.watch["patches"].last is not None and done == []

    w.show_section("songs"); app.processEvents()
    w.show_section("patches")                              # nothing changed: no reread
    for _ in range(40):
        app.processEvents()
    assert done == []

    # something outside the app writes into Patches — Drive syncing from the other PC, or a pack dropped in
    where = os.path.join(w.watch["patches"].root, "Take 5", "Paid")
    os.makedirs(where, exist_ok=True)
    with open(os.path.join(where, "new.syx"), "wb") as f:
        f.write(b"\xf0\x01\xf7")
    w.show_section("songs"); app.processEvents()
    w.show_section("patches")
    pump_until(app, lambda: bool(done))
    assert done == ["patches"]

    # and a song copy, which Studio Manager writes into all three libraries itself
    done.clear()
    w.mark_stale("patches", "patterns", "samples", why="test")
    assert all(w.watch[k].dirty for k in ("patches", "patterns", "samples"))
    w.show_section("songs"); app.processEvents()
    w.show_section("patches"); app.processEvents()
    assert done == ["patches"] and not w.watch["patches"].dirty


def test_the_rail_shows_which_section_you_are_in(win):
    """1.13.1: reversed text and background on the one you are in, and only that one."""
    from sm.ui import style
    w = win
    app = QApplication.instance()
    sel = style.grey("select", dark=False)
    for key in ("songs", "patches"):
        w.show_section(key); app.processEvents()
        for k in ("songs", "patterns", "patches", "samples"):
            b = getattr(w, f"rail_{k}")
            assert b.isChecked() == (k == key), k
            assert (sel in b.styleSheet() and "font-weight:700" in b.styleSheet()) == (k == key), k
