"""Checking an MPC project's embedded kits against the standard (1.41)."""
import gzip
import time
import json
import os

import pytest

from sm import marker
from sm.kits.library import mpcnorm as N, mpcprojects as P
from sm.samples.library import typereg
from tests.conftest import pump_until



HEAD = "ACVS\n3.10.1.12\nSerialisableProjectData\njson\nLinux\n"

# Akai's own naming, which the sample-type registry reads: <Genre>-<Type>-<name>.
KIT = {1: "Techno-Kick-Zion Kick", 2: "Techno-Clap-Zion Clap", 3: "Techno-Hat-Zion Hat1",
       4: "Techno-Hat-Zion Hat2", 5: "Techno-Snare-Zion Snare"}


def _program(pads, notes, name="Techno-Kit-Zion", ptype=0):
    return {
        "name": name,
        "type": ptype,
        "drum": {"instruments": [{"layersv": [{"sampleName": pads.get(i + 1, "")}]} for i in range(128)]},
        "padNoteMap": {"noteForPad": {f"value{i}": notes[i] for i in range(128)}},
    }


def _chromatic():
    """Akai's default: pad 1 is note 36 and the pads run chromatically up."""
    return [(i + 36) % 128 for i in range(128)]


def _normalized(pads):
    """What the app would write: each voice's pad answers the standard's note for it."""
    notes = _chromatic()
    want = N.notes_of_standard()
    by_voice, _ = N.classify(pads)
    used = {}
    for voice, pad in by_voice.items():
        if voice in want:
            used[pad] = want[voice]
    # keep it a bijection: anything displaced takes a free number
    free = [n for n in range(128) if n not in used.values()]
    out = []
    for pad in range(1, 129):
        out.append(used[pad] if pad in used else free.pop(0))
    return out


def write_project(path, programs, head=HEAD):
    """A gzipped MPC 3 project. `programs` is [(track name, program dict)]."""
    body = {"data": {"tracks": [{"name": n, "program": pr} for n, pr in programs]}}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write((head + json.dumps(body)).encode())
    return path


def write_xml_project(path):
    """The MPC-V flavour: plain XML that names its programs and embeds none."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<Project><Version>'
                 "<File_Version>2.1</File_Version><Application>MPC-V</Application></Version>"
                 "<Tracks><Track><ProgramName>Submix 1</ProgramName></Track></Tracks></Project>")
    return path


# ---------------------------------------------------------------- what drift is
def test_a_kit_saved_before_it_was_normalized_reads_as_drifted(tmp_path):
    """The whole feature. The project keeps its own copy of the program, so normalizing the file on the
    card changes nothing inside a project already saved — the rows go on firing the OLD map."""
    p = write_project(str(tmp_path / "Song.xpj"), [("Kit", _program(KIT, _chromatic()))])
    pr = P.check(p)
    assert pr.embeds and len(pr.kits) == 1
    kit = pr.kits[0]
    assert kit.drift, "Akai's chromatic map is not the standard"
    out = {v: (a, w) for v, _pad, _s, a, w in kit.drift}
    # 1.57: measured against DRUMS-3, where the snare is 37 and the clap 41
    assert out["snare"] == (40, 37), out                    # pad 5, chromatic 36+4
    assert out["clap"] == (37, 41), out
    assert pr.state == "Re-load the kit"


def test_a_normalized_kit_reads_as_matching(tmp_path):
    p = write_project(str(tmp_path / "Song.xpj"), [("Kit", _program(KIT, _normalized(KIT)))])
    pr = P.check(p)
    assert pr.kits[0].drift == []
    assert pr.kits[0].ok
    assert pr.state == "Matches the standard"


def test_the_kick_landing_right_by_luck_is_not_reported(tmp_path):
    """Akai's chromatic default starts at 36, which IS the kick's note — so a drifted kit still plays its
    kick correctly, and saying otherwise would send him looking for a fault that isn't there."""
    p = write_project(str(tmp_path / "Song.xpj"), [("Kit", _program(KIT, _chromatic()))])
    assert "kick" not in [v for v, *_ in P.check(p).kits[0].drift]
    assert "kick" in P.check(p).kits[0].checked, "it was looked at, and found right"


