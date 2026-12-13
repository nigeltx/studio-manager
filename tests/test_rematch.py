"""The song card after a take-back (1.56.1).

Nigel, 12 Dec 2026: *when i take them in, nothing changes on the song card.*

A card's pattern lines are written by a READ, and a read was the only thing that ever asked which pattern a
clip is. So 1.56 could rewrite a pattern to be exactly what the Deluge plays and leave the card saying
"closest to PT01 DR (93%)" - the one place he would look to see the two in sync, still reporting the drift.
"""
import json
import os

import pytest

from sm import deluge as D
from sm.patterns import model as m
from sm.patterns import takeback as T

HIS_SONG = os.path.join(os.path.dirname(__file__), "data", "real_pt01.XML")


def _his_song() -> bytes:
    with open(HIS_SONG, "rb") as f:
        return f.read()


# ---------------------------------------------------------------- one finder for the kept copies
def test_the_newest_kept_copy_is_the_newest(tmp_path):
    d = tmp_path / "Deluge"
    d.mkdir()
    for n in ("Pt01 2026-11-28 1650.XML", "Pt01 2026-12-12 1621.XML", "Pt01 2026-12-01 0900.xml"):
        (d / n).write_bytes(b"x")
    assert os.path.basename(D.newest_kept(str(tmp_path))) == "Pt01 2026-12-12 1621.XML"


def test_no_kept_copy_is_an_empty_string(tmp_path):
    assert D.newest_kept(str(tmp_path)) == ""
    assert D.newest_kept("") == ""


def test_the_take_back_and_the_rematch_read_the_same_file(tmp_path):
    """They have to: the take-back's clip numbers only mean anything against the file it read, so two
    finders of the kept copy would eventually disagree about which one that was."""
    d = tmp_path / "Deluge"
    d.mkdir()
    (d / "Pt01 2026-11-28 1650.XML").write_bytes(b"x")
    (d / "Pt01 2026-12-12 1621.XML").write_bytes(b"y")
    assert T.song_xml(str(tmp_path)) == D.newest_kept(str(tmp_path))


def test_the_take_back_does_not_glob_for_itself():
    """Source read, deliberately: `song_xml` must go through `deluge.newest_kept` rather than keeping a
    second copy of this module's naming convention."""
    import inspect
    src = inspect.getsource(T.song_xml)
    assert "newest_kept" in src
    assert "glob.glob" not in inspect.getsource(T), "and nothing else in the module kept one either"


# ---------------------------------------------------------------- the re-match itself
def _card_with_pattern(tmp_path, move_one=True, read=True):
    """A song card whose pattern lines have been filled in by a read, plus the song pattern on disk.
    `read=False` is a song nobody has read: no kept copy, and no lines put there by one.
    -> (studio, card, pattern path, clips)"""
    from sm import song as S
    from sm import studio as ST
    from tests.conftest import make_studio

    root = make_studio(str(tmp_path / "Studio"))
    st = ST.open_studio(root)
    st._add(S.new("PT01", "Obsidian Current", ""))
    card = st.song("PT01")

    data = _his_song()
    kd = os.path.join(card.folder, "Deluge")
    if read:
        os.makedirs(kd, exist_ok=True)
        with open(os.path.join(kd, "Pt01 2026-11-28 1650.XML"), "wb") as f:
            f.write(data)
    clips = m.clips_in_song(data)

    folder = os.path.join(root, "Patterns", "Songs", "PT01 Obsidian Current")
    os.makedirs(folder, exist_ok=True)
    # his PT01 clips are in DRUMS-2's rows (saved 28 Nov 2026); the library is DRUMS-3 since 1.58, so the
    # pattern is the clip put into DRUMS-3's rows - and an old song still has to find it
    back, lost = m.rows_back(clips[0].pattern.notes, "DRUMS-2", "DRUMS-3")
    assert not lost
    notes = [list(n) for n in back]
    if move_one:
        notes[0][0] = notes[0][0] + 6
    d = {"format": m.PATTERN_FORMAT, "schema": 1, "id": "PT01 DR", "name": "Drums", "part": "drums",
         "kind": "kit", "bars": clips[0].pattern.bars, "layout": "DRUMS-3", "revision": 1,
         "song": "PT01", "from": "PTDR001",
         "notes": m.notes_to_dict([tuple(n) for n in notes], "kit", "DRUMS-3")}
    path = os.path.join(folder, "PT01 DR" + m.PATTERN_EXT)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)

    st.read_patterns()
    if read:
        ds = D.parse(data, os.path.join(kd, "Pt01 2026-11-28 1650.XML"))
        D.apply(card, ds, st)                 # what a read does, without the device
        card.save()
    return st, card, path, clips


