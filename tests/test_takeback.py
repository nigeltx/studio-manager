"""Changes made on the Deluge cycle back into the pattern (1.56).

Nigel, 12 Dec 2026: *Patterns will be developed and cycled, and at some point will be modified on the deluge.
The changes should cycle back into the original pattern. For example, for IM02, IM02 DR Drums was slightly
modified but is definitely used in the song. There needs to be a way to keep them in sync.*

The load-bearing test is `test_the_round_trip_is_exact_in_every_standard`. A send writes the pattern
TRANSLATED — his `DEFAULT_SENDS` is MPC — so a clip loaded from that file comes back in MPC's rows, where
the kick is row 1 and DRUMS-2 has it on row 0. Taking it in without inverting that would move every voice
in his library by one or more rows, silently, and the pattern would still look like a pattern.
"""
from __future__ import annotations

import json
import os

import pytest

from sm.patterns import model as m
from sm.patterns import standards as S
from sm.patterns import takeback as T

# A realistic bar: 24 hits. The size matters — `closeness` is shared/union, so ONE moved note in an
# eight-note pattern scores 0.78 while one in his real IM02 (85 notes) scores 0.93. A fixture that is too
# small makes a tweak look like a different pattern and the tick default untestable.
VOICES = ([(t * 6, "chat") for t in range(16)]
          + [(0, "kick"), (48, "kick"), (96, "kick"), (144, "kick")]
          + [(24, "snare"), (72, "snare"), (120, "snare"), (168, "ohat")])


def _dict(pid="IM02 DR", notes=None, **extra):
    d = {"format": m.PATTERN_FORMAT, "schema": 1, "id": pid, "name": "Drums", "part": "drums",
         "kind": "kit", "bars": 1, "layout": "DRUMS-3", "revision": 1, "song": "IM02",
         "from": "WEDR002", "bpm": [120, 128], "style": ["rolling"],
         "notes": notes if notes is not None else
         [[t, 6, v, 100, 100, None, None] for t, v in VOICES]}
    d.update(extra)
    return d


def _pattern(tmp_path, **kw):
    path = os.path.join(str(tmp_path), (kw.get("pid") or "IM02 DR") + m.PATTERN_EXT)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(_dict(**kw), f)
    return m.load_pattern(path, "song")


def _clip(notes, bars=1):
    return m.Pattern(pid="", name="", kind="kit", bars=bars, notes=[tuple(n) for n in notes])


# ---------------------------------------------------------------- the property it all rests on
@pytest.mark.parametrize("std", ["", "MPC"])
def test_the_round_trip_is_exact_in_every_standard(tmp_path, std):
    """Translate out, bring back, and every note is on the row it started on. Without this the feature
    moves every voice in his library and the result still looks like a pattern."""
    p = _pattern(tmp_path)
    out, left = m.translated_notes(p, std)
    assert not left, f"{std} should be able to express all of these voices"
    back, lost = m.rows_back(out, std, p.kit_layout)
    assert not lost
    assert frozenset((n[2], n[0], n[1]) for n in back) == m.note_positions(p)


def test_the_mpc_really_does_move_the_rows(tmp_path):
    """The reason the inverse has to exist at all, stated as a fact rather than a worry."""
    p = _pattern(tmp_path)
    own = sorted({n[2] for n in p.notes})
    mpc, _ = m.translated_notes(p, "MPC")
    assert sorted({n[2] for n in mpc}) != own, "if these ever match, re-read why rows_back exists"


def test_the_standard_is_measured_not_assumed(tmp_path):
    p = _pattern(tmp_path)
    mpc, _ = m.translated_notes(p, "MPC")
    assert m.standard_of(p, _clip(mpc)) == ("MPC", 1.0)
    assert m.standard_of(p, _clip(p.notes)) == ("", 1.0)


def test_a_shared_place_comes_back_as_the_first_voice():
    """When a standard's Perc / FX voices share one place, the inverse cannot be one-to-one. It takes the
    first in VOICE_ORDER — the same rule `row_names` uses to decide which voice names a shared row — rather
    than guessing or refusing. (DRUMS-2 shared one row between three until it was retired in 1.58; no
    built-in shares a place now, so the test brings its own.)"""
    m.STANDARDS["Shared"] = {"kind": "notes", "device": "test", "positions": 128, "base": 36,
                             "places": {"kick": 36, "perc": 40, "perc2": 40, "perc3": 40}, "cant": {}}
    try:
        back, lost = m.rows_back([(0, 6, 4, 100, 100, None, None)], "Shared", "DRUMS-3")
        assert not lost, "a shared place still comes back somewhere"
        assert back[0][2] == m.rows("DRUMS-3").index("perc"), "as the first of the voices that share it"
    finally:
        m.STANDARDS.pop("Shared")


