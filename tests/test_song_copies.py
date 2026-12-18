"""Song copies in every section (Studio Manager 1.1, spec 15) and the name first (spec 16)."""
import os
import time

import pytest
from PySide6.QtWidgets import QApplication

from sm.patches.library import formats as F
from sm.patches.library import songcopy
from tests.conftest import SONG_XML, make_song, make_studio
from tests.patches.test_library import t5_program
from tests.samples.fixture import write_wav


# ------------------------------------------------------------------ patches
def test_patch_names_and_renamed_copies():
    assert songcopy.song_of("PG04A") == "PG04" and songcopy.song_of("pg04") == "PG04"
    assert songcopy.song_of("Glass Choir") == "" and songcopy.song_of("PG04AB") == ""
    assert songcopy.next_name([], "PG04") == "PG04"
    assert songcopy.next_name(["PG04"], "PG04") == "PG04A"
    assert songcopy.next_name(["PG04", "PG04A"], "PG04") == "PG04B"
    t5 = t5_program(15, 13, "Glass Choir")
    new = songcopy.rename("take5", t5, "PT01C")
    p = F.read_take5(new, "x.syx")[0]
    assert p.name == "PT01C" and len(new) == len(t5) and p.sound_hash != F.read_take5(t5, "x.syx")[0].sound_hash
    # 1.46: a Syntakt .stsnd rename was checked here too. 1.67 adds the Iridium, whose .qpat the app renames
    # (tests/patches/test_iridium.py checks that rename byte for byte).
    assert songcopy.RENAMEABLE == ("take5", "iridium")
    assert songcopy.rename("sub37", b"\xF0", "PT01") is None
    assert songcopy.rename("deluge", b"<kit/>", "PT01") is None


def test_get_from_synth_keeps_song_sounds_as_song_copies(tmp_path):
    """The synth route (spec 15.3): a sound saved on the synth as PT01C is kept in <Synth>\\Songs\\<song>."""
    from sm.patches.library import factory
    from sm.patches.library.db import DB
    from sm.patches.library.scanner import Scanner, classify
    root = tmp_path / "Patches"
    (root / "Take 5" / "Sources" / "User").mkdir(parents=True)
    db = DB(str(tmp_path / "p.db"))
    db.set_setting("library_root", str(root))
    a, b = t5_program(15, 13, "PT01C"), t5_program(15, 12, "My Pad")
    items = [(F.read_take5(x, "x")[0].sound_hash, place, F.read_take5(x, "x")[0].name, x, False)
             for x, place in ((a, "U16-14"), (b, "U16-13"))]
    res = factory.keep_in_sources(db, str(root), "take5", items, set(), label="2026-11-30 0900",
                                  song_label=lambda sid: "PT01 Obsidian Current")
    assert res["n_user"] == 1 and res["n_songs"] == 1
    assert os.path.isdir(root / "Take 5" / "Songs" / "PT01 Obsidian Current")
    assert classify(["Take 5", "Songs", "PT01 Obsidian Current", "U16-14 PT01C.syx"]) == \
        ("take5", "songs", "PT01 Obsidian Current")
    Scanner(db.path, [(str(root), "library")]).run()
    assert len(songcopy.song_hashes(db, "take5")) == 1
    again = factory.keep_in_sources(db, str(root), "take5", items, set(), label="2026-11-30 1000")
    assert again["n_songs"] == 0 and again["n_user"] == 0                   # each sound kept once


# ------------------------------------------------------------------ samples
def test_sample_song_copies(tmp_path):
    from sm.samples.library import songcopies as SC
    from sm.samples.importer.mapping import Link
    root = tmp_path / "Samples"
    src = root / "Paid" / "V" / "Kicks" / "Kick 01.wav"
    write_wav(str(src))
    p = SC.make_copy(str(root), str(src), "PT01", "PT01 Obsidian Current", "KK", "KK0012")
    q = SC.make_copy(str(root), str(src), "PT01", "PT01 Obsidian Current", "KK", "KK0012")
    assert [os.path.basename(x) for x in (p, q)] == ["PT01 KK.wav", "PT01 KK2.wav"]
    cs = SC.scan(str(root))
    assert [(c.sid, c.song, c.origin, c.rel) for c in cs][0] == ("PT01 KK", "PT01", "KK0012",
                                                                "Songs/PT01 Obsidian Current/PT01 KK.wav")
    assert SC.card_rel(cs[0]) == "SAMPLES/SONGS/PT01/PT01_KK.WAV"
    from sm.samples.importer.naming import card_path
    assert card_path("SONGS", "", "PT01", p, name="PT01 KK") == SC.card_rel(cs[0])
    # tweaked after it was sent
    link = Link(card="SAMPLES/SONGS/PT01/PT01_KK.WAV", library=cs[0].rel, when="2026-11-29 10:00")
    os.utime(p, (time.time(), time.time()))
    assert SC.changed_since_sent(cs[0], [link]) and not SC.changed_since_sent(cs[0], [])
    SC.retire(cs[1])
    assert [c.sid for c in SC.scan(str(root))] == ["PT01 KK"]
    assert SC.copy_id(os.path.dirname(p), "PT01", "KK") == "PT01 KK3"          # a retired name isn't used again
    made = SC.copy_for_new_song(str(root), "PT01", "PT02", "PT02 Obsidian Current II")
    assert made == [("PT02 KK", "PT01 KK")] and SC.find(str(root), "PT02 KK").origin == "PT01 KK"


