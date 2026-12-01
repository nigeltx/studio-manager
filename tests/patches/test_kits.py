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
    assert ks[6].name == "IDM Ambient" and ks[6].pgm == 16 and ks[1].genre == "psy ambient"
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
    new = K.Kit("C01", "Techno Detroit", "techno detroit", "about 128 BPM", "52%", "Dry and machine-like.", "",
                [{"track": 9, "voice": "Kick", "machine": "BD HARD", "rows": "1", "values": {"DEC": 40}, "you": ""}])
    K.save(new, root)
    ks = K.scan(root)
    assert ks[-1].slot == "C01" and K.messages(ks[-1]) == [(9, 20, 40)]
    names, by_genre = K.genre_kits(ks)
    assert names["C01"] == "Techno Detroit" and by_genre["techno detroit"] == "C01" and by_genre["idm ambient"] == "B01"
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
        assert genres.short_for("Psy Ambient") == "PSYAMB" and genres.short_for("melodic techno") == "TECMEL"
        assert genres.default_short("ZZ", "Deep Dub Techno Extra") == "DEEPDUBTECHNOEX"
        assert genres.check_shorts({"PA": ("Psy", "Ambient"), "PC": ("Psy", "Chill")}, {"PA": "SAME", "PC": "SAME"})
        assert genres.check_shorts({"PA": ("Psy", "Ambient")}, {"PA": "psy bient!"})
        assert not genres.check_shorts({"PA": ("Psy", "Ambient")}, {"PA": "PSY-BIENT 2"})
        path = str(tmp_path / "genres.json")
        genres.apply(dict(genres.DEFAULT_GENRES), {**genres.DEFAULT_SHORTS, "PA": "PSYB"})
        genres.save(path, genres.GENRES)
        # written out split and read back split: the genre, the sub-genre and the short name
        assert genres.read_shorts(path)["PA"] == "PSYB"
        assert genres.read(path)["PA"] == ("Psy", "Ambient")
        genres.set_kits({"A01": "Psy Dub", "A05": "Psy Goa", "C01": "Techno Detroit"},
                        {"psy dub": "A01", "psy goa": "A05", "techno detroit": "C01"})
        assert genres.kit_for("Techno Detroit") == "C01" and genres.kit_for("goa trance") == "A05"
        assert pm.SYNTAKT_KITS["C01"] == ("Techno Detroit", 32) and pm.GENRE_KIT["techno detroit"] == "C01"
        assert genres.kit_label("C01") == "C01 Techno Detroit"
    finally:
        genres.apply(dict(genres.DEFAULT_GENRES), dict(genres.DEFAULT_SHORTS))
        names, by = K.genre_kits(K.builtin())
        genres.set_kits(names, by)


# ---------------------------------------------------------------- 1.4: sending a kit back (bench test, 30 Nov 2026)
REAL_PATTERN = open(os.path.join(HERE, "data", "syntakt_pattern_68.syx"), "rb").read()    # A01 PSYDUB
H16 = open(os.path.join(HERE, "data", "syntakt_h16_before_68.syx"), "rb").read()          # the scratch pattern
OTHER_PATTERN = open(os.path.join(HERE, "data", "syntakt_pattern_68_b.syx"), "rb").read()  # A02 PSYBIENT


def test_packing_is_the_syntakts_own():
    d = K.unpack7(REAL_PATTERN[10:-5])
    assert len(d) == 31744
    assert K.pack7(d) == REAL_PATTERN[10:-5]
    assert K.rebuild(REAL_PATTERN, d) == REAL_PATTERN          # checksum and length land where they were


def test_a_kit_dump_is_the_slice_of_the_pattern():
    assert K.kit_at(K.unpack7(REAL_PATTERN[10:-5])) == 23552
    assert len(K.kit_payload(REAL_PATTERN)) == K.KIT_LEN
    assert K.kit_payload(REAL_KIT) == K.unpack7(REAL_KIT[10:-5])[:K.KIT_LEN]
    with pytest.raises(K.KitReadError):
        K.kit_payload(REAL_PATTERN[:-1])                       # a cut-short dump is refused