def test_every_finding_carries_the_sample_that_produced_it(tmp_path):
    """A classifier that misreads a pad reports a drift that isn't one, so the reader has to be able to see
    which sample was read as which voice and judge it."""
    p = write_project(str(tmp_path / "Song.xpj"), [("Kit", _program(KIT, _chromatic()))])
    for voice, pad, sample, _a, _w in P.check(p).kits[0].drift:
        assert sample == KIT[pad], (voice, pad, sample)


# ---------------------------------------------------------------- what is not a kit
def test_only_a_type_0_track_is_a_drum_program(tmp_path):
    """Every one of a project's 29 tracks carries a padNoteMap — the submixes, the returns and the outputs
    too — so the map's presence proves nothing and the type is the filter."""
    progs = [("Kit", _program(KIT, _chromatic()))]
    for n, t in (("Submix 1", 8), ("Return 1", 7), ("Out 1/2", 9)):
        progs.append((n, _program({}, _chromatic(), name=n, ptype=t)))
    pr = P.check(write_project(str(tmp_path / "Song.xpj"), progs))
    assert [k.name for k in pr.kits] == ["Techno-Kit-Zion"]


def test_an_empty_program_is_not_a_drifted_one(tmp_path):
    """The MPC puts an empty `Drum 001` in every new project. It has no pads to be wrong about."""
    pr = P.check(write_project(str(tmp_path / "Song.xpj"),
                               [("Drum 001", _program({}, _chromatic(), name="Drum 001"))]))
    assert pr.kits[0].problem == "no samples on any pad"
    assert not pr.kits[0].drift
    assert pr.state == "No samples on any pad"


def test_an_empty_program_is_not_counted_against_a_real_one(tmp_path):
    """His HT01 holds `Drum 001` beside a real kit, and counting the empty one made a single finding read
    "Re-load 1 of 2"."""
    pr = P.check(write_project(str(tmp_path / "HT01.xpj"), [
        ("Drum 001", _program({}, _chromatic(), name="Drum 001")),
        ("Kit", _program(KIT, _chromatic())),
    ]))
    assert len(pr.kits) == 2 and len(pr.judged) == 1
    assert pr.state == "Re-load the kit"


def test_a_project_with_no_drum_track_says_so(tmp_path):
    pr = P.check(write_project(str(tmp_path / "Song.xpj"),
                               [("Submix 1", _program({}, _chromatic(), name="Submix 1", ptype=8))]))
    assert pr.kits == [] and pr.state == "No drum track"


def test_an_mpc_v_project_embeds_nothing_so_nothing_can_drift(tmp_path):
    """The older XML flavour names its programs with `<ProgramName>` and holds no map at all. Akai's own
    demo projects are this, and all 29 names in them are mixer plumbing."""
    pr = P.check(write_xml_project(str(tmp_path / "Demo.xpj")))
    assert not pr.embeds and pr.kits == [] and not pr.problem
    assert pr.state == "Nothing embedded"


# ---------------------------------------------------------------- reading, and not writing
def test_a_project_the_mpc_wrote_reads_at_all(tmp_path):
    """His projects carry `Linux` in the envelope's fifth line, because the MPC One runs Linux. Reading
    them is the reason the `Windows`-only split had to go."""
    p = write_project(str(tmp_path / "Song.xpj"), [("Kit", _program(KIT, _chromatic()))])
    assert gzip.open(p, "rb").read(80).decode().splitlines()[4] == "Linux"
    assert P.check(p).kits, "a Linux-written project still reads"


def test_a_file_that_will_not_read_is_listed_with_its_reason(tmp_path):
    p = str(tmp_path / "Half.xpj")
    with open(p, "wb") as fh:
        fh.write(b"\x1f\x8b not really a gzip file")
    pr = P.check(p)
    assert pr.problem and pr.kits == []
    assert pr.state.startswith("Can't read")


