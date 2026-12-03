"""Send to Deluge (spec 0.2, 11.7): plan, temp name, read-back, rename, the trash folder, undo — for single
patterns. The folder's name comes from sm.trash, so renaming it again cannot leave this test asserting the old
one (1.23)."""
import json
import os
import shutil

from sm import trash
from sm.patterns import deluge as dl
from sm.patterns import library as L
from sm.patterns import model as m
from sm.patterns import send as sd
from tests.patterns.conftest import DATA
from tests.patterns.test_library import make_lib


def lib_and_card(tmp_path, db):
    root = make_lib(tmp_path)
    card = tmp_path / "card"
    (card / "PATTERNS").mkdir(parents=True)
    return root, str(card), L.scan(root, db)


def test_new_then_replace_then_undo(tmp_path, db):
    root, card, lib = lib_and_card(tmp_path, db)
    t = sd.CardTarget(card)
    plan = sd.make_plan(lib.claude, t.read_all(), lib)
    assert plan.counts()["new"] == 5
    assert {ln.path for ln in plan.lines} >= {"PATTERNS/MELODIC/Psy/Chill/PCBS001 Velvet Roll.XML",
                                              "PATTERNS/RHYTHMIC/KIT/Psy/Chill/PCDR001 Velvet Groove.XML"}
    sd.apply(plan, t, stamp="S1")
    rec1 = sd.record(plan)
    files = t.read_all()
    assert len(files) == 5 and not any(f["path"].endswith(".TMP") for f in files)
    # revision 2 of PCDR001: the older one to Archive
    folder = os.path.join(root, L.CLAUDE, "Psy", "Chill", "Drums")
    path = os.path.join(folder, "PCDR001 Velvet Groove.pmpat")
    d = json.load(open(path))
    os.makedirs(os.path.join(folder, "Archive"))
    shutil.move(path, os.path.join(folder, "Archive", "PCDR001 r1.pmpat"))
    d["revision"] = 2
    d["notes"] = [n for n in d["notes"] if n[2] != "shaker"]
    json.dump(d, open(path, "w"))
    lib = L.scan(root, db)
    assert dl.states_by_pattern(files, lib)["PCDR001"] == "old"
    plan = sd.make_plan(lib.claude, files, lib)
    assert plan.counts() == {"new": 0, "replace": 1, "rename": 0, "uptodate": 4, "blocked": 0}
    sd.apply(plan, t, stamp="S2")
    rec = sd.record(plan)
    assert os.path.exists(os.path.join(card, trash.NAME, "S2", "PATTERNS", "RHYTHMIC", "KIT", "Psy", "Chill",
                                       "PCDR001 Velvet Groove.XML"))
    files = t.read_all()
    assert dl.states_by_pattern(files, lib)["PCDR001"] == "current"
    steps = sd.undo_plan(rec)
    sd.apply_undo(steps, t, files)
    assert all(s_["result"] == "done" for s_ in steps)
    files = t.read_all()
    assert dl.states_by_pattern(files, lib)["PCDR001"] == "old"
    steps = sd.undo_plan(rec1)
    sd.apply_undo(steps, t, files)
    assert all(s_["result"] == "done" for s_ in steps)
    assert t.read_all() == []


def test_a_file_moved_on_the_card_is_renamed(tmp_path, db):
    root, card, lib = lib_and_card(tmp_path, db)
    p = lib.find("PCBS001")
    f = os.path.join(card, "PATTERNS", "MELODIC", "Psy", "Chill", "my bass.XML")
    os.makedirs(os.path.dirname(f))
    open(f, "w").write(m.deluge_xml(p))
    t = sd.CardTarget(card)
    plan = sd.make_plan([p], t.read_all(), lib)
    assert plan.lines[0].kind == "rename" and plan.lines[0].old.endswith("my bass.XML")


def test_a_file_of_yours_is_never_overwritten(tmp_path, db):
    root, card, lib = lib_and_card(tmp_path, db)
    p = os.path.join(card, "PATTERNS", "RHYTHMIC", "KIT", "Psy", "Chill", "PCDR002 Velvet Drop.XML")
    os.makedirs(os.path.dirname(p))
    shutil.copy(os.path.join(DATA, "bench", "Test Kit.XML"), p)
    before = open(p, "rb").read()
    t = sd.CardTarget(card)
    plan = sd.make_plan(lib.claude, t.read_all(), lib)
    assert plan.counts()["blocked"] == 1
    sd.apply(plan, t)
    assert open(p, "rb").read() == before


def test_a_bad_read_back_replaces_nothing(tmp_path, db):
    root, card, lib = lib_and_card(tmp_path, db)

    class Flaky(sd.CardTarget):
        def read(self, rel):
            return super().read(rel)[:-1] if rel.endswith(".TMP") else super().read(rel)
    t = Flaky(card)
    plan = sd.make_plan(lib.claude[:2], t.read_all(), lib)
    sd.apply(plan, t)
    assert all(ln.result.startswith("failed") for ln in plan.todo())
    assert [f for f in t.read_all()] == []


def test_send_over_usb_to_a_fake_deluge(tmp_path, db):
    from sm.usb.link import DelugeLink
    from tests.patterns.fake_deluge import FakeDeluge
    root, card, lib = lib_and_card(tmp_path, db)
    L.make_song_copy(root, lib.find("PCDR001"), "PG01", "PG01 Ember Gate")
    lib = L.scan(root, db)
    link = DelugeLink(FakeDeluge(card), timeout=2)
    link.start_session()
    t = sd.UsbTarget(link)
    plan = sd.make_plan(lib.claude + lib.copies, t.read_all(), lib)
    assert plan.counts()["new"] == 6
    imp = m.read_deluge(open(os.path.join(DATA, "bench", "Test Synth.XML"), "rb").read(), "Test Synth")
    imp.pid, imp.source = "PCLD002", "imported"
    plan2 = sd.make_plan([imp], t.read_all(), lib)
    assert plan2.lines[0].kind == "new" and plan2.lines[0].path == "PATTERNS/MELODIC/Imported/PCLD002 Test Synth.XML"
    sd.apply(plan, t)
    sd.apply(plan2, t)
    assert all(ln.result == "done" for ln in plan.todo() + plan2.todo())
    names = sorted(f["path"] for f in t.read_all())
    assert "PATTERNS/MELODIC/Imported/PCLD002 Test Synth.XML" in names
    assert "PATTERNS/RHYTHMIC/KIT/PG01 Ember Gate/PG01 DR Drums.XML" in names
