"""The arrangement grid (1.70, spec 34), on three real versions of Nigel's ER01 from 18 and 19 December 2026:
no_gaps (before he touched it), gaps (2 empty bars wherever a transition belonged) and filled (the transitions and
names written by hand that morning, and loaded on his Deluge)."""
import copy
import os
import re

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from sm import deluge, sheet
from sm import grid as G
from sm import song as S
from sm.instruments.deluge import arranger as A
from tests.conftest import make_studio

HERE = os.path.join(os.path.dirname(__file__), "data")


def data(name):
    with open(os.path.join(HERE, "er01", name + ".XML"), "rb") as f:
        return f.read()


def card(name=None):
    c = S.new("ER01", "Iridium", "ER")
    c.d["bpm"] = 120
    if name:
        G.apply(c, A.read(data(name)))
    return c


def spans(c, kind="section"):
    return [(s["from"], s["to"]) for s in G.of(c)["sections"] if s["kind"] == kind]


def names(c):
    return [s["name"] for s in G.of(c)["sections"] if s["kind"] == "section"]


SECTIONS = [(1, 14), (17, 30), (33, 46), (49, 62), (65, 78), (81, 94)]


# ---------------------------------------------------------------- reading
def test_the_tracks_come_in_the_order_the_deluge_shows_them():
    raw = A.read(data("filled"))
    assert raw["view"] == "arranger" and raw["bars"] == 104
    assert [t["key"] for t in raw["tracks"]] == ["kit:syntakt", "midi6", "midi7", "midi8", "midi9"]
    assert [t["deluge_name"] for t in raw["tracks"]] == ["Syntakt", "Bass", "Drone", "Melody", "Low G"]


def test_the_blocks_are_the_ones_on_the_deluge():
    raw = A.read(data("gaps"))
    low = next(t for t in raw["tracks"] if t["key"] == "midi9")
    assert [(a, b) for a, b, _ in low["blocks"]] == [(49, 62), (81, 94), (97, 100)]


def test_a_song_that_cannot_be_read_changes_nothing():
    c = card("filled")
    before = copy.deepcopy(c.d["grid"])
    assert A.read(b"<song><broken") is None and G.apply(c, None) == []
    assert c.d["grid"] == before
    assert A.read(b"") is None


def test_an_empty_arranger_shows_the_song_view_sections():
    d = re.sub(rb'clipInstances="[^"]*"', b"", data("gaps"))
    c = S.new("ER01", "Iridium", "ER")
    G.apply(c, A.read(d))
    g = G.of(c)
    assert g["view"] == "song" and len(g["sections"]) == 2, "its clips are in two of the Deluge's sections"
    assert G.label(g, g["sections"][0]) == "Section 1" and G.length_text(c) == ""


# ---------------------------------------------------------------- finding the sections
def test_gaps_give_every_section_and_every_transition():
    c = card("gaps")
    assert spans(c) == SECTIONS + [(97, 100)]
    assert spans(c, "transition") == [(15, 16), (31, 32), (47, 48), (63, 64), (79, 80), (95, 96)]
    assert "6 gaps to fill" in G.summary(c) and "3:20" in G.summary(c)


def test_without_gaps_a_joint_change_cuts_and_a_lone_one_is_only_marked():
    c = card("no_gaps")
    assert [a for a, _ in spans(c)] == [1, 33, 57, 73, 81, 97]
    assert [t["bar"] for t in G.of(c)["ticks"]] == [9, 17, 25, 41, 65]


def test_filled_transitions_are_known_by_their_clips_and_numbered_in_playing_order():
    c = card("filled")
    trans = [s for s in G.of(c)["sections"] if s["kind"] == "transition"]
    assert [s["name"] for s in trans] == [f"Transition {n}" for n in range(1, 7)]
    assert all(s["filled"] for s in trans) and spans(c, "transition")[-1] == (95, 100)
    # the same clips under other numbers are still numbered by where they play
    c2 = S.new("ER01", "Iridium", "ER")
    G.apply(c2, A.read(data("filled").replace(b"Transition 1", b"Transition 9")))
    assert [s["name"] for s in G.of(c2)["sections"] if s["kind"] == "transition"][0] == "Transition 1"