def test_checking_writes_nothing(tmp_path):
    p = write_project(str(tmp_path / "Song.xpj"), [("Kit", _program(KIT, _chromatic()))])
    before = (os.path.getmtime(p), open(p, "rb").read())
    P.check_all([("MPC drive", str(tmp_path))])
    assert (os.path.getmtime(p), open(p, "rb").read()) == before
    assert sorted(os.listdir(tmp_path)) == ["Song.xpj"]


# ---------------------------------------------------------------- finding them
def test_the_walk_skips_what_the_program_walk_skips(tmp_path):
    """A project inside `_[ProjectData]` is that project's own data, not a second project, and the app's
    own folder holds copies. Walking into either is how 1.33.5 and 1.33.8 each offered a backup as live
    work — in two different places, a release apart."""
    good = write_project(str(tmp_path / "Song.xpj"), [("Kit", _program(KIT, _chromatic()))])
    write_project(str(tmp_path / "Song_[ProjectData]" / "Inner.xpj"), [])
    write_project(str(tmp_path / "Kit_[TrackData]" / "Inner.xpj"), [])
    write_project(str(tmp_path / marker.NAME / "Backup.xpj"), [])
    write_project(str(tmp_path / "$RECYCLE.BIN" / "Gone.xpj"), [])
    assert P.find_projects(str(tmp_path)) == [good]


def test_the_walk_opens_nothing(tmp_path, monkeypatch):
    write_project(str(tmp_path / "Song.xpj"), [("Kit", _program(KIT, _chromatic()))])
    opened = []
    monkeypatch.setattr(P, "load", lambda p: opened.append(p))
    assert len(P.find_projects(str(tmp_path))) == 1
    assert opened == []


def test_places_finds_a_drive_by_the_layout_the_mpc_writes(tmp_path, monkeypatch):
    """Not by a drive letter, and not by asking which drive is "the internal one" — which drive holds what
    has already changed once, so this module must not claim to know."""
    drive = tmp_path / "F"
    (drive / P.PROJECTS_AT[0]).mkdir(parents=True)
    (tmp_path / "E" / "Expansions").mkdir(parents=True)
    from sm.samples.mpc import card as mpccard
    monkeypatch.setattr(mpccard, "drives", lambda: [str(drive), str(tmp_path / "E")])
    assert P.places() == [(str(drive), str(drive / P.PROJECTS_AT[0]))]


def test_places_finds_projects_at_a_card_root_too(tmp_path, monkeypatch):
    """1.48.1, and the whole of "Read MPC is not working". An SD card has no required layout and the MPC
    writes where it is pointed: his twelve projects are at `E:\\Projects`, while `F:\\MPC Documents\\Projects`
    exists and is EMPTY. Looking only under `MPC Documents` found the empty one and reported zero projects.

    Both are returned, and the empty one is kept - a place that was looked in is what lets the caller tell
    "no projects" from "nowhere to look"."""
    f, e = tmp_path / "F", tmp_path / "E"
    (f / P.PROJECTS_AT[0]).mkdir(parents=True)              # exists, empty, exactly as on his PC
    (e / "Projects").mkdir(parents=True)
    write_project(str(e / "Projects" / "IE01 Emerge.xpj"), [("Kit", 0)])
    from sm.samples.mpc import card as mpccard
    monkeypatch.setattr(mpccard, "drives", lambda: [str(f), str(e)])
    places = P.places()
    assert (str(e), str(e / "Projects")) in places
    assert (str(f), str(f / P.PROJECTS_AT[0])) in places
    found = [x for _label, folder in places for x in P.find_projects(folder)]
    assert [os.path.basename(x) for x in found] == ["IE01 Emerge.xpj"]


