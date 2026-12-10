"""TARGETS › MPC against a library that actually has samples in it (1.31.1).

1.31.0 shipped with `r.get("sid")` on rows straight out of the database. A `sqlite3.Row` has no `.get()`, so
the first refresh with a non-empty library raised AttributeError and the app showed its crash box. It got
through because the only thing that had ever run `_mpc_match` was a screenshot harness with an empty library,
where the loop body never executed. So this file seeds the database first, and that is the point of it.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def wav(path: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"RIFF\x00\x00\x00\x00WAVEfmt " + b"\0" * 400)
    return path


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    from PySide6.QtWidgets import QApplication, QMessageBox
    from sm.samples.settings import Settings
    from sm.samples.ui.main_window import MainWindow
    from sm.samples.mpc import card as M

    app = QApplication.instance() or QApplication([])
    for n in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(MainWindow, "_scan_library", lambda self, quiet=False, then=None: None)

    w = MainWindow(Settings.load())
    w.settings["library_root"] = str(tmp_path / "lib")
    # A library with real rows in it — the thing the 1.31.0 harness was missing.
    rows = []
    for i, (sid, name, types) in enumerate((("KK0046", "Fun Kick", ",Kick,"),
                                            ("SN0012", "Tight Snare", ",Snare,"),
                                            ("BS0003", "Sub Bass", ",Bass,"))):
        rel = f"User/{name}.wav"
        wav(os.path.join(w.settings["library_root"], "User", f"{name}.wav"))
        rows.append({"rel": rel, "area": "Sources", "audio": f"h{i}", "source": "User", "level1": "", "level2": "",
                     "name": f"{name}.wav", "size": 400, "mtime": 0, "container": "WAV", "header": "PCM",
                     "rate": 48000, "bits": 24, "channels": 1, "frames": 100, "loop_start": None, "loop_end": None,
                     "root_note": None, "plays": 1, "native": 1, "problems": "", "error": None, "types": types,
                     "is_loop": 0, "type_why": "file name", "type_by_user": 0, "sid": sid, "sid_name": name})
    w.libdb.upsert(rows)
    w.libdb.refresh_view()
    # refresh_view assigns the IDs itself, so the seeded ones are gone. Read back what the app really gave each
    # sample — those are the names the card files have to carry for the ID match to mean anything.
    assigned = {r["audio"]: (r["sid"], r["sid_name"]) for r in w.libdb.query(listed=True, limit=100)}

    cardroot = str(tmp_path / "E_drive")
    os.makedirs(cardroot)
    M.claim(cardroot)
    w.settings["mpc_card"] = cardroot
    yield w, cardroot, assigned
    w.close()


def test_matching_the_card_against_a_real_library_does_not_crash(win):
    """The regression. Before the fix this raised AttributeError: 'sqlite3.Row' object has no attribute 'get'."""
    from sm.samples.mpc import card as M
    w, root, assigned = win
    c = M.MpcCard.open(root)
    src = wav(os.path.join(root, "..", "src", "k.wav"))
    for audio in ("h0", "h1"):
        sid, name = assigned[audio]
        c.send(src, c.dest_for("Kick", f"{sid} {name}"))

    w._mpc_open()
    assert w.mpc is not None, "the card should be open"
    assert len(w.mpc.found) == 2
    assert all(t for t in w.mpc_types.values())


def test_the_list_carries_the_library_identity_back(win):
    """The whole point of naming a card file after its ID: the library sample can be found again from it."""
    from sm.samples.mpc import card as M
    w, root, assigned = win
    sid, name = assigned["h0"]
    c = M.MpcCard.open(root)
    c.send(wav(os.path.join(root, "..", "src", "k.wav")), c.dest_for("Kick", f"{sid} {name}"))
    w._mpc_open()
    w._mpc_list(None, "MPC")
    row = w._row_at(0)
    assert row["where"] == "mpc" and row["sid"] == sid
    assert row["audio"] == "h0" and row["librel"] == "User/Fun Kick.wav"


def test_a_card_file_with_no_library_match_still_lists(win):
    from sm.samples.mpc import card as M
    w, root, _assigned = win
    c = M.MpcCard.open(root)
    c.send(wav(os.path.join(root, "..", "src", "k.wav")), c.dest_for("Kick", "ZZ9999 Stranger"))
    w._mpc_open()
    w._mpc_list(None, "MPC")
    row = w._row_at(0)
    assert row["sid"] == "ZZ9999" and row["audio"] is None and row["types"] == ["Kick"]


def test_no_card_is_not_an_error(win):
    w, _root, _assigned = win
    w.settings["mpc_card"] = str(w.settings["library_root"]) + "-nothing-here"
    w._mpc_open()
    assert w.mpc is None and "controller mode" in w.mpc_state


def test_sending_from_the_library_names_the_file_after_its_id(win):
    """The send path reads the chosen rows, which are the window's own dicts rather than database rows — the
    other half of the 1.31.0 mistake, and the one the user actually presses."""
    w, root, assigned = win
    w._mpc_open()
    rows = w._lib_rows(w.libdb.query(listed=True, limit=100))
    w._mpc_send(rows)
    names = sorted(f.name for f in w.mpc.found)
    assert names == sorted(f"{sid} {name}.wav" for sid, name in assigned.values())
    assert all(f.sid for f in w.mpc.found)


def test_sending_the_same_sample_twice_leaves_it_alone(win):
    w, root, assigned = win
    w._mpc_open()
    rows = w._lib_rows(w.libdb.query(listed=True, limit=100))
    w._mpc_send(rows)
    w._mpc_send(rows)
    assert len(w.mpc.found) == len(assigned)        # already there, counted and not copied twice


def test_the_mpcs_own_samples_are_typed_by_their_names(win):
    """Akai names them RnB-Kik-Deep1, RnB-Snr-Deep2, RnB-Hat-Deep3 — which the app's own type rules already
    read. A factory file has no ID, so the name is all there is to go on."""
    from sm.samples.mpc import card as M
    w, root, _assigned = win
    kit = os.path.join(root, "Expansions", "MPC Factory Kits", "Kit-SFM 808 Deep 85_[TrackData]")
    for n in ("RnB-Kik-Deep1 SFM.WAV", "RnB-Snr-Deep2 SFM.WAV", "RnB-Hat-Deep3 SFM.WAV"):
        wav(os.path.join(kit, n))
    w._mpc_open()
    assert len(w.mpc.theirs) == 3
    # Hat, not Closed hat: "RnB-Hat-Deep3" does not say which, and Hat is deliberately the general bucket.
    assert sorted(w.mpc_types.values()) == ["Hat", "Kick", "Snare"]


def test_a_factory_row_is_marked_and_cannot_be_removed(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from sm.samples.mpc import card as M
    w, root, _assigned = win
    theirs = wav(os.path.join(root, "Expansions", "Kit_[TrackData]", "RnB-Kik.WAV"))
    w._mpc_open()
    w._mpc_list(None, "MPC")
    row = w._row_at(0)
    assert row["factory"] is True and row["origin"] == "Factory" and row["sid"] == ""
    w._mpc_remove([row])
    assert os.path.isfile(theirs)       # listed so you can see it; never touched


def test_the_count_separates_yours_from_the_mpcs(win):
    w, root, assigned = win
    wav(os.path.join(root, "Expansions", "Kit_[TrackData]", "RnB-Kik.WAV"))
    w._mpc_open()
    w._mpc_send(w._lib_rows(w.libdb.query(listed=True, limit=100)))
    assert len(w.mpc.mine) == len(assigned) and len(w.mpc.theirs) == 1


def test_a_sample_that_came_from_the_mpc_is_never_sent_back(win, monkeypatch):
    """The round-trip guard (1.32). An imported sample is already on the instrument under Akai's own name,
    which carries no ID — so only the import record can know, and without it the app would write the same
    audio onto the same card twice."""
    from sm.samples.mpc import getmpc as G
    w, root, _assigned = win
    lib = w.settings["library_root"]
    rows = w._lib_rows(w.libdb.query(listed=True, limit=100))
    rec = G.Record(lines=[G.Line(place=root, card="Expansions/Kit_[TrackData]/RnB-Kik.WAV",
                                 library="Factory/MPC/Expansions/Kit/RnB-Kik.WAV",
                                 audio=rows[0]["audio"], size=1)])
    G.save_record(lib, rec)

    w._mpc_open()
    w._mpc_send(rows)
    names = sorted(f.name for f in w.mpc.mine)
    assert not any("RnB" in n for n in names)
    assert len(w.mpc.mine) == len(rows) - 1          # the imported one stayed behind


def test_the_mpc_is_looked_for_with_no_deluge_card(tmp_path, monkeypatch):
    """1.42.2, and Nigel reported it as *The MPC target says not looked for yet*.

    `_refresh` had `self._mpc_open()` behind a condition on another instrument being there, so the MPC — a
    target of its own, on its own drive, with its own marker — was only ever looked for when something else
    was plugged in. With nothing else (his normal state) `_mpc_open` never ran and TARGETS › MPC kept the
    words `_mpc_init` writes before anything has looked. The condition went in 1.46 with the instrument it
    named, so there is nothing left to put the MPC behind; this still drives the real `_refresh` with no
    Deluge card, which is the arrangement that caught it.
    """
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    from PySide6.QtWidgets import QApplication, QMessageBox
    from sm.samples.settings import Settings
    from sm.samples.ui.main_window import MainWindow
    from sm.samples.mpc import card as M

    QApplication.instance() or QApplication([])
    for n in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(MainWindow, "_scan_library", lambda self, quiet=False, then=None: None)

    w = MainWindow(Settings.load())
    w.settings["library_root"] = str(tmp_path / "lib")
    assert w.mpc_state == "not looked for yet", "the state before anything has looked"

    cardroot = str(tmp_path / "E_drive")
    os.makedirs(cardroot)
    M.claim(cardroot)
    monkeypatch.setattr(M, "candidates", lambda: [cardroot])

    w.card = None                                        # no Deluge card in the reader
    w.syn = None                                         # and no Syntakt connected
    w._refresh()

    assert w.mpc is not None, "the MPC card was never opened"
    # `mpc_state` is only ever shown when there is no card (the grey branch of `_mpc_tree`), so finding one
    # is the whole contract here; the next test covers the words.
    w.close()


def test_the_mpc_still_says_so_when_there_is_no_card(tmp_path, monkeypatch):
    """Looking and finding nothing is not the same as never looking — the state has to say which."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    from PySide6.QtWidgets import QApplication, QMessageBox
    from sm.samples.settings import Settings
    from sm.samples.ui.main_window import MainWindow
    from sm.samples.mpc import card as M

    QApplication.instance() or QApplication([])
    for n in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(MainWindow, "_scan_library", lambda self, quiet=False, then=None: None)
    monkeypatch.setattr(M, "candidates", lambda: [])

    w = MainWindow(Settings.load())
    w.settings["library_root"] = str(tmp_path / "lib")
    w.card = None
    w.syn = None
    w._refresh()

    assert w.mpc is None
    assert w.mpc_state != "not looked for yet"
    assert "set" in w.mpc_state or "not found" in w.mpc_state, w.mpc_state
    w.close()