# ---------------------------------------------------------------- names
def test_names_on_the_deluge_name_the_sections():
    """A reused clip keeps its first section's name, so only clips new to a column speak for it; the second Verse
    and Chorus have none of their own and are recognised by what they share with the first."""
    assert names(card("filled")) == ["Intro", "Chorus", "Verse", "Break", "Verse", "Chorus", ""]


def test_a_clip_named_after_its_sound_does_not_name_a_section():
    c = S.new("ER01", "Iridium", "ER")
    G.apply(c, A.read(data("gaps").replace(b'clipName=""', b'clipName="Acid"', 1)))
    assert "Acid" not in names(c)


def test_names_stay_when_the_song_moves_along():
    c = card("gaps")
    for i, n in zip([0, 2, 4, 6, 8, 10, 12], ["Intro", "Chorus", "Verse", "Break", "Verse", "Chorus", "Outro"]):
        assert G.name_section(c, i, n)

    def later(m):                                             # everything from bar 47 eight bars later
        h, out = m[1].decode(), ""
        for i in range(0, len(h), 24):
            pos = int(h[i:i + 8], 16)
            out += f"{pos + 8 * 384 if pos >= 46 * 384 else pos:08X}" + h[i + 8:i + 24]
        return b'clipInstances="0x' + out.encode() + b'"'
    moved = re.sub(rb'clipInstances="0x([0-9A-F]+)"', later, data("gaps"))
    G.apply(c, A.read(moved))
    assert spans(c)[3:] == [(57, 70), (73, 86), (89, 102), (105, 108)]
    assert names(c) == ["Intro", "Chorus", "Verse", "Break", "Verse", "Chorus", "Outro"]


def test_reading_the_same_song_again_changes_nothing_and_says_nothing():
    c = card("filled")
    G.name_section(c, 12, "Outro")
    before = copy.deepcopy(c.d["grid"])
    assert G.apply(c, A.read(data("filled"))) == []
    assert c.d["grid"] == before


def test_the_deluge_wins_when_its_name_changed_and_the_card_stands_when_it_did_not():
    """Nigel, 19 Dec 2026: *what is on the deluge is the truth and should always win*."""
    c = card("filled")
    G.name_section(c, 6, "Rise")                              # the Break, renamed on the card
    G.name_track(c, "midi9", "Sub")
    G.apply(c, A.read(data("filled")))
    assert names(c)[3] == "Rise" and G.of(c)["tracks"][4]["name"] == "Sub", "nothing changed on the Deluge"
    d = data("filled").replace(b'clipName="Break"', b'clipName="Drop"').replace(b'presetName="Low G"', b'presetName="Pedal"')
    G.apply(c, A.read(d))
    assert names(c)[3] == "Drop" and G.of(c)["tracks"][4]["name"] == "Pedal"


def test_a_typed_arrangement_gives_its_names_to_the_grid_once():
    c = S.new("ER01", "Iridium", "ER")
    c.d["arrangement"] = [["intro", 16], ["grv", 16], ["v", 16]]
    c.d["section_names"] = {"intro": "Start", "grv": "Groove", "v": "Verse"}
    c.sounds().append({"synth": "x", "plays_in": ["grv"]})
    G.apply(c, A.read(data("gaps")))
    assert names(c)[:3] == ["Start", "Groove", "Verse"]
    assert c.section_label("grv") == "Groove", "a sound's 'plays in' still points at it"


def test_transition_is_not_a_name_for_a_section():
    c = card("gaps")
    assert not G.name_section(c, 0, "Transition 3") and not G.name_section(c, 1, "Verse")


def test_a_pattern_the_song_owns_names_its_section():
    class P:
        section = "Verse"

    class Studio:
        def pattern(self, pid):
            return P() if pid == "ER01 BS Verse" else None
    c = S.new("ER01", "Iridium", "ER")
    c.d["patterns"] = [{"id": "ER01 BS Verse", "clip": {"at": 1}}]           # clip 2: the bass of bars 33 and 65
    G.apply(c, A.read(data("gaps")), Studio())
    assert names(c)[2] == "Verse"