def _line(card, n: int) -> dict:
    return next(x for x in card.patterns() if (x.get("clip") or {}).get("n") == n)


def test_a_changed_pattern_reads_as_near_before_anything_is_taken_in(tmp_path):
    st, card, path, clips = _card_with_pattern(tmp_path)
    line = _line(card, 1)
    assert line.get("id") == ""
    assert line["near"]["id"] == "PT01 DR"
    assert T.FLOOR <= line["near"]["score"] < 1.0
    assert st


def test_the_rematch_turns_that_line_into_the_pattern(tmp_path):
    """The whole bug, in one assertion: after the take-back the clip IS the pattern, so the card says so."""
    st, card, path, clips = _card_with_pattern(tmp_path)
    items = T.drift(clips, [m.load_pattern(path, "song")])
    assert len(items) == 1
    T.run(items)

    st.read_patterns()                        # the patterns on disk have changed
    said = D.rematch(card, st)
    assert said
    line = _line(card, 1)
    assert line["id"] == "PT01 DR"
    assert "near" not in line
    assert line["from"] == "deluge"


def test_the_rematch_against_a_stale_cache_is_the_trap(tmp_path):
    """Why `rematch_songs` re-reads the patterns first. `Studio.pattern_hashes` is built once and cached, so
    a re-match that skipped that step would match against the library as it was before the take-back and
    change nothing at all - which is exactly the bug, moved one step along."""
    st, card, path, clips = _card_with_pattern(tmp_path)
    st.pattern_hashes()                       # warm it, as the read that filled the card did
    T.run(T.drift(clips, [m.load_pattern(path, "song")]))
    D.rematch(card, st)
    assert _line(card, 1).get("id") == "", "stale cache, stale answer"
    st.read_patterns()
    D.rematch(card, st)
    assert _line(card, 1)["id"] == "PT01 DR"


def test_a_song_never_read_is_left_alone(tmp_path):
    """No kept copy means nobody has read this song, which is not the same as a song with no clips - so the
    lines it has are not touched."""
    st, card, path, clips = _card_with_pattern(tmp_path, read=False)
    card.d["patterns"] = [{"id": "PT01 DR", "from": "hand"}]
    assert D.newest_kept(card.folder) == "", "nobody has read it"
    assert D.rematch(card, st) == []
    assert card.patterns() == [{"id": "PT01 DR", "from": "hand"}]


def test_a_kept_copy_that_will_not_parse_is_left_alone(tmp_path):
    st, card, path, clips = _card_with_pattern(tmp_path)
    kd = os.path.join(card.folder, "Deluge")
    for n in os.listdir(kd):                  # every kept copy, so there is no good one left to fall back on
        with open(os.path.join(kd, n), "wb") as f:
            f.write(b"<not a song>")
    card.d["patterns"] = [{"id": "PT01 DR", "from": "hand"}]
    assert D.rematch(card, st) == []
    assert card.patterns() == [{"id": "PT01 DR", "from": "hand"}]


def test_a_card_with_no_folder_is_left_alone(tmp_path):
    st, card, path, clips = _card_with_pattern(tmp_path)
    card.path = ""
    assert D.rematch(card, st) == []