# ------------------------------------------------- 1.45: the full-library reads that froze the window
def _counting(w, monkeypatch):
    """Count the calls to the database's query(), which is what the two frozen stacks bottomed out in."""
    calls = []
    real = w.libdb.query
    monkeypatch.setattr(w.libdb, "query", lambda *a, **k: (calls.append(k), real(*a, **k))[1])
    return calls


def test_the_by_sid_map_is_read_once_per_library_generation(win, monkeypatch):
    """`_mpc_list` called this on every click of a tree node, and it is a `limit=10 ** 6` query. Against
    Nigel's 88,564 sounds that is what `logs/frozen.txt` caught on the UI thread, 10 Dec 2026."""
    w, root, _ = win
    w._rows_gen = 1
    calls = _counting(w, monkeypatch)
    first = w._lib_by_sid()
    n = len(calls)
    assert n >= 1, "the first call has to read the database"
    assert w._lib_by_sid() == first and len(calls) == n, "the second must not touch it again"
    assert w._lib_by_sid() is first, "and it is the same object, not a rebuilt copy"


def test_a_library_change_makes_it_read_again(win, monkeypatch):
    """`_rows_gen` already counts the times the library's rows change — a scan, or Set type — so it is the key.
    A cache that never expired would be worse than the freeze it fixes."""
    w, root, _ = win
    w._rows_gen = 1
    w._lib_by_sid()
    calls = _counting(w, monkeypatch)
    w._rows_gen += 1                                  # a rescan, or a type set
    w._lib_by_sid()
    assert calls, "a changed library must be read again"


