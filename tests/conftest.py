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


@pytest.fixture(autouse=True)
def _no_first_run_guide(monkeypatch):
    """The Samples section's first-run guide is modal. A window left over from an earlier Samples test can still have
    it on a timer, and then it opened during a later test and hung the run: close it at once in every test."""
    from sm.samples.ui import first_run
    monkeypatch.setattr(first_run.FirstRunGuide, "exec", lambda self: 0)


def make_studio(root):
    """Studio with: PC01 (a real set), PT01 and PG03 (small sets), the TR01 and PS01 song folders from before the app,
    and the Patch Manager's and Sample Manager's index files."""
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
    os.makedirs(os.path.join(root, "Patches", "_Patch Manager"))
    with open(os.path.join(root, "Patches", "_Patch Manager", "index.json"), "w", encoding="utf-8") as f:
        json.dump({"format": "patch-manager-index", "schema": 1, "patches": [
            {"id": "BS014", "name": "Rolling Sub", "synth": "sub37", "type": "Bass", "hash": "b1", "factory": False,
             "file": "", "slots": [{"bank": 9, "slot": 0, "place": "10-01", "name": "Rolling Sub"}]},
            {"id": "PD003", "name": "Glass Choir", "synth": "take5", "type": "Pad", "hash": "p1", "factory": False,
             "file": "", "slots": [{"bank": 15, "slot": 14, "place": "U16-15", "name": "Glass Choir"}]},
            {"id": "LD011", "name": "Acid Gate", "synth": "take5", "type": "Lead", "hash": "l1", "factory": False,
             "file": "", "slots": []},
            {"id": "PD050", "name": "PT01", "synth": "sub37", "type": "Pad", "hash": "s1", "factory": False,
             "file": "", "slots": [{"bank": 15, "slot": 15, "place": "16-16", "name": "PT01"}]},
            {"id": "BL024", "name": "PT01A", "synth": "take5", "type": "Bell", "hash": "t1", "factory": False,
             "file": "", "slots": [{"bank": 15, "slot": 13, "place": "U16-14", "name": "PT01A"}]},
            {"id": "LD020", "name": "Deluge Lead", "synth": "deluge", "type": "Lead", "hash": "d1", "factory": False,
             "file": "", "slots": []}]}, f)
    os.makedirs(os.path.join(root, "Samples", "_Sample Manager"))
    with open(os.path.join(root, "Samples", "_Sample Manager", "index.json"), "w", encoding="utf-8") as f:
        json.dump({"format": "sample-manager-index", "schema": 1, "samples": [
            {"id": "HO0046", "label": "HO0046 Fun Hat", "name": "Fun Hat", "type": "Open hat", "audio": "a",
             "file": "Paid/V/Fun_Hat.wav"},
            {"id": "FX0040", "label": "FX0040 Transient", "name": "Transient", "type": "FX", "audio": "b",
             "file": "Free/X/transient.wav"}]}, f)
    return root


@pytest.fixture
def studio(tmp_path):
    from sm.studio import open_studio
    return open_studio(make_studio(str(tmp_path / "Studio")))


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