def test_with_kit_swaps_only_the_kit():
    out = K.with_kit(REAL_PATTERN, OTHER_PATTERN)
    assert K.valid(out) and out[6] == K.SEND_ID
    assert K.kit_payload(out) == K.kit_payload(OTHER_PATTERN)
    a, b = K.unpack7(REAL_PATTERN[10:-5]), K.unpack7(out[10:-5])
    at = K.kit_at(a)
    assert b[:at] == a[:at] and b[at + K.KIT_LEN:] == a[at + K.KIT_LEN:]     # the trigs and the name are untouched
    assert K.kit_payload(K.with_kit(OTHER_PATTERN, REAL_KIT)) == K.kit_payload(REAL_KIT)   # from a 6A dump too


def test_named_changes_the_name_and_nothing_else():
    out = K.named(REAL_PATTERN, "PSYBIENT")
    a, b = K.unpack7(REAL_PATTERN[10:-5]), K.unpack7(out[10:-5])
    at = K.kit_at(a) - K.NAME_BEFORE_KIT
    assert b[at:at + 16].split(b"\0")[0] == b"PSYBIENT"
    assert a[:at] == b[:at] and a[at + 16:] == b[at + 16:]
    assert K.named(REAL_PATTERN, "") == REAL_PATTERN


class SendFake:
    """Answers a pattern request with whatever is in the slot, and takes a 0x50 pattern if told to."""

    def __init__(self, held=REAL_PATTERN, accepts=True):
        self.held, self.accepts, self.sent, self.programs = held, accepts, [], []

    def send(self, msg):
        msg = bytes(msg)
        if msg and (msg[0] & 0xF0) == 0xC0:
            self.programs.append(msg[1])
        elif msg[:1] == b"\xF0":
            self.sent.append(msg)
            if self.accepts and msg[6] == K.SEND_ID:
                self.held = K.rebuild(msg, K.unpack7(msg[10:-5]), K.REQ_PATTERN - 0x10)

    def request(self, msg, test, timeout):
        return self.held if test(self.held) else None


def _kit(tmp_path):
    root = str(tmp_path / "Patches")
    K.seed(root)
    return K.scan(root)[0]


def test_send_puts_the_kit_in_and_checks_it(tmp_path, monkeypatch):
    monkeypatch.setattr(K.time, "sleep", lambda s: None)
    kit = _kit(tmp_path)
    dev = SendFake(held=REAL_PATTERN)
    r = K.send_to_syntakt(dev, 14, kit, OTHER_PATTERN, name="PSYDUB")
    assert r["ok"] and "byte for byte" in r["note"]
    assert dev.programs == [kit.pgm, kit.pgm]                  # selected before reading and before reading back
    assert K.kit_payload(dev.held) == K.kit_payload(OTHER_PATTERN)
    held = K.unpack7(dev.held[10:-5])
    at = K.kit_at(held)
    assert held[at - K.NAME_BEFORE_KIT:at - K.NAME_BEFORE_KIT + 16].split(b"\0")[0] == b"PSYDUB"
    # the trigs of what was in the slot are still there
    a = K.unpack7(REAL_PATTERN[10:-5])
    assert held[:at - K.NAME_BEFORE_KIT] == a[:at - K.NAME_BEFORE_KIT]
    # and what was replaced is kept
    p = K.keep_backup(kit, r["backup"], when=0)
    assert os.path.exists(p) and open(p, "rb").read() == REAL_PATTERN


def test_send_whole_pattern_carries_the_trigs(tmp_path, monkeypatch):
    monkeypatch.setattr(K.time, "sleep", lambda s: None)
    dev = SendFake(held=REAL_PATTERN)
    r = K.send_to_syntakt(dev, 14, _kit(tmp_path), OTHER_PATTERN, whole=True)
    assert r["ok"]
    assert K.unpack7(dev.held[10:-5]) == K.unpack7(OTHER_PATTERN[10:-5])


