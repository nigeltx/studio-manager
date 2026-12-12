"""Shared test setup: every test gets its own app-data folder, and a small Studio folder to work on."""
import json
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sm.patterns import library as L        # noqa: E402  (after sys.path)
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
    """Studio with: a small pattern library (PCDR001, PCDR002, PCBS001, PCCH001, PCLD001 — sm/data/patterns), the
    TR01 and PS01 song folders from before the app, and a few patches and samples in the Patches and Samples databases
    (seed_libraries)."""
    lib = os.path.join(root, "Patterns", L.CLAUDE, "Psy", "Chill")
    shutil.copytree(os.path.join(HERE, "..", "sm", "data", "patterns"), lib)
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


SONGS = {"PC01": ("Velvet Dusk", "psy chill", 100, "D", "phrygian"),
         "PT01": ("Obsidian Current", "psy trance", 145, "F#", "minor"),
         "PG03": ("Saffron Coil", "psy goa", 145, "E", "minor")}


def make_song(studio, sid):
    """A card for one of the test songs, with its key, tempo and a four-section arrangement (1.1: the card's own)."""
    from sm import song as S
    name, genre, bpm, root, scale = SONGS[sid]
    s = S.new(sid, name, genre)
    s.d.update({"bpm": bpm, "key": {"root": root, "scale": scale},
                "arrangement": [["intro", 16], ["grv", 32], ["drop", 32], ["outro", 16]],
                "section_names": {"intro": "Intro", "grv": "Groove", "drop": "Drop", "outro": "Outro"}})
    return studio._add(s)


@pytest.fixture(autouse=True)
def _genre_table_restored():
    """The genre list is global, and a test that edits it (Settings › Genres) used to leave it edited for
    every test after. Since 1.12 more things read it — the folders a pattern lives in, a kit's two names —
    so it is put back after every test."""
    from sm import genres as G
    was = (dict(G.FAMILIES), dict(G.SUBS), dict(G.GENRES), dict(G.SHORTS))
    yield
    for table, saved in zip((G.FAMILIES, G.SUBS, G.GENRES, G.SHORTS), was):
        table.clear()
        table.update(saved)
    for fn in G.LISTENERS:
        fn()


def pump_until(app, ready, seconds: float = 5.0) -> bool:
    """Run the Qt event loop until `ready()` is true, or `seconds` have passed. Returns whether it came true.

    Every test that waits on `sm/ui/jobs.py` must wait on the CLOCK, not on a count of turns. A bare
    `for _ in range(600): app.processEvents()` can finish all 600 turns before the job thread has had any
    time at all — `processEvents` yields to Qt, not to Python's scheduler — so such a loop passes or fails
    on how warm the interpreter happens to be. Both the 1.34.3 genres test and the 1.41 projects tests
    passed only because another test file ran ahead of them and lost that race on their behalf; run on
    their own, they failed. The sleep is what actually lets the worker run.
    """
    import time as _time
    from PySide6.QtWidgets import QApplication

    app = app or QApplication.instance()
    deadline = _time.monotonic() + seconds
    while _time.monotonic() < deadline:
        app.processEvents()
        if ready():
            return True
        _time.sleep(0.005)
    app.processEvents()
    return bool(ready())


@pytest.fixture
def studio_root(tmp_path):
    """A small Studio folder on disk, for tests that need a real `Studio` rather than a fake one."""
    return make_studio(str(tmp_path / "Studio"), seed=False)
