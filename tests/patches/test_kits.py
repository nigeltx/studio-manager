"""1.3 (Nigel, 30 Nov 2026): Syntakt genre kits as folders in the library — guide, values to send, reads kept."""
import os

import pytest

from sm.patches.library import kits as K
from sm.patches.library import syntaktkits as sk

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_KIT = open(os.path.join(HERE, "data", "syntakt_kit_6A.syx"), "rb").read()     # Nigel's Syntakt, 19 Nov 2026


def test_slots_and_banks():
    assert [K.program(s) for s in ("A01", "A16", "B01", "C01", "C16", "H16")] == [0, 15, 16, 32, 47, 127]
    assert K.bank_name("A02") == "Psy" and K.bank_name("B01") == "IDM" and K.bank_name("C05") == "Techno"
    for bad in ("A00", "A17", "I01", "A1", ""):
        with pytest.raises(ValueError):
            K.program(bad)


def test_builtin_kits_send_what_the_guide_says():
    ks = K.builtin()
    assert [k.slot for k in ks] == ["A01", "A02", "A03", "A04", "A05", "A06", "B01"]
    assert ks[6].name == "IDM Ambient" and ks[6].pgm == 16 and ks[1].genre == "psybient"
    for k, g in zip(ks, sk.BASE):
        assert K.messages(k) == sk.kit_messages(g) and len(k.tracks) == 12
    only = K.messages(ks[0], only=9)
    assert only and {ch for ch, _, _ in only} == {9}
    assert "TUNE −3" in K.values_text(ks[0].tracks[9]["values"]) and "REV send 40" in K.values_text(ks[0].tracks[9]["values"])


def test_seed_scan_and_edit(tmp_path):
    root = str(tmp_path / "Patches")
    pdfs = tmp_path / "pdfs"
    pdfs.mkdir()
    (pdfs / "A02 Psybient.pdf").write_bytes(b"%PDF-1.4 test")
    added = K.seed(root, str(pdfs))
    assert len(added) == 7 and K.seed(root, str(pdfs)) == []            # a second time adds nothing
    ks = K.scan(root)
    assert [k.slot for k in ks] == ["A01", "A02", "A03", "A04", "A05", "A06", "B01"]
    psybient = ks[1]
    assert psybient.pdf.endswith("A02 Psybient.pdf") and ks[0].pdf == ""
    assert os.path.isfile(os.path.join(root, "Syntakt", "Kits", "A02 Psybient", "kit.json"))
    # your own change to a kit's values is what gets sent, and seeding never overwrites it
    psybient.tracks[9]["values"]["DEC"] = 99
    K.save(psybient, root)
    K.seed(root, str(pdfs))
    again = K.scan(root)[1]
    assert (10, 20, 99) in K.messages(again)
    # a new kit Claude writes: a techno kit in C01
    new = K.Kit("C01", "Detroit Techno", "detroit techno", "about 128 BPM", "52%", "Dry and machine-like.", "",
                [{"track": 9, "voice": "Kick", "machine": "BD HARD", "rows": "1", "values": {"DEC": 40}, "you": ""}])
    K.save(new, root)
    ks = K.scan(root)
    assert ks[-1].slot == "C01" and K.messages(ks[-1]) == [(9, 20, 40)]
    names, by_genre = K.genre_kits(ks)
    assert names["C01"] == "Detroit Techno" and by_genre["detroit techno"] == "C01" and by_genre["idm ambient"] == "B01"
    # a machine the app has no values for is said plainly
    new.tracks[0]["machine"] = "SY TONE"
    with pytest.raises(KeyError):
        K.messages(new)
    # a damaged kit.json is listed with its problem
    with open(os.path.join(new.folder, "kit.json"), "w") as f:
        f.write("{")
    assert K.scan(root)[-1].problem


def test_reading_a_real_kit_dump():
    assert K.valid(REAL_KIT) and not K.valid(REAL_KIT[:-40] + b"\xF7")
    name, sounds = K.kit_sounds(REAL_KIT)
    assert name == "KIT 1" and sounds[0] == "JAB" and sounds[11] == "SOUND 12" and len(sounds) == 12
    assert K.request_message(0x6A) == bytes.fromhex("f0 00 20 3c 16 00 6a 01 01 00 00 00 00 05 f7")
    with pytest.raises(K.KitReadError):
        K.kit_sounds(REAL_KIT[:200] + b"\xF7")


class FakeSyntakt:
    """Answers the kit request with the real dump, and the pattern request with nothing."""

    def __init__(self, reply=REAL_KIT):
        self.sent, self.reply = [], reply

    def send(self, msg):
        self.sent.append(list(msg))

    def request(self, msg, test, timeout=2.0):
        self.sent.append(bytes(msg))
        if msg[6] == K.REQ_KIT and self.reply and test(self.reply):
            return self.reply
        return None