def test_send_says_so_when_the_syntakt_ignores_it(tmp_path, monkeypatch):
    monkeypatch.setattr(K.time, "sleep", lambda s: None)
    dev = SendFake(held=REAL_PATTERN, accepts=False)
    r = K.send_to_syntakt(dev, 14, _kit(tmp_path), OTHER_PATTERN)
    assert not r["ok"] and "SYSEX RECEIVE" in r["note"]
    assert dev.held == REAL_PATTERN                            # and nothing was lost


def test_send_needs_an_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(K.time, "sleep", lambda s: None)

    class Dead(SendFake):
        def request(self, msg, test, timeout):
            return None
    with pytest.raises(K.KitReadError):
        K.send_to_syntakt(Dead(), 14, _kit(tmp_path), OTHER_PATTERN)


def test_sendable_picks_the_newest_kept_dump(tmp_path):
    kit = _kit(tmp_path)
    assert K.sendable(kit) == {}
    K.keep_read(kit, {"kit": REAL_KIT, "pattern": None, "sounds": ["x"] * 12}, when=0)
    first = K.sendable(kit)
    assert first and not first["whole"]
    K.keep_read(kit, {"kit": REAL_KIT, "pattern": REAL_PATTERN, "sounds": ["x"] * 12}, when=86400)
    best = K.sendable(kit)
    assert best["whole"] and best["when"] > first["when"]
    K.keep_backup(kit, REAL_PATTERN, when=172800)              # a backup is never offered as a source
    assert K.sendable(kit)["path"] == best["path"]