def test_the_name_comes_first():
    from sm.samples.library import types as T
    assert T.guess("Paid/V/P/Closed Hats/Hat 01.wav", 0.9)[0] == ["Closed hat"]      # the folder, not the length
    assert T.guess("Paid/V/P/Open Hats/Hat 01.wav", 0.1)[0] == ["Open hat"]
    assert T.guess("Paid/V/P/Hats/Hat 01.wav", 0.9)[0] == ["Open hat"]               # length only when nothing says
    assert T.guess("Paid/V/P/Closed Hats/Open Hat 2.wav", 0.1)[0] == ["Open hat"]    # the name wins
    from sm.patterns import model as m
    assert m.guess_part("Velvet Bass", "Drums", "kit") == "bass"                     # name over folder and kind


# ------------------------------------------------------------------ the window: a song copy of a song copies all three
@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (k.get("text", "") or a[-1], True)))
    from sm.samples.library import layout
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    root = make_studio(str(tmp_path / "Studio"))
    layout.make_library(os.path.join(root, "Samples"))
    write_wav(os.path.join(root, "Samples", "Paid", "V", "Kicks", "Kick 01.wav"))
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    yield w
    w.close()


def test_song_copies_from_each_section_and_a_copy_of_the_song(win, tmp_path):
    w = win
    st = w.studio
    song = make_song(st, "PT01")
    w._go_song("PT01")
    root = w.settings["studio_root"]
    # Patches: a Take 5 patch copied for the song, put on the card
    pw = w._patches_window()
    pw.db.set_setting("library_root", os.path.join(root, "Patches"))
    pw.db.set_setting("reorganize_offered", "1")             # no Reorganize offer in this test
    t5 = os.path.join(root, "Patches", "Take 5", "Sources", "User", "pack", "Glass Organ.syx")
    os.makedirs(os.path.dirname(t5))
    open(t5, "wb").write(t5_program(15, 13, "Glass Organ"))
    from sm.patches.library.scanner import Scanner
    Scanner(pw.db.path, [(os.path.join(root, "Patches"), "library")]).run()
    w.link_patch_copies()
    row = next(dict(r) for r in pw.db.q("SELECT p.hash, p.synth, p.name, p.kind FROM patch p WHERE p.name='Glass Organ'"))
    from sm.patches.library import ids as pids
    pr = pw.db.q("SELECT code, num FROM pid WHERE hash=?", (row["hash"],))[0]
    row["pid"] = pids.fmt(pr["code"], pr["num"])
    name = pw.make_song_copy(row, "PT01")
    assert name == "PT01B"                               # PT01A is on the Take 5 already
    line = song.sounds()[0]
    assert line["synth"] == "take5" and line["from"] == row["pid"] and st.patch(line["origin"])["name"] == "PT01B"
    assert st.patch(line["origin"])["song_copy"]
    # Samples: a library sample copied for the song
    sw = w._samples_window()
    end = time.time() + 15
    while time.time() < end and (sw._lib_scanning or not sw.libdb.query(listed=True)):
        QApplication.instance().processEvents(); time.sleep(0.02)
    r = sw._lib_rows(sw.libdb.query(listed=True))[0]
    cid = sw.make_song_copy(r, "PT01")
    assert cid.startswith("PT01 ") and song.samples()[0]["id"] == cid
    assert song.samples()[0]["path"].startswith("SAMPLES/SONGS/PT01/")
    # Patterns: a pattern copied for the song
    w.show_section("patterns")
    p = w.patterns
    while time.time() < end + 10 and (p.lib is None or p.scanning):
        QApplication.instance().processEvents(); time.sleep(0.02)
    assert p.make_song_copy(p.lib.find("PCDR001"), "PT01") == "PT01 DR"
    w.show_section("songs")
    # a song copy of the song copies all three
    w._go_song("PT01")
    w.copy_song()
    n = st.song("PT02")
    assert n is not None and n.d["from"] == "PT01"
    assert n.patterns() == [{"id": "PT02 DR", "from": "PT01 DR"}]
    assert [x["id"] for x in n.samples()] == [cid.replace("PT01", "PT02")]
    assert any(st.patch(x["origin"])["name"] == "PT02B" for x in n.sounds() if x.get("origin"))
    assert os.path.isfile(os.path.join(root, "Patches", "Take 5", "Songs", "PT02 Obsidian Current", "PT02B.syx"))