# ---------------------------------------------------------------- the hook, and the window
def test_the_hook_names_a_method_that_exists():
    """The 1.34.3 lesson: a hook that calls a method by the wrong name passes every source-text test and
    fails on the one real run."""
    from sm.patchlinks import PatternHooks
    from sm.ui.main_window import MainWindow
    assert hasattr(PatternHooks, "rematch_songs")
    assert callable(getattr(MainWindow, "rematch_songs", None))


def test_rematch_songs_re_reads_the_patterns_itself(tmp_path):
    """The window's method is the one that must not need telling: it drops the cached hashes for every
    caller, once, before it looks at a single card."""
    import inspect
    from sm.ui.main_window import MainWindow
    src = inspect.getsource(MainWindow.rematch_songs)
    assert "read_patterns()" in src
    assert src.index("read_patterns()") < src.index("rematch("), "and before any card is matched"
    assert tmp_path


def test_taking_them_in_changes_the_card(tmp_path, monkeypatch):
    """End to end on the real window and his own song file: press Take them in, and the card moves."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

    from sm.patterns.ui import takeback_ui
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    from tests.conftest import pump_until

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(takeback_ui.TakeBackDialog, "exec", lambda self: QDialog.Accepted)

    st, card, path, clips = _card_with_pattern(tmp_path)
    assert _line(card, 1).get("id") == ""

    cfg = Settings.load()
    cfg.update({"studio_root": st.root, "first_run_done": True, "one_oh_done": True,
                "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(cfg)
    w.show(); app.processEvents()
    pw = w._patterns_window()
    assert pump_until(app, lambda: pw.lib is not None and not pw.scanning, 20)

    pw.offer_takeback()
    assert pump_until(app, lambda: json.load(open(path, encoding="utf-8"))["revision"] == 2, 20)
    assert pump_until(app, lambda: (_line(w.studio.song("PT01"), 1).get("id") == "PT01 DR"), 20), \
        "the card points straight at the pattern now"
    saved = json.load(open(w.studio.song("PT01").path, encoding="utf-8"))
    line = next(x for x in saved["patterns"] if (x.get("clip") or {}).get("n") == 1)
    assert line["id"] == "PT01 DR" and "near" not in line, "and it was saved, not only shown"
    w.close()


def test_the_take_back_asks_songs_to_rematch(tmp_path, monkeypatch):
    """The call itself, with Songs stubbed - so a take-back that forgot to ask fails here rather than on his
    machine."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog
    from sm.patterns.ui import takeback_ui
    app = QApplication.instance() or QApplication([])
    asked = []

    class Dlg:                                # the stub window is not a QWidget, so the dialog is stubbed too
        def __init__(self, parent, items):
            pass

        def exec(self):
            return QDialog.Accepted

    monkeypatch.setattr(takeback_ui, "TakeBackDialog", Dlg)

    class Hooks:
        def rematch_songs(self, sids):
            asked.append(list(sids))
            return list(sids)

    class Pat:
        pid = "PT01 DR"
        song = "PT01"
        label = "PT01 DR Drums"

    class Bar:
        def showMessage(self, *a, **k):
            pass

    class W(takeback_ui.TakeBackMixin):
        lib = object()
        hooks = Hooks()

        def find_drift(self):
            return [takeback_ui.T.Item(pattern=Pat(), clip_no=1, score=0.93, tick=True)]

        def statusBar(self):
            return Bar()

        def scan(self):
            pass

    monkeypatch.setattr(takeback_ui.T, "run", lambda items: (list(items), []))
    W().offer_takeback()
    assert asked == [["PT01"]]
    assert app and tmp_path


@pytest.mark.parametrize("move", [True, False])
def test_a_pattern_already_in_sync_is_not_offered(tmp_path, move):
    st, card, path, clips = _card_with_pattern(tmp_path, move_one=move)
    items = T.drift(clips, [m.load_pattern(path, "song")])
    assert bool(items) is move
    assert st