def test_a_drive_with_both_layouts_gives_both(tmp_path, monkeypatch):
    drive = tmp_path / "E"
    (drive / P.PROJECTS_AT[0]).mkdir(parents=True)
    (drive / "Projects").mkdir(parents=True)
    from sm.samples.mpc import card as mpccard
    monkeypatch.setattr(mpccard, "drives", lambda: [str(drive)])
    assert len(P.places()) == 2


def test_places_is_not_the_write_list(tmp_path):
    """`mpcnorm_ui.places()` is where the app may WRITE, and the MPC's own drive came off it on 9 December
    2026 and cannot be put back. Projects live on that drive. Reading is not writing — the same line
    Samples' Get from the MPC has always stood on — so this is a list of its own."""
    import inspect
    from sm.kits.ui import mpcnorm_ui
    assert P.places is not mpcnorm_ui.places
    assert "write" in inspect.getdoc(P.places).lower()


def test_check_all_counts_a_real_total(tmp_path):
    for n in ("A", "B", "C"):
        write_project(str(tmp_path / f"{n}.xpj"), [("Kit", _program(KIT, _chromatic()))])
    steps = []
    out = P.check_all([("MPC drive", str(tmp_path))], progress=lambda i, n, s="": steps.append((i, n)))
    assert len(out) == 3
    assert steps == [(0, 3), (1, 3), (2, 3)]


def test_a_projects_name_comes_off_the_file(tmp_path):
    p = write_project(str(tmp_path / "PT02 Fractal Dawn.xpj"), [("Kit", _program(KIT, _chromatic()))])
    assert P.check(p, "MPC drive").name == "PT02 Fractal Dawn"
    assert P.check(p, "MPC drive").where == "MPC drive"


def test_the_voices_line_names_them_in_note_order(tmp_path):
    p = write_project(str(tmp_path / "Song.xpj"), [("Kit", _program(KIT, _chromatic()))])
    line = P.check(p).kits[0].voices
    assert line and all(v in line for v in ("snare", "clap"))
    assert line.index("clap") > line.index("snare") or "snare" not in line


@pytest.mark.parametrize("n", [0, 1, 127])
def test_a_map_that_is_not_128_pads_is_a_problem_not_a_crash(tmp_path, n):
    prog = _program(KIT, _chromatic())
    prog["padNoteMap"]["noteForPad"] = {f"value{i}": i for i in range(n)}
    pr = P.check(write_project(str(tmp_path / "Song.xpj"), [("Kit", prog)]))
    assert pr.kits[0].problem and not pr.kits[0].drift


# ---------------------------------------------------------------- the window
@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _run_check(tmp_path, monkeypatch, projects):
    """Drive the real toolbar action against a real drive, with only *which drive* stubbed.

    The 1.34.3 rule: a UI harness must drive the function that reads the device, not be handed its answer.
    Three faults shipped in an hour because every test passed in its own dict and the one function that
    touched the card was never run.
    """
    from PySide6.QtWidgets import QApplication, QMessageBox
    from sm.kits.library import layout as L
    from sm.kits.ui import mpcprojects_ui as U
    from sm.kits.ui.main_window import MainWindow

    drive = tmp_path / "F"
    folder = drive / P.PROJECTS_AT[0]
    folder.mkdir(parents=True)
    for name, programs in projects:
        write_project(str(folder / f"{name}.xpj"), programs)

    root = str(tmp_path / "Kits")
    L.make_library(root)
    monkeypatch.setattr(P, "places", lambda: [(str(drive), str(folder))])

    seen = {}
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: seen.setdefault("info", a)))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: seen.setdefault("warn", a)))
    monkeypatch.setattr(U.MpcProjectsDialog, "exec", lambda self: seen.setdefault("dlg", self))

    w = MainWindow(root)
    w.scan()
    w.check_projects()
    pump_until(None, lambda: "dlg" in seen or "info" in seen or "warn" in seen)
    assert seen, "the job never finished: nothing was shown"
    return w, seen


