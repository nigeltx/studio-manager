"""TARGETS › TR-8S in the main window (1.45).

Against a real card and a seeded library, because that is the only arrangement that has ever caught anything
here: 1.31.0 shipped a crash that a harness with an empty library could not reach, and 1.42.2 shipped a target
that was never looked for because the only test drove a refresh with the other devices present.
"""
from __future__ import annotations

import os
import struct

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def wav(path: str, tone: int = 1) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    d = struct.pack("<h", tone) * 64
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(d)) + b"WAVEfmt "
                + struct.pack("<IHHIIHH", 16, 1, 1, 44100, 88200, 2, 16) + b"data" + struct.pack("<I", len(d)) + d)
    return path


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    from PySide6.QtWidgets import QApplication, QMessageBox
    from sm.samples.settings import Settings
    from sm.samples.ui.main_window import MainWindow
    from sm.samples.tr8s import card as T

    app = QApplication.instance() or QApplication([])
    for n in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(MainWindow, "_scan_library", lambda self, quiet=False, then=None: None)

    w = MainWindow(Settings.load())
    w.settings["library_root"] = str(tmp_path / "lib")
    rows = []
    for i, (sid, name, types) in enumerate((("KK0046", "Fun Kick", ",Kick,"),
                                            ("SN0012", "Tight Snare", ",Snare,"))):
        wav(os.path.join(w.settings["library_root"], "User", f"{name}.wav"), tone=i + 1)
        rows.append({"rel": f"User/{name}.wav", "area": "Sources", "audio": f"h{i}", "source": "User",
                     "level1": "", "level2": "", "name": f"{name}.wav", "size": 400, "mtime": 0,
                     "container": "WAV", "header": "PCM", "rate": 44100, "bits": 16, "channels": 1,
                     "frames": 64, "loop_start": None, "loop_end": None, "root_note": None, "plays": 1,
                     "native": 1, "problems": "", "error": None, "types": types, "is_loop": 0,
                     "type_why": "file name", "type_by_user": 0, "sid": sid, "sid_name": name})
    w.libdb.upsert(rows)
    w.libdb.refresh_view()
    # What a real scan does on the way out: the library's rows have changed, so the generation counter moves
    # and the caches keyed on it (`_lib_by_sid`, `_lib_counts`) are dropped. Seeding the database behind the
    # window's back is the fixture's artifice, so it has to do this part itself.
    w._rows_gen += 1
    assigned = {r["audio"]: (r["sid"], r["sid_name"]) for r in w.libdb.query(listed=True, limit=100)}

    root = str(tmp_path / "F_drive")
    os.makedirs(os.path.join(root, *T.SAMPLES.split("/")))
    T.claim(root)
    w.settings["tr8s_card"] = root
    yield w, root, assigned
    w.close()


def test_the_card_is_looked_for_with_no_other_device_present(win, monkeypatch):
    """The 1.42.2 lesson, applied before it could be repeated. `_mpc_open` sat inside a condition on the
    Deluge's card or the Syntakt, so with neither — the ordinary state — it never ran and the tree kept the
    words the init writes. This drives the real `_refresh` with both of those absent."""
    w, root, _ = win
    w.card = None
    w.syn = None
    w.tr8s = None
    w.tr8s_state = "not looked for yet"
    w._refresh()
    assert w.tr8s is not None, "a target with its own drive must be sought whatever else is plugged in"
    assert w.tr8s.root == root


def test_a_missing_card_is_the_ordinary_state_and_says_how_to_mount_one(win):
    """Storage mode is a reboot Nigel has to choose, so no card is normal — the tree says how to get one
    rather than showing an empty list, which would read as a TR-8S with nothing on it."""
    w, root, _ = win
    w.settings["tr8s_card"] = str(root) + "-gone"
    from sm.samples.tr8s import card as T
    import sm.samples.ui.tr8s_ui as ui
    object.__setattr__(T, "candidates", lambda: [])
    w._tr8s_open()
    assert w.tr8s is None
    assert "SHIFT" in w.tr8s_state or "set up" in w.tr8s_state
    assert "SHIFT" in ui.STORAGE and "not answer MIDI" in ui.STORAGE