def test_the_tree_counts_are_read_once_per_library_generation(win, monkeypatch):
    """Three full-library reads happened on every rebuild of the left pane, and `_mpc_open` rebuilds it — so
    right-clicking a target ran all three inline. That is the other stack in frozen.txt."""
    w, root, _ = win
    w._rows_gen = 5
    first = w._lib_counts()
    calls = _counting(w, monkeypatch)
    again = w._lib_counts()
    assert not calls, "the second rebuild must not re-read the library"
    assert again is first
    w._rows_gen += 1
    w._lib_counts()
    assert calls, "but a changed library must"


def test_songs_using_a_sample_are_not_cached_with_the_library(win):
    """A song can start using a sample without the library changing at all, so the sids are cached and the
    intersection is recomputed each time. Caching the answer itself would leave "In a song" stale until the
    next rescan — which is a wrong number on screen, worse than the freeze this came from."""
    w, root, assigned = win
    sids = [sid for sid, _ in assigned.values()]

    class Hooks:                                   # only what _build_library_root asks of it
        used = set()

        def used_sample_ids(self):
            return self.used

        def __getattr__(self, _):                  # any other hook the tree reaches for
            return lambda *a, **k: []

    w.hooks = Hooks()
    w._rows_gen = 9

    def in_a_song():
        w._build_library_root()
        it = w._find_tree_item(("libsmart", "In a song"))
        return it.text(0) if it else ""

    assert "(0)" in in_a_song().replace(" ", "")
    w.hooks.used = {sids[0]}                       # a song now uses one, library untouched
    assert "(1)" in in_a_song().replace(" ", ""), "the count must follow the songs, not the library generation"