def test_the_action_reads_the_drive_itself_and_shows_what_is_out(qapp, tmp_path, monkeypatch):
    w, seen = _run_check(tmp_path, monkeypatch, [
        ("HT01", [("Drum 001", _program({}, _chromatic(), name="Drum 001")),
                  ("Kit", _program(KIT, _chromatic()))]),
        ("WE01", [("Kit", _program(KIT, _normalized(KIT)))]),
    ])
    assert "warn" not in seen, seen
    dlg = seen["dlg"]
    assert [p.name for p in dlg.projects] == ["HT01", "WE01"]
    assert [p.name for p in dlg.projects if p.drifted] == ["HT01"]
    w.close()


def test_the_tree_puts_the_sample_name_on_every_finding(qapp, tmp_path, monkeypatch):
    w, seen = _run_check(tmp_path, monkeypatch, [("HT01", [("Kit", _program(KIT, _chromatic()))])])
    tree = seen["dlg"].tree
    top = tree.topLevelItem(0)
    assert top.text(0) == "HT01" and top.isExpanded(), "a finding opens itself; nothing to click to see it"
    kit = top.child(0)
    assert kit.childCount() >= 1
    for i in range(kit.childCount()):
        line = kit.child(i)
        assert "pad " in line.text(1) and "Zion" in line.text(1), line.text(1)
        assert "answers" in line.text(2) and "wants" in line.text(2)
    w.close()


def test_a_clean_result_still_opens_and_says_so(qapp, tmp_path, monkeypatch):
    w, seen = _run_check(tmp_path, monkeypatch, [("WE01", [("Kit", _program(KIT, _normalized(KIT)))])])
    dlg = seen["dlg"]
    assert "matches the standard" in dlg._headline(dlg.projects, [])
    assert not dlg.tree.topLevelItem(0).isExpanded(), "nothing to open when nothing is out"
    w.close()


def test_no_drive_is_a_message_not_a_crash(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from sm.kits.library import layout as L
    from sm.kits.ui.main_window import MainWindow
    root = str(tmp_path / "Kits")
    L.make_library(root)
    monkeypatch.setattr(P, "places", lambda: [])
    seen = {}
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: seen.setdefault("info", a)))
    w = MainWindow(root)
    w.check_projects()
    assert "info" in seen and "MPC Documents" in seen["info"][2]
    w.close()


def test_the_dialog_has_no_button_that_writes(qapp, tmp_path, monkeypatch):
    """The fix is on the instrument — a project embeds its own copy and the drive is never written to — so
    an action here would be a promise the app cannot keep."""
    from PySide6.QtWidgets import QPushButton
    w, seen = _run_check(tmp_path, monkeypatch, [("HT01", [("Kit", _program(KIT, _chromatic()))])])
    labels = [b.text() for b in seen["dlg"].findChildren(QPushButton)]
    assert labels == ["Close"], labels
    w.close()


def test_every_hook_the_mixin_calls_exists_on_the_window(qapp, tmp_path):
    """1.34.3's second test, for this mixin: `_mpc_progress` and `_mpc_step` come from MpcNormMixin, and a
    rename there would leave this one calling a method that is not there."""
    import inspect
    import re
    from sm.kits.ui import mpcprojects_ui as U
    from sm.kits.ui.main_window import MainWindow
    src = inspect.getsource(U.MpcProjectsMixin)
    for name in set(re.findall(r"self\.(_?\w+)\(", src)):
        assert hasattr(MainWindow, name), f"MpcProjectsMixin calls self.{name}(), which MainWindow has not"


def test_the_project_walk_skips_the_cards_trash(tmp_path):
    """Same reason as the program walk (1.41.3): a project in the bin is not a project to report on."""
    from sm import trash
    good = write_project(str(tmp_path / "Song.xpj"), [("Kit", _program(KIT, _chromatic()))])
    for name in trash.ALL:
        write_project(str(tmp_path / name / "2026-12-10 0020" / f"Binned {name}.xpj"), [])
    assert P.find_projects(str(tmp_path)) == [good]