# ---------------------------------------------------------------- split and join
def test_split_and_join_stand_through_the_next_read():
    c = card("no_gaps")
    G.name_section(c, 0, "Intro")
    assert not G.split(c, 5), "nothing changes at bar 5"
    assert G.split(c, 17)
    assert spans(c)[:2] == [(1, 16), (17, 32)] and names(c)[:2] == ["Intro", ""]
    G.name_section(c, 1, "Chorus")
    G.apply(c, A.read(data("no_gaps")))
    assert names(c)[:2] == ["Intro", "Chorus"]
    assert G.can_join(G.of(c), 0) and G.join(c, 0)
    assert spans(c)[0] == (1, 32) and names(c)[0] == "Intro" and not G.of(c)["splits"]
    assert G.join(c, 0) and spans(c)[0] == (1, 56)            # a joint change, joined
    G.apply(c, A.read(data("no_gaps")))
    assert spans(c)[0] == (1, 56)
    assert G.split(c, 33) and spans(c)[0] == (1, 32), "and it can be split there again"
    assert len({s["id"] for s in G.of(c)["sections"]}) == len(G.of(c)["sections"])


def test_a_section_is_never_joined_across_a_gap():
    c = card("gaps")
    assert not any(G.can_join(G.of(c), i) for i in range(13))


def test_taking_a_section_out_of_patterns_leaves_the_grid_alone():
    c = card("filled")
    c.d["patterns"] = [{"id": "ER01 DR Intro"}]
    before = copy.deepcopy((c.d["grid"], c.d["arrangement"]))
    assert S.remove_section(c, "Intro", ["ER01 DR Intro"])
    assert (c.d["grid"], c.d["arrangement"]) == before and not c.patterns()


def test_blocks_say_where_they_start_and_stop():
    g = G.of(card("gaps"))
    lets = G.letters(g)
    kit, melody = g["tracks"][0], g["tracks"][3]
    assert G.cell(g, g["sections"][0], kit, lets) == "A from 9"
    assert G.cell(g, g["sections"][6], melody, lets) == "A from 57"
    assert G.cell(g, g["sections"][1], kit, lets) == ""


# ---------------------------------------------------------------- the window
@pytest.fixture
def win(tmp_path):
    app = QApplication.instance() or QApplication([])
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    sd = tmp_path / "card"
    (sd / "SONGS").mkdir(parents=True)
    (sd / "SAMPLES").mkdir()
    (sd / "SONGS" / "ER01 Iridium.XML").write_bytes(data("filled"))
    (sd / "SONGS" / "ER02 Other.XML").write_bytes(b"not a song")
    s = Settings.load()
    s.update({"studio_root": make_studio(str(tmp_path / "Studio")), "first_run_done": True, "deluge": str(sd),
              "update_check": "manual"})
    w = MainWindow(s)
    w.resize(1500, 950)
    w.show()
    w.studio._add(S.new("ER01", "Iridium", "ER"))
    w._go_song("ER01")
    app.processEvents()
    w.sd = sd
    yield w
    w.close()


def _wait(w):
    app = QApplication.instance()
    for _ in range(300):
        app.processEvents()
        if w.card.sync.isEnabled():
            return
        QTest.qWait(10)
    raise AssertionError("Sync never finished")


def test_sync_is_the_big_button_in_the_header(win):
    c = win.card
    assert c.sync.isVisible() and c.sync.height() >= 40 and c.sync.property("primary") == "true"
    assert not c.scroll.isAncestorOf(c.sync), "it stays put while the card scrolls"
    assert "Not read yet" in c.arrangement.about.text() and not hasattr(c, "arr")


def test_sync_reads_this_song_only_and_fills_the_grid(win, tmp_path):
    before = (win.sd / "SONGS" / "ER01 Iridium.XML").read_bytes()
    QTest.mouseClick(win.card.sync, Qt.LeftButton)
    _wait(win)
    s = win.studio.song("ER01")
    assert "7 sections · 6 transitions" in win.card.arrangement.about.text()
    assert s.d["bpm"] == 120 and s.d["grid"]["bars"] == 104
    assert S.load(s.path).d["grid"] == s.d["grid"], "and it is saved"
    assert (win.sd / "SONGS" / "ER01 Iridium.XML").read_bytes() == before, "1.70 writes nothing to the Deluge"
    win.grab().save(str(tmp_path / "card.png"))
    if os.environ.get("SM_SHOTS"):
        win.grab().save(os.path.join(os.environ["SM_SHOTS"], "card.png"))
        sheet_pdf = os.path.join(os.environ["SM_SHOTS"], "sheet.html")
        open(sheet_pdf, "w", encoding="utf-8").write(sheet.build_html(s, win.studio))