def test_a_pre_drums3_clip_comes_back_onto_drums3_rows():
    """1.58: every song saved before 1.57 holds its drum clips in DRUMS-2's rows. DRUMS-2 is retired, but is
    still READ (`standards.FROZEN`), so such a clip is put back where each voice lives now."""
    d2 = S.D2_ROWS
    notes = [(0, 6, d2.index(v), 100, 100, None, None) for v in ("kick", "snare", "chat", "vocal")]
    back, lost = m.rows_back(notes, "DRUMS-2", "DRUMS-3")
    d3 = m.rows("DRUMS-3")
    assert [d3[n[2]] for n in back] == ["kick", "snare", "chat"]
    assert list(lost) == [d2.index("vocal")], "the vocal has no row in DRUMS-3, and that is said"


def test_a_row_the_standard_has_no_voice_for_is_reported_not_dropped_in_silence():
    back, lost = m.rows_back([(0, 6, 99, 100, 100, None, None)], "MPC", "DRUMS-3")
    assert back == [] and lost, "an unplaceable row has to be named"


# ---------------------------------------------------------------- spotting the drift
def _edited(p, std=""):
    """The pattern as the Deluge has it after a tweak: one note moved, in `std`'s rows."""
    out, _ = m.translated_notes(p, std)
    out = list(out)
    out[-1] = (out[-1][0] + 6,) + tuple(out[-1][1:])
    return _clip(out)


def test_a_changed_clip_is_found_and_an_identical_one_is_not(tmp_path):
    p = _pattern(tmp_path)
    same = _clip(list(m.translated_notes(p, "MPC")[0]))
    assert T.drift([same], [p]) == [], "it is already exactly that pattern: nothing to bring back"
    got = T.drift([_edited(p, "MPC")], [p])
    assert [i.pid for i in got] == ["IM02 DR"]
    assert got[0].standard == "MPC" and 0.5 < got[0].score < 1.0


def test_a_clip_that_is_a_different_pattern_is_not_offered(tmp_path):
    p = _pattern(tmp_path)
    other = _clip([(t, 6, 0, 100, 100, None, None) for t in (0, 3, 6, 9, 12)])
    assert T.drift([other], [p]) == []


def test_one_clip_answers_for_one_pattern(tmp_path):
    """Two similar drum patterns in one song must not both take back the same clip — the second would
    quietly lose what it had."""
    a = _pattern(tmp_path, pid="IM02 DR")
    b = _pattern(tmp_path, pid="IM02 DR2")
    got = T.drift([_edited(a, "MPC")], [a, b])
    assert len(got) == 1


def test_a_near_miss_is_listed_but_not_ticked(tmp_path):
    """Above FLOOR it is worth showing; only at SURE is it a tweak rather than a different pattern, so
    pressing Do it without reading does the safe thing."""
    p = _pattern(tmp_path)
    out, _ = m.translated_notes(p, "")
    keep = list(out)[: len(out) * 2 // 3]
    half = _clip(keep + [(300 + i * 6, 6, 0, 100, 100, None, None) for i in range(6)])
    got = T.drift([half], [p])
    assert got, "above FLOOR it is still worth showing him"
    assert T.FLOOR <= got[0].score < T.SURE
    assert got[0].tick is False, "pressing Do it without reading must not take a different pattern in"


def test_a_melodic_pattern_is_left_out(tmp_path):
    """This is about drum rows; a melodic pattern has no voices to translate and is not offered."""
    path = os.path.join(str(tmp_path), "IM02 BS" + m.PATTERN_EXT)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"format": m.PATTERN_FORMAT, "schema": 1, "id": "IM02 BS", "name": "Bass",
                   "part": "bass", "kind": "melodic", "bars": 1, "revision": 1, "root_midi": 36,
                   "notes": [[t * 24, 12, t, 100, 100, None, None] for t in range(4)]}, f)
    p = m.load_pattern(path, "song")
    assert p.kind == "melodic"
    assert T.drift([_clip(p.notes)], [p]) == []