def test_recipes_is_its_own_section_after_sources(tmp_path, monkeypatch):
    """1.13 (Nigel, 1 Dec 2026): the Syntakt kits and the Sub 37 recipes are a RECIPES section of their own,
    straight after SOURCES — not branches at the foot of LIBRARY. An empty branch still shows, with a line
    saying how to fill it, because the section is where you go to look for these."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import json
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    for n in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    from sm.patches.library.db import DB
    from sm.patches.library import layout as L
    from sm.patches.ui.main_window import MainWindow
    root = tmp_path / "Patches"
    root.mkdir()
    db = DB(str(tmp_path / "p.db"))
    db.set_setting("library_root", str(root)); db.set_setting("reorganize_offered", "1")
    w = MainWindow(db)
    w.fill_tree()

    def heads():
        return [w.tree.topLevelItem(i).text(0) for i in range(w.tree.topLevelItemCount())]

    def head(text):
        return next(w.tree.topLevelItem(i) for i in range(w.tree.topLevelItemCount())
                    if w.tree.topLevelItem(i).text(0) == text)

    names = heads()
    assert "RECIPES" in names and names.index("RECIPES") == names.index("SOURCES  🔒") + 1
    lib = [lib_it.text(0) for lib_it in
           (head("LIBRARY").child(i) for i in range(head("LIBRARY").childCount()))]
    assert not any("kit" in t.lower() or "recipe" in t.lower() for t in lib), lib

    rec = head("RECIPES")
    kids = [rec.child(i).text(0) for i in range(rec.childCount())]
    assert kids[0].startswith("Syntakt kits  (7)") and kids[1] == "Sub 37 recipes  (0)"
    empty = rec.child(1)                                   # no recipes yet: the branch still says what to do
    assert empty.childCount() == 1 and "Request a patch" in empty.child(0).text(0)

    folder = L.ai_dir(str(root), "sub37", "Claude")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "BS219 Tar Pit.patch.json"), "w", encoding="utf-8") as f:
        json.dump({"name": "Tar Pit", "synth": "sub37", "type": "Bass", "values": {}}, f)
    w.fill_tree()
    rec = head("RECIPES")
    kids = [rec.child(i).text(0) for i in range(rec.childCount())]
    assert kids[1] == "Sub 37 recipes  (1)"
    w.tree.setCurrentItem(rec.child(1).child(0)); app.processEvents()
    assert w.center.currentIndex() == 4                     # the Sub 37 page, as before
    w.show_kits()
    assert w.center.currentIndex() == 3 and w.kitview.kit.slot == "A01"
    w.shutdown(); w.deleteLater()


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
    assert not kv.b_put.isEnabled() and "nothing to send" in kv.send_lbl.text()
    kv.get()
    assert kv.table.item(0, 5).text() == "JAB" and "Last read" in kv.read_lbl.text()
    assert "isn't named PSYDUB yet" in kv.read_lbl.text()
    # 1.4: what was read can now be sent back in one message
    assert kv.b_put.isEnabled() and "in one message" in kv.send_lbl.text()
    assert not kv.how.model().item(1).isEnabled()               # only a kit was kept, so not the whole pattern
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    Drv.dev = SendFake(held=REAL_PATTERN)
    Sess.drivers = {"syntakt": Drv()}
    kv.put()
    assert K.kit_payload(Drv.dev.held) == K.kit_payload(REAL_KIT)
    assert "read back and checked" in kv.status.text()
    held = K.unpack7(Drv.dev.held[10:-5])
    at = K.kit_at(held) - K.NAME_BEFORE_KIT
    assert held[at:at + 16].split(b"\0")[0] == b"PSYDUB"       # named for us
    kept = [f for f in os.listdir(os.path.join(kv.kit.folder, "Read")) if "replaced pattern" in f]
    assert len(kept) == 1

    # 1.6: Build from the recipe, pressed the way Nigel presses it. This is the path that raised NameError in
    # 1.6.0 because its import had not landed and no test came through here.
    assert kv.b_recipe.isEnabled()
    Drv.dev = SendFake(held=REAL_PATTERN)
    Sess.drivers = {"syntakt": Drv()}
    kv.from_recipe()
    assert "built from its recipe" in kv.status.text(), kv.status.text()
    from sm.patches.library import recipe as R
    held = K.unpack7(Drv.dev.held[10:-5])
    at = K.kit_at(held) + K.KIT_BEFORE_MARK
    assert held[at + R.MACHINE_BYTE] == R.CODE["BD MODERN"]      # A01 track 1 is BD MODERN
    assert held[at + 78] == 55                                   # its DEC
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




def test_both_sends_go_through_the_one_safe_path(tmp_path, monkeypatch):
    """1.5.2: Send kit and Send demo share kits.send_pattern, so the safe steps are written once. If a new send
    path appears that doesn't use it, this is the test that should fail."""
    from sm.patches.library import demo as D
    monkeypatch.setattr(K.time, "sleep", lambda s: None)
    kit = _kit(tmp_path)
    seen = []
    real = K.send_pattern
    monkeypatch.setattr(K, "send_pattern", lambda *a, **k: (seen.append(a[5]), real(*a, **k))[1])
    K.send_to_syntakt(SendFake(held=REAL_PATTERN), 14, kit, OTHER_PATTERN)
    from sm.patterns import model as M
    pat = M.load_pattern(os.path.join(HERE, "..", "sm", "data", "patterns", "Drums", "PCDR002 Velvet Drop.pmpat"))
    D.send_demo(SendFake(held=H16), 14, kit, pat)
    assert len(seen) == 2 and all(isinstance(t, str) and "byte for byte" in t for t in seen)


def test_select_then_read_is_how_every_send_starts(tmp_path, monkeypatch):
    """The position byte is ignored, so the slot must be selected before each read."""
    monkeypatch.setattr(K.time, "sleep", lambda s: None)
    dev = SendFake(held=REAL_PATTERN)
    K.send_to_syntakt(dev, 14, _kit(tmp_path), OTHER_PATTERN)
    assert dev.programs == [0, 0]                       # before the read, and again before the read-back