def test_a_transitions_clips_are_not_patterns(win):
    """ER01 has 21 of them. They are the grid's; listed as patterns they would each be "not in the library", and
    the take-back could offer one as a changed version of the part it was made from."""
    from sm.patterns import takeback as T
    win._synced("ER01", *deluge.read_song(str(win.sd), "ER01"))
    s = win.studio.song("ER01")
    assert len(s.patterns()) == 7 and [x["clip"]["n"] for x in s.patterns()] == list(range(1, 8))
    assert len(T.clips_of(os.path.join(HERE, "er01", "filled.XML"))) == 7


def test_sync_says_when_the_song_is_not_there(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    said = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: said.append(a[2]))
    win._synced("ER01", [], "card")
    assert "isn't on the Deluge yet" in said[0] and "ER01 Iridium" in said[0]


def test_names_typed_on_the_grid_are_saved(win):
    win._synced("ER01", *deluge.read_song(str(win.sd), "ER01"))
    v = win.card.arrangement
    assert v.name_section(12, "Outro") and v.name_track("midi6", "Roller")
    d = S.load(win.studio.song("ER01").path).d
    assert d["grid"]["sections"][12]["name"] == "Outro" and "Outro" in d["section_names"].values()
    win.card._save_fields()                                   # the form knows nothing of the arrangement
    assert S.load(win.studio.song("ER01").path).d["arrangement"] == d["arrangement"]


def test_every_column_is_the_same_size_and_the_keys_and_clicks_find_them(win):
    win._synced("ER01", *deluge.read_song(str(win.sd), "ER01"))
    cv = win.card.arrangement.canvas
    assert len({cv.col_rect(i).width() for i in range(13)}) == 1
    asked = []
    cv.section_clicked.disconnect()
    cv.section_clicked.connect(asked.append)
    r = cv.col_rect(2)
    QTest.mouseClick(cv, Qt.LeftButton, pos=QPoint(r.center().x(), 10))
    assert asked == [2] and cv.sel == 2
    QTest.mouseClick(cv, Qt.LeftButton, pos=QPoint(cv.col_rect(3).center().x(), 10))
    assert asked == [2] and cv.sel == 3, "a transition is numbered, not named"
    QTest.keyClick(cv, Qt.Key_Right)
    assert cv.sel == 4


def test_the_track_names_stay_in_sight_when_the_grid_scrolls(win):
    win._synced("ER01", *deluge.read_song(str(win.sd), "ER01"))
    v = win.card.arrangement
    v.scroll.setFixedWidth(500)           # not the window's width: how narrow it can go depends on the PC's fonts
    for _ in range(3):
        QApplication.instance().processEvents()
    bar, view = v.scroll.horizontalScrollBar(), v.scroll.viewport().width()
    assert bar.maximum() > 0, f"nothing to scroll: grid {v.canvas.width()} in {view}"
    for _ in range(12):
        QTest.keyClick(v.canvas, Qt.Key_Right)
    last = v.canvas.col_rect(12)
    assert v.canvas.sel == 12 and v.canvas.left() > 0, "the arrow keys bring the last section into view"
    assert last.right() <= v.canvas.left() + view and last.left() >= v.canvas.left()
    assert v.canvas.at(QPoint(v.canvas.left() + 10, 60)) == ("track", 0)
    if os.environ.get("SM_SHOTS"):
        win.grab().save(os.path.join(os.environ["SM_SHOTS"], "scrolled.png"))


def test_the_song_sheet_prints_the_grid(win):
    win._synced("ER01", *deluge.read_song(str(win.sd), "ER01"))
    h = sheet.build_html(win.studio.song("ER01"), win.studio)
    assert "104 bars" in h and "<b>Chorus</b>" in h and "<b>T6</b>" in h and "101–104" in h and "From bar" not in h


def test_the_grid_has_no_way_to_change_the_song():
    """Arranging stays on the Deluge: nothing in the reader, the grid or its view writes a song file."""
    import inspect

    from sm.ui import grid_view
    for m in (A, G, grid_view):
        src = inspect.getsource(m)
        assert not re.search(r"\bopen\(|\.write\(|usb|send\b.*Deluge\(", src), m.__name__
