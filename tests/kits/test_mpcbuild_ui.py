"""1.63: the Build MPC kit window, driven through its own widgets against a real Samples database and real WAVs.
A harness handed its answer proves nothing (1.34.2); this one reads the library the way the window does."""
from __future__ import annotations

import os

import numpy as np
import pytest
import soundfile as sf

from sm.kits.library import layout as L
from sm.kits.library import mpcbuild as B

SAMPLES = [  # (type, code, num, name)
    ("Kick", "KK", 46, "909 Kick"), ("Kick", "KK", 47, "Deep Kick"), ("Snare", "SN", 31, "909 Snare"),
    ("Closed hat", "HC", 20, "909 CH"), ("Tom", "TM", 1, "Tom low"), ("Tom", "TM", 2, "Tom high"),
    ("Percussion", "PC", 5, "Conga"), ("FX", "FX", 9, "Riser"), ("Rumble", "RU", 3, "Sub Kick"),
]


@pytest.fixture
def world(tmp_path, qapp):
    from sm.samples.library.db import LibraryDB
    sroot = str(tmp_path / "Samples")
    db = LibraryDB(str(tmp_path / "library.db"))
    for typ, code, num, name in SAMPLES:
        rel = f"Factory/Pack/{name}.wav"
        path = os.path.join(sroot, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        sf.write(path, np.full((800, 1), 0.2, dtype=np.float32), 44100)
        audio = f"a-{code}{num}"
        db.con.execute("INSERT INTO sample(rel, area, source, level1, level2, name, file, audio) "
                       "VALUES (?,?,?,?,?,?,?,?)", (rel, "Library", "Factory", "Pack", "", name + ".wav", rel, audio))
        db.con.execute("INSERT INTO stype(rel, types, loop, why, ver) VALUES (?,?,0,'',1)", (rel, f",{typ},"))
        db.con.execute("INSERT INTO listed(audio, rel, folder, loop) VALUES (?,?,?,0)", (audio, rel, typ))
        db.con.execute("INSERT INTO sid(audio, code, num, name) VALUES (?,?,?,?)", (audio, code, num, name))
    db.con.commit()
    kroot = str(tmp_path / "Kits")
    L.make_library(kroot)
    return kroot, db, sroot


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def dialog(world, **kw):
    from sm.kits.ui.mpcbuild_ui import BuildDialog
    kroot, db, sroot = world
    return BuildDialog(None, kroot, sample_db=db, samples_root=sroot, **kw)


def ids_listed(d) -> list:
    return [d.list.item(r, 0).text() for r in range(d.list.rowCount())]


def test_each_pad_offers_its_own_type_first(world):
    d = dialog(world, new={"kind": "user", "genre": "PG", "name": "Night Drive"})
    assert sorted(ids_listed(d)) == ["KK0046", "KK0047"], "A01 is the kick"
    d.choose(16, play=False)
    assert ids_listed(d) == ["RU0003", "KK0046", "KK0047"], "B01: rumbles, then kicks"
    d.choose(12, play=False)
    assert ids_listed(d) == ["PC0005", "FX0009"], "Perc/FX: percussion, then FX"
    d.choose(11, play=False)
    assert ids_listed(d)[0] == "TM0002", "Tom 3 high: the tom whose name says high, first"
    d.all_types.setChecked(True)
    assert len(ids_listed(d)) == len(SAMPLES)
    d.dirty = False
    d.close()


def test_pick_set_and_save_a_library_kit(world):
    kroot, _db, _s = world
    d = dialog(world, new={"kind": "user", "genre": "PG", "name": "Night Drive"})
    d.list.setCurrentCell(0, 0)
    d.use_row()                                        # Enter on the highlighted row
    d.choose(2, play=False); d.list.setCurrentCell(0, 0); d.use_row()
    d.tune.setValue(5)
    d.choose(1, play=False); d.list.setCurrentCell(0, 0); d.use_row()
    d.level.setValue(-12.0)
    assert d.pads[2].choke == 1 and d.pads[3].choke == 1, "the hats choke each other by default"
    assert d.save()
    prog = os.path.join(L.user_dir(kroot, "mpc"), "PGMP001 Night Drive.xpm")
    assert d.program == prog and os.path.isfile(prog)
    back = B.read_pads(prog)
    assert back[0].file == "KK0046 909 Kick.wav" and back[2].file == "HC0020 909 CH.wav"
    assert back[2].tune == 5 and back[1].db == -12.0
    rec = B.load_record(kroot)["PGMP001 Night Drive"]
    assert rec["pads"]["A01"]["sid"] == "KK0046" and rec["pads"]["A01"]["audio"] == "a-KK46"
    d.close()


def test_a_kit_with_no_kick_saves_but_does_not_send(world):
    d = dialog(world, new={"kind": "user", "genre": "PG", "name": "No Kick"})
    d.choose(1, play=False); d.list.setCurrentCell(0, 0); d.use_row()
    assert not d.send_btn.isEnabled()
    assert d.save()
    d.close()


def test_editing_opens_the_kit_as_it_was_saved(world):
    kroot, _db, _s = world
    d = dialog(world, new={"kind": "songs", "song": "PG04", "song_label": "PG04 Ember Gate", "name": "Ember Kit"})
    d.list.setCurrentCell(0, 0); d.use_row()
    d.pan.setValue(-50)
    assert d.save()
    prog = d.program
    d.close()
    e = dialog(world, program=prog)
    assert e.pads[0].file == "KK0046 909 Kick.wav" and e.pads[0].pan == 0.0
    assert e.pan_lbl.text() == "L50"
    e.close()
    built = B.scan(kroot)[0]
    assert built.song == "PG04" and built.kind == "songs"


def test_the_kits_window_lists_built_kits_and_syncs(world, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog
    from sm.kits.ui import main_window as KW
    from sm.kits.ui import mpcbuild_ui as UI
    kroot, db, sroot = world
    d = dialog(world, new={"kind": "user", "genre": "PG", "name": "Listed"})
    d.list.setCurrentCell(0, 0); d.use_row(); d.save(); d.close()

    class Hooks:
        def songs(self): return [("PG04", "PG04 Ember Gate")]
        def sample_db(self): return db
        def samples_root(self): return sroot
    w = KW.MainWindow(kroot, hooks=Hooks())
    w.scan()
    built = [k for k in w.kits if getattr(k, "built", False)]
    assert [k.name for k in built] == ["PGMP001 Listed"]
    assert built[0].state.endswith("not sent")
    card = os.path.join(str(tmp_path), "card")
    os.makedirs(os.path.join(card, "Samples", "_Studio Manager"))
    open(os.path.join(card, "Samples", "_Studio Manager", "card.json"), "w").write("{}")
    monkeypatch.setattr(UI, "mpc_card", lambda: card)
    monkeypatch.setattr(B, "mpc_places", lambda c="": [("card", os.path.join(card, "Kits"))])
    shown = {}

    def fake_exec(self):
        shown["states"] = [ln.state for ln in self.lines]
        shown["chosen"] = [k for _ln, k in self.chosen()]
        return QDialog.Accepted
    monkeypatch.setattr(UI.SyncDialog, "exec", fake_exec)
    monkeypatch.setattr(KW.QMessageBox, "information", lambda *a, **k: None)
    from tests.conftest import pump_until
    from PySide6.QtWidgets import QApplication
    w.sync_kits()
    assert pump_until(QApplication.instance(), lambda: "states" in shown, 10)
    assert shown == {"states": ["not-sent"], "chosen": ["send"]}
    assert pump_until(QApplication.instance(),
                      lambda: os.path.isfile(os.path.join(card, "Kits", "PGMP001 Listed.xpm")), 5)


def test_a_pc_with_no_audio_output_still_builds(world):
    """1.63.0's first CI run: the Windows runner has PortAudio and no output device, so play() raised
    PortAudioError out of Use on pad and took the pick down with it. Hearing a pad is a help, not a step."""
    d = dialog(world, new={"kind": "user", "genre": "PG", "name": "Silent PC"})

    class Deaf:
        available, error = True, ""

        def play(self, *_a, **_k):
            raise RuntimeError("Error querying device -1")

        def stop(self):
            pass
    d.player = Deaf()
    d.list.setCurrentCell(0, 0)
    d.use_row()
    assert d.pads[0].source and "Couldn't play" in d.status.text()
    d.dirty = False
    d.close()