def test_no_card_smart_list(win):
    """1.1.4 (Nigel, 29 Nov 2026): SMART LISTS › No card holds Drive song folders and Deluge songs with no card."""
    from sm import deluge as D
    w = win
    files = [D.parse(SONG_XML, "SONGS/PT02.XML", len(SONG_XML), 0), D.parse(SONG_XML, "SONGS/TR01.XML", 1, 0),
             D.parse(SONG_XML, "SONGS/SONG001.XML", 1, 0)]
    w._deluge_read(files, "USB")
    items = w.no_card_items()
    kinds = {(k, key) for k, key, *_ in items}
    assert ("folder", "TR01") in kinds and ("folder", "PS01") in kinds          # Drive folders (TR01 once)
    assert ("dlsong", "SONGS/PT02.XML") in kinds and ("dlsong", "SONGS/SONG001.XML") in kinds
    assert not any(k == "dlsong" and key == "SONGS/TR01.XML" for k, key in kinds)

    def find(label):
        def walk(it):
            if it.text(0).startswith(label):
                return it
            for i in range(it.childCount()):
                r = walk(it.child(i))
                if r:
                    return r
        for i in range(w.tree.topLevelItemCount()):
            r = walk(w.tree.topLevelItem(i))
            if r:
                return r
    sm_head = find("SMART LISTS")
    assert find("No card").parent() is sm_head and find("Song folders with no card") is None
    w.tree.setCurrentItem(find("PT02"))
    w._tree_clicked()
    assert w.stack.currentIndex() == 1 and w.make_btn.isVisible()
    w._make_current()
    assert w.studio.song("PT02") and w.current == ("song", "PT02")
    assert not any(key == "SONGS/PT02.XML" for _, key, *_ in w.no_card_items())


def test_recordings_on_the_card(win):
    """1.1.5 (Nigel, 29 Nov 2026): a song's recordings listed on its card, one set as the master, played here."""
    import time as _t
    from sm import recordings as R
    w = win
    st = w.studio
    song = make_song(st, "PT01")
    rec = R.folder_of(song)
    os.makedirs(rec, exist_ok=True)
    write_wav(os.path.join(rec, "PT01 mix 1.wav"))
    _t.sleep(0.05)
    write_wav(os.path.join(rec, "PT01 mix 2.wav"))
    open(os.path.join(rec, "notes.txt"), "w").write("not audio")
    rs = R.list_recordings(rec)
    assert [r.name for r in rs] == ["PT01 mix 2.wav", "PT01 mix 1.wav"] and rs[0].seconds and rs[0].rate
    assert [r.name for r in R.list_recordings(rec, "PT01 mix 1.wav")][0] == "PT01 mix 1.wav"
    assert R.time_text(65.4) == "1:05" and R.time_text(3725) == "1:02:05" and R.time_text(None) == "—"
    p = R.RecPlayer()
    p.open(rs[0].path)
    assert p.duration > 0
    p.seek(p.duration / 2)
    assert abs(p.position - p.duration / 2) < 0.01
    p.close()
    w._go_song("PT01")
    card = w.card
    assert card.recs.rowCount() == 2 and "No master" in card.rec_label.text()
    card.recs.selectRow(1)                                    # mix 1
    card._rec_set_master()
    from sm import song as S
    again = S.load(song.path)
    assert again.d["master"] == "PT01 mix 1.wav" and again.status == "finished"   # question answered Yes
    assert card.recs.item(0, 1).text() == "PT01 mix 1.wav" and "★" in card.recs.item(0, 0).text()
    from sm import sheet
    assert "PT01 mix 1.wav" in sheet.build_html(again, st)


def test_recording_player_reads_blocks(tmp_path):
    """The stream callback fills each block from the file, mono to stereo, and stops at the end."""
    import numpy as np
    from sm import recordings as R
    path = str(tmp_path / "m.wav")
    write_wav(path, ch=1, n=1000)

    class Stop(Exception):
        pass

    class FakeSD:
        CallbackStop = Stop
    p = R.RecPlayer()
    p._sd = FakeSD()
    p.open(path)
    out = np.zeros((600, 2), dtype="float32")
    p._callback(out, 600, None, None)
    assert p._pos == 600 and np.allclose(out[:, 0], out[:, 1]) and np.abs(out).max() > 0
    try:
        p._callback(out, 600, None, None)
        assert False, "should stop at the end"
    except Stop:
        pass
    assert p.finished and p._pos == 1000 and not out[400:].any()
    p.close()