def test_a_sent_sample_is_matched_back_by_its_id_and_typed_from_the_library(win, tmp_path):
    """The whole point of naming the card file after the ID: the type comes from the library, not a guess."""
    from sm.samples.tr8s import card as T
    w, root, assigned = win
    c = T.Tr8sCard.open(root)
    sid, name = assigned["h0"]
    src = wav(str(tmp_path / "src.wav"))
    c.send(src, c.dest_for("Kick", f"{sid} {name}"))

    w._tr8s_open()
    assert w.tr8s is not None and len(w.tr8s.found) == 1
    f = w.tr8s.found[0]
    # Matched to the library by the ID in the name, which is what `factory=False` means here — the type then
    # comes from that library row rather than from a guess at the file name. (`refresh_view` decides what the
    # type actually is, so the assertion is that it came from the library, not which type it picked.)
    assert f.sid == sid and not f.factory
    assert w.tr8s_types[f.rel], "a matched file is typed from its library row"
    assert w.tr8s.by_sid()[sid].rel == f.rel


def test_a_sample_put_there_by_hand_is_listed_and_typed_from_its_folder(win):
    """A card full of hand-imported sounds must not read as empty — 1.31.2 on the MPC. On this card the folder
    under SAMPLE is a type name, which makes it a better hint than the MPC had."""
    from sm.samples.tr8s import card as T
    w, root, _ = win
    wav(os.path.join(root, *(T.SAMPLES + "/SNARE").split("/"), "mine.wav"), tone=9)
    w._tr8s_open()
    f = w.tr8s.found[0]
    assert f.factory and f.sid == ""
    ty = w.tr8s_types[f.rel]
    # A STRING, not a list. `stypes.guess` returns `(types, is_loop, why)`, and a list here is truthy enough
    # to pass a loose assertion and then raise `unhashable type: 'list'` the moment the tree counts types —
    # which is what the screenshot caught and this test had not.
    assert isinstance(ty, str) and ty, "a type name, not the tuple guess() returns"
    assert ty == "Snare", "the folder under SAMPLE is a type name, which is the better hint on this card"
    assert w.tr8s_types and all(isinstance(v, str) for v in w.tr8s_types.values())


def test_the_tree_shows_the_card_and_its_types(win, tmp_path):
    from sm.samples.tr8s import card as T
    from PySide6.QtWidgets import QTreeWidgetItem
    w, root, assigned = win
    c = T.Tr8sCard.open(root)
    sid, name = assigned["h0"]
    c.send(wav(str(tmp_path / "src.wav")), c.dest_for("Kick", f"{sid} {name}"))
    w._tr8s_open()
    tg = QTreeWidgetItem(["TARGETS"])
    w._tr8s_tree(tg)
    assert tg.childCount() == 1
    assert tg.child(0).text(0).startswith("TR-8S  (")
    assert "yours" in tg.child(0).text(0) or "on the card" in tg.child(0).text(0)


def test_a_send_that_would_cross_rolands_limit_writes_nothing(win, tmp_path, monkeypatch):
    """Roland read at most 256 files from a folder and the instrument simply does not see the rest, so a send
    that went over would look like it worked and leave samples that never appear on the machine."""
    from PySide6.QtWidgets import QMessageBox
    from sm.samples.tr8s import card as T
    w, root, assigned = win
    d = os.path.join(root, *(T.SAMPLES + "/KICK").split("/"))
    os.makedirs(d, exist_ok=True)
    for i in range(T.MAX_PER_FOLDER):
        wav(os.path.join(d, f"KK{i:04d} filler.wav"))
    w._tr8s_open()
    before = w.tr8s.count_in("KICK")

    said = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: said.append(a[2]) or QMessageBox.Ok))
    sid, name = assigned["h0"]
    w.id_labels = {"h0": f"{sid} {name}"}
    row = {"where": "lib", "abs": wav(str(tmp_path / "one.wav")), "audio": "h0",
           "name": name, "types": ["Kick"]}
    w._tr8s_send([row])
    assert said and "256" in said[0]
    assert w.tr8s.count_in("KICK") == before, "nothing is written when the plan would cross the limit"


def test_remove_then_undo_puts_it_back(win, tmp_path):
    from sm.samples.tr8s import card as T
    w, root, assigned = win
    c = T.Tr8sCard.open(root)
    sid, name = assigned["h0"]
    rel = c.send(wav(str(tmp_path / "src.wav")), c.dest_for("Kick", f"{sid} {name}"))
    w._tr8s_open()
    w._tr8s_remove([{"rel": rel, "file_name": os.path.basename(rel)}])
    assert not os.path.isfile(os.path.join(root, *rel.split("/")))
    w._tr8s_undo()
    assert os.path.isfile(os.path.join(root, *rel.split("/"))), "Undo puts it back"
