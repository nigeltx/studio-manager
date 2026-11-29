"""Shared test setup: every test gets its own app-data folder, and a small Studio folder to work on."""
import json
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")


@pytest.fixture(autouse=True)
def _appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))


@pytest.fixture(autouse=True)
def _no_retiring(monkeypatch):
    """1.0's one-time tidy (uninstall offer, index files to Archive) would move the test Studio's index files: it has
    its own test, which calls it directly."""
    from sm.ui.main_window import MainWindow
    monkeypatch.setattr(MainWindow, "retire_old_apps", lambda self, ask=True: None)


def make_studio(root, seed=True):
    """Studio with: PC01 (a real set), PT01 and PG03 (small sets), the TR01 and PS01 song folders from before the app,
    and a few patches and samples in the Patches and Samples databases (seed_libraries)."""
    os.makedirs(os.path.join(root, "Patterns", "Claude", "Psychill", "PC01 Velvet Dusk"))
    shutil.copy(os.path.join(DATA, "PC01.pmset"), os.path.join(root, "Patterns", "Claude", "Psychill",
                                                               "PC01 Velvet Dusk", "PC01.pmset"))
    for sid, name, genre, key in (("PT01", "Obsidian Current", "psytrance", "F#"), ("PG03", "Saffron Coil", "psygoa", "E")):
        d = os.path.join(root, "Patterns", "Claude", genre.title(), f"{sid} {name}")
        os.makedirs(d)
        with open(os.path.join(d, sid + ".pmset"), "w", encoding="utf-8") as f:
            json.dump({"format": "pattern-manager-set", "schema": 1, "revision": 1, "id": sid, "name": name,
                       "genre": genre, "bpm": 145, "swing": 50, "key": {"root": key, "scale": "minor"},
                       "drum_kit": "A06" if sid == "PT01" else "A05",
                       "sections": [{"id": "intro", "name": "Intro", "bars": 16}, {"id": "grv", "name": "Groove", "bars": 32},
                                    {"id": "drop", "name": "Drop", "bars": 32}, {"id": "outro", "name": "Outro", "bars": 16}],
                       "arrangement": [["intro", 16], ["grv", 32], ["drop", 32], ["outro", 16]],
                       "parts": [], "patterns": [{"id": f"{sid} DR1 Intro", "part": "drums", "section": "intro"}]}, f)
    os.makedirs(os.path.join(root, "Patterns", "Claude", "Psytrance", "PT01 Obsidian Current", "Archive"))
    for d in ("TR01", "PS01 Fractal Dawn"):
        os.makedirs(os.path.join(root, "Songs", d))
    os.makedirs(os.path.join(root, "Patches"))
    if seed:
        seed_libraries()
    return root


@pytest.fixture
def studio(tmp_path):
    from sm.studio import open_studio
    root = make_studio(str(tmp_path / "Studio"))
    return open_studio(root, *seed_libraries())


SONG_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<song firmwareVersion="c1.3.0">
 <instruments>
  <midi channel="14" suffix="-1" />
  <midi channel="15" suffix="-1" />
  <sound presetName="Deluge Lead" />
  <kit presetName="SYNTAKT">
   <soundSources>
    <sound name="FX"><osc1 type="sample" fileName="SAMPLES/FX/FX0040_TRANSIENT.WAV" /></sound>
    <sound name="HAT"><osc1 type="sample" fileName="SAMPLES/DRUMS/OPEN HAT/HO0046_FUN_HAT.WAV" /></sound>
    <sound name="OLD"><osc1 type="sample"><fileName>SAMPLES/MISC/odd one.wav</fileName></osc1></sound>
   </soundSources>
  </kit>
 </instruments>
 <sessionClips>
  <instrumentClip midiChannel="14" midiBank="128" />
  <instrumentClip midiChannel="15" midiSub="15" midiPGM="14" />
 </sessionClips>