def test_get_from_syntakt_keeps_a_record(tmp_path):
    root = str(tmp_path / "Patches")
    K.seed(root)
    kit = next(k for k in K.scan(root) if k.slot == "B01")
    dev = FakeSyntakt()
    read = K.read_from_syntakt(dev, 14, kit, wait=0)
    assert dev.sent[0] == [0xC0 | 13, 16]                       # B01 selected first, on the auto channel
    assert dev.sent[1] == K.request_message(K.REQ_KIT) and read["sounds"][0] == "JAB" and read["pattern"] is None
    assert K.has_name(read, "JAB") is True and K.has_name(read, "IDMAMB") is False
    folder = K.keep_read(kit, read, when=0)
    K.keep_read(kit, read, when=100)
    files = sorted(os.listdir(folder))
    assert len([f for f in files if f.endswith("kit.syx")]) == 2 and "reads.json" in files
    assert open(os.path.join(folder, [f for f in files if f.endswith("kit.syx")][0]), "rb").read() == REAL_KIT
    assert [r["sounds"][0] for r in K.reads(kit)] == ["JAB", "JAB"]
    with pytest.raises(K.KitReadError):
        K.read_from_syntakt(FakeSyntakt(reply=None), 14, kit, wait=0)


def test_genre_short_names_and_kit_tables(tmp_path):
    from sm import genres
    from sm.patterns import model as pm
    try:
        assert genres.short_for("Psybient") == "PSYBIENT" and genres.short_for("melodic techno") == "TECMEL"
        assert genres.default_short("ZZ", "Deep Dub Techno Extra") == "DEEPDUBTECHNOEX"
        assert genres.check_shorts({"PB": "Psybient", "PC": "Psychill"}, {"PB": "SAME", "PC": "SAME"})
        assert genres.check_shorts({"PB": "Psybient"}, {"PB": "psy bient!"})
        assert not genres.check_shorts({"PB": "Psybient"}, {"PB": "PSY-BIENT 2"})
        path = str(tmp_path / "genres.json")
        genres.apply(dict(genres.DEFAULT_GENRES), {**genres.DEFAULT_SHORTS, "PB": "PSYB"})
        genres.save(path, genres.GENRES)
        assert genres.read_shorts(path)["PB"] == "PSYB" and genres.read(path)["PB"] == "Psybient"
        genres.set_kits({"A01": "Psydub", "A05": "Psygoa", "C01": "Detroit Techno"},
                        {"psydub": "A01", "psygoa": "A05", "detroit techno": "C01"})
        assert genres.kit_for("Detroit Techno") == "C01" and genres.kit_for("goa trance") == "A05"
        assert pm.SYNTAKT_KITS["C01"] == ("Detroit Techno", 32) and pm.GENRE_KIT["detroit techno"] == "C01"
        assert genres.kit_label("C01") == "C01 Detroit Techno"
    finally:
        genres.apply(dict(genres.DEFAULT_GENRES), dict(genres.DEFAULT_SHORTS))
        names, by = K.genre_kits(K.builtin())
        genres.set_kits(names, by)


def test_kit_page_in_patches(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    for n in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    from sm.patches.library.db import DB
    from sm.patches.ui.main_window import MainWindow
    root = tmp_path / "Patches"
    root.mkdir()
    db = DB(str(tmp_path / "p.db"))
    db.set_setting("library_root", str(root))
    db.set_setting("reorganize_offered", "1")
    w = MainWindow(db)
    w.fill_tree()
    assert len(w.kits) == 7 and os.path.isfile(root / "Syntakt" / "Kits" / "A02 Psybient" / "A02 Psybient.pdf")
    w.show_kits()
    assert w.center.currentIndex() == 3 and w.kitview.kit.slot == "A01" and not w.details.isVisibleTo(w)
    kv = w.kitview
    assert kv.table.rowCount() == 12 and "PSYDUB" in kv.steps.text() and kv.b_pdf.isEnabled()
    assert "Not read yet" in kv.read_lbl.text()

    class Drv:
        channel = 14
        dev = FakeSyntakt()

    class Sess:
        drivers = {"syntakt": Drv()}
        def ready(self, k): return True
        def log(self, t): pass
    kv.session = Sess()
    kv.select()
    assert Drv.dev.sent[-1] == [0xC0 | 13, 0]
    kv.only.setCurrentIndex(kv.only.findData(9))
    kv.send()
    sent = [m for m in Drv.dev.sent if isinstance(m, list) and m[0] & 0xF0 == 0xB0]
    assert sent and all(m[0] == 0xB0 | 8 for m in sent)
    monkeypatch.setattr(K.time, "sleep", lambda s: None)
    kv.get()
    assert kv.table.item(0, 5).text() == "JAB" and "Last read" in kv.read_lbl.text()
    assert "isn't named PSYDUB yet" in kv.read_lbl.text()
    # back to a patch list: the details pane returns
    w._reselect({})
    w._scope_changed()
    assert w.center.currentIndex() == 0
    from sm.patches.ui.kitview import PdfDialog
    w.close()
    app.processEvents()
    assert PdfDialog


def test_kits_are_not_scanned_as_patches(tmp_path):
    """Syntakt\\Kits holds guides, kit.json and dumps kept as a record: the scanner never reads it, and a library that
    has only kits isn't offered Reorganize."""
    from sm.patches.library import layout
    from sm.patches.library.db import DB
    from sm.patches.library.scanner import Scanner
    root = str(tmp_path / "Patches")
    K.seed(root)
    kit = K.scan(root)[0]
    K.keep_read(kit, {"kit": REAL_KIT, "pattern": None, "sounds": ["x"] * 12}, when=0)
    db = DB(str(tmp_path / "p.db"))
    Scanner(db.path, [(root, "library")]).run()
    assert db.one("SELECT COUNT(*) FROM source_file") == 0 and db.one("SELECT COUNT(*) FROM patch") == 0
    plan = layout.reorganize_plan(root)
    assert not plan.moves and not plan.splits