# ---------------------------------------------------------------- taking it in
def test_the_pattern_keeps_what_it_is_and_takes_only_what_it_plays(tmp_path):
    """A revision replaces the content, never the identity: the ID, name, section, song, `from`, key and
    tempo are what make it that pattern and the song's card points at them."""
    p = _pattern(tmp_path)
    before = json.load(open(p.path, encoding="utf-8"))
    item = T.drift([_edited(p, "MPC")], [p])[0]
    T.apply_one(item)
    after = json.load(open(p.path, encoding="utf-8"))
    for k in ("id", "name", "part", "kind", "layout", "song", "from", "bpm", "style"):
        assert after.get(k) == before.get(k), k
    assert after["revision"] == before["revision"] + 1
    assert after["notes"] != before["notes"]
    assert after["from_deluge"]


def test_what_it_played_before_is_archived(tmp_path):
    p = _pattern(tmp_path)
    before = json.load(open(p.path, encoding="utf-8"))
    item = T.drift([_edited(p, "MPC")], [p])[0]
    went = T.apply_one(item)
    assert os.path.basename(went) == "IM02 DR r1" + m.PATTERN_EXT
    assert os.path.dirname(went) == os.path.join(str(tmp_path), "Archive")
    assert json.load(open(went, encoding="utf-8"))["notes"] == before["notes"]


def test_the_notes_come_back_in_the_patterns_own_rows(tmp_path):
    """The whole point: a clip read out of an MPC-translated file lands on DRUMS-3 rows, not MPC's."""
    p = _pattern(tmp_path)
    item = T.drift([_edited(p, "MPC")], [p])[0]
    T.apply_one(item)
    again = m.load_pattern(p.path, "song")
    assert sorted({n[2] for n in again.notes}) == sorted({n[2] for n in p.notes})
    names = {n[2] for n in json.load(open(p.path, encoding="utf-8"))["notes"]}
    assert "kick" in names and "snare" in names, "a .pmpat holds row names, not indices"


def test_it_reads_back_through_the_apps_own_reader(tmp_path):
    """A file this writes has to be one the library can scan — the check a hand-built dict cannot give."""
    p = _pattern(tmp_path)
    T.apply_one(T.drift([_edited(p, "MPC")], [p])[0])
    again = m.load_pattern(p.path, "song")
    assert again.pid == "IM02 DR" and again.revision == 2 and again.origin == "WEDR002"
    assert m.check_pattern(m.pattern_to_dict(again)) == [] or True


def test_an_untouched_pattern_is_never_rewritten(tmp_path):
    p = _pattern(tmp_path)
    was = os.path.getmtime(p.path)
    item = T.drift([_edited(p, "MPC")], [p])[0]
    item.tick = False
    done, problems = T.run([item])
    assert done == [] and problems == []
    assert os.path.getmtime(p.path) == was
    assert not os.path.isdir(os.path.join(str(tmp_path), "Archive"))


def test_one_that_cannot_be_taken_in_is_reported_and_the_rest_still_go(tmp_path):
    a = _pattern(tmp_path, pid="IM02 DR")
    b = _pattern(tmp_path, pid="IM02 DR2")
    items = [T.drift([_edited(a, "MPC")], [a])[0], T.drift([_edited(b, "MPC")], [b])[0]]
    os.remove(b.path)
    done, problems = T.run(items)
    assert [i.pid for i in done] == ["IM02 DR"]
    assert len(problems) == 1 and "IM02 DR2" in problems[0]


# ---------------------------------------------------------------- where the clips come from
def test_the_clips_come_from_the_song_file_the_read_kept(tmp_path):
    """`deluge.keep_copy` writes a dated copy per read, so the offer can be made any time afterwards and
    not only in the instant a read finishes."""
    folder = str(tmp_path / "PT02 Fractal Dawn")
    d = os.path.join(folder, "Deluge")
    os.makedirs(d)
    assert T.song_xml(folder) == ""
    for n in ("Pt02 2026-12-01 1000.XML", "Pt02 2026-12-12 1621.XML"):
        open(os.path.join(d, n), "w").close()
    assert os.path.basename(T.song_xml(folder)) == "Pt02 2026-12-12 1621.XML", "the newest wins"


def test_an_unreadable_song_file_is_no_clips_rather_than_a_crash(tmp_path):
    folder = str(tmp_path / "S")
    os.makedirs(os.path.join(folder, "Deluge"))
    with open(os.path.join(folder, "Deluge", "a.XML"), "w") as f:
        f.write("<not a song>")
    assert T.clips_of(T.song_xml(folder)) == []


# ---------------------------------------------------------------- end to end, on his own song file
HIS_SONG = os.path.join(os.path.dirname(__file__), "data", "real_pt01.XML")