</song>
"""


@pytest.hookimpl(trylast=True)
def pytest_unconfigure(config):
    """Leave as soon as the run is over, with pytest's own result. Tearing down the many Qt windows the section tests
    leave (and their reader threads) at interpreter exit crashes now and then — a segfault on Linux, exit code 1 on
    the Windows build of 1.0.0 after '233 passed' — and that isn't a test result."""
    import os
    import sys
    sys.stdout.flush(); sys.stderr.flush()
    status = getattr(config, "_sm_exitstatus", None)
    if status is not None:
        os._exit(int(status))


def pytest_sessionfinish(session, exitstatus):
    session.config._sm_exitstatus = exitstatus


PATCHES = [  # id, name, synth, type, hash, slots (bank, slot, place)
    ("BS014", "Rolling Sub", "sub37", "Bass", "b1", [(9, 0, "10-01")]),
    ("PD003", "Glass Choir", "take5", "Pad", "p1", [(15, 14, "U16-15")]),
    ("LD011", "Acid Gate", "take5", "Lead", "l1", []),
    ("PD050", "PT01", "sub37", "Pad", "s1", [(15, 15, "16-16")]),
    ("BL024", "PT01A", "take5", "Bell", "t1", [(15, 13, "U16-14")]),
    ("LD020", "Deluge Lead", "deluge", "Lead", "d1", [])]
SAMPLES = [  # code, number, name, type list, audio, library file
    ("HO", 46, "Fun Hat", "Open hat", "a", "Paid/V/Fun_Hat.wav"),
    ("FX", 40, "Transient", "FX", "b", "Free/X/transient.wav")]


def seed_libraries():
    """Put PATCHES and SAMPLES straight into this test's Patches and Samples databases (in its own LOCALAPPDATA), as
    if each section had scanned them. Returns the two databases."""
    from sm.patches.library.db import DB
    from sm.samples.library.db import LibraryDB
    from sm.samples.settings import app_dir
    pdb = DB()
    for pid, name, synth, typ, h, slots in PATCHES:
        pdb.con.execute("INSERT OR IGNORE INTO patch(synth, name, hash, data, kind) VALUES (?,?,?,?,'sound')",
                        (synth, name, h, b""))
        pdb.con.execute("INSERT OR IGNORE INTO pid(hash, code, num) VALUES (?,?,?)", (h, pid[:2], int(pid[2:])))
        pdb.con.execute("INSERT OR REPLACE INTO pid_last(code, last) VALUES (?, MAX(?, COALESCE((SELECT last FROM "
                        "pid_last WHERE code=?), 0)))", (pid[:2], int(pid[2:]), pid[:2]))
        pdb.con.execute("INSERT OR IGNORE INTO type_user(hash, types) VALUES (?,?)", (h, "," + typ + ","))
        for bank, slot, place in slots:
            pdb.con.execute("INSERT OR IGNORE INTO slot_state(synth, bank, slot, hash, place, name) VALUES (?,?,?,?,?,?)",
                            (synth, bank, slot, h, place, name))
    pdb.con.commit()
    sdb = LibraryDB(os.path.join(app_dir(), "library.db"))
    for code, num, name, folder, audio, rel in SAMPLES:
        sdb.con.execute("INSERT OR IGNORE INTO sid(audio, code, num, name) VALUES (?,?,?,?)", (audio, code, num, name))
        sdb.con.execute("INSERT OR IGNORE INTO sid_last(code, last) VALUES (?,?)", (code, num))
        sdb.con.execute("INSERT OR IGNORE INTO listed(audio, rel, folder, loop) VALUES (?,?,?,0)", (audio, rel, folder))
    sdb.con.commit()
    return pdb, sdb


def old_index_files(root):
    """The index files the Patch Manager and Sample Manager wrote before 1.0 (for 1.0's tidy, which archives them)."""
    for lib, app in (("Patches", "Patch Manager"), ("Samples", "Sample Manager")):
        os.makedirs(os.path.join(root, lib, "_" + app), exist_ok=True)
        with open(os.path.join(root, lib, "_" + app, "index.json"), "w", encoding="utf-8") as f:
            json.dump({"format": "old index"}, f)