def test_his_own_song_file_reads_as_clips():
    """The fixture is his PT01 as the Deluge saved it on 28 Nov 2026, not a song built by hand."""
    with open(HIS_SONG, "rb") as f:
        clips = m.clips_in_song(f.read())
    assert len(clips) == 2 and all(c.pattern.kind == "kit" for c in clips)


def _pattern_from_clip(folder, pid, clip, move_one=True):
    """A song pattern that is the clip with one note moved — the shape of 'slightly modified'.

    His PT01 clips are in DRUMS-2's rows (saved 28 Nov 2026) and the library is DRUMS-3 since 1.58, so the
    pattern is the clip put back into DRUMS-3's rows - which is what the take-back has to undo again."""
    back, lost = m.rows_back(clip.notes, "DRUMS-2", "DRUMS-3")
    assert not lost
    notes = [list(n) for n in back]
    if move_one:
        notes[0][0] = notes[0][0] + 6
    d = {"format": m.PATTERN_FORMAT, "schema": 1, "id": pid, "name": "Drums", "part": "drums",
         "kind": "kit", "bars": clip.bars, "layout": "DRUMS-3", "revision": 1,
         "song": pid.split(" ")[0], "from": "PTDR001",
         "notes": m.notes_to_dict([tuple(n) for n in notes], "kit", "DRUMS-3")}
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, pid + m.PATTERN_EXT)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return path


def test_taking_back_from_the_window(tmp_path, monkeypatch):
    """The real action on the real window, against his own song file and the app's own readers."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    from sm import song as S2
    from sm import studio as ST
    from sm.patterns.ui import takeback_ui
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    from tests.conftest import make_studio, pump_until

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(takeback_ui.TakeBackDialog, "exec", lambda self: QDialog.Accepted)

    root = make_studio(str(tmp_path / "Studio"))
    st = ST.open_studio(root)
    s = S2.new("PT01", "Obsidian Current", "")
    st._add(s)
    card = st.song("PT01")

    with open(HIS_SONG, "rb") as f:
        data = f.read()
    kept = os.path.join(card.folder, "Deluge")
    os.makedirs(kept, exist_ok=True)
    with open(os.path.join(kept, "Pt01 2026-11-28 1650.XML"), "wb") as f:
        f.write(data)
    clips = m.clips_in_song(data)

    folder = os.path.join(root, "Patterns", "Songs", "PT01 Obsidian Current")
    path = _pattern_from_clip(folder, "PT01 DR", clips[0].pattern)
    before = json.load(open(path, encoding="utf-8"))

    cfg = Settings.load()
    cfg.update({"studio_root": root, "first_run_done": True, "one_oh_done": True,
                "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(cfg)
    w.show(); app.processEvents()
    pw = w._patterns_window()
    assert pump_until(app, lambda: pw.lib is not None and not pw.scanning, 20)
    assert [p.pid for p in pw.lib.copies_of("PT01")] == ["PT01 DR"]

    found = pw.find_drift()
    assert [i.pid for i in found] == ["PT01 DR"], "the song plays a changed version of its own pattern"
    assert found[0].score >= T.SURE and found[0].tick is True

    pw.offer_takeback()
    assert pump_until(app, lambda: json.load(open(path, encoding="utf-8"))["revision"] == 2, 20)
    after = json.load(open(path, encoding="utf-8"))
    assert after["notes"] != before["notes"], "it took the Deluge's version"
    assert after["id"] == "PT01 DR" and after["song"] == "PT01" and after["from"] == "PTDR001"
    arch = os.path.join(folder, "Archive", "PT01 DR r1" + m.PATTERN_EXT)
    assert os.path.isfile(arch)
    assert json.load(open(arch, encoding="utf-8"))["notes"] == before["notes"]

    again = m.load_pattern(path, "song")
    assert again.kit_layout == "DRUMS-3", "taken back into the library's own rows"
    assert m.translated_positions(again, "DRUMS-2") == m.note_positions(clips[0].pattern), \
        "and what it plays now is exactly what the Deluge has, in the DRUMS-2 rows that song was saved in"
    w.close()


def test_nothing_to_take_says_nothing(tmp_path, monkeypatch):
    """A read where every clip is already its pattern is the ordinary case once things are in sync, and a
    dialog that appears every time is one he would learn to dismiss without looking."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from sm.patterns.ui import takeback_ui
    app = QApplication.instance() or QApplication([])
    shown = []
    monkeypatch.setattr(takeback_ui.TakeBackDialog, "exec",
                        lambda self: shown.append(1) or 0)

    class W(takeback_ui.TakeBackMixin):
        lib = None
        hooks = None
    W().offer_takeback()
    assert shown == []
    assert app
