"""Sync writes names into the song on the Deluge (1.71, spec 34.4 and 34.6), on Nigel's real ER01: `gaps` is his song
before anything was named, `filled` the one whose names and transitions loaded on his Deluge."""
import os
import re

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from sm import deluge
from sm import grid as G
from sm.instruments.deluge import arranger as A
from sm.instruments.deluge import names as N
from tests.conftest import pump_until
from tests.test_arrangement_grid import HERE, card, data, win  # noqa: F401

SONG = "SONGS/ER01 Iridium.XML"


def clip_names(d):
    return {c["key"]: c["name"] for c in N.scan(d)[0]}


def on_track(d, owner):
    return sorted(c["name"] for c in N.scan(d)[0] if c["owner"] == owner)


def sync(c, d):
    """A Sync without a window: read, then write. -> the song as it is on the Deluge afterwards."""
    G.apply(c, A.read(d))
    new, did = N.build(d, *G.to_write(c))
    if new != d:
        raw = A.read(new)
        G.written(c, did, raw["hash"], 1.0)
        G.apply(c, raw)
    return new


def rename(d, was, now):
    out = d.replace(f'clipName="{was}"'.encode(), f'clipName="{now}"'.encode())
    assert out != d
    return out


def saved_again(d):
    """What the Deluge does to a file when he saves it: the same song, not the same bytes."""
    out = re.sub(rb'yScroll="\d+"', b'yScroll="61"', d, count=1)
    assert out != d
    return out


def named():
    """His song with every section named on the card, and one Sync."""
    c = card("gaps")
    for i, n in ((0, "Intro"), (2, "Chorus"), (4, "Verse"), (6, "Break"), (8, "Verse"), (10, "Chorus"), (12, "Outro")):
        assert G.name_section(c, i, n)
    G.name_track(c, "midi6", "Bass")
    return c, sync(c, data("gaps"))


# ---------------------------------------------------------------- the file
def test_only_names_change_and_every_other_byte_stays():
    d = data("gaps")
    c, new = named()
    assert new != d
    bare = lambda x: re.sub(rb'clipName="[^"]*"|\s+presetName="Bass"', b"", x)      # noqa: E731
    assert bare(new) == bare(d)
    a, b = A.read(d), A.read(new)
    assert [t["blocks"] for t in a["tracks"]] == [t["blocks"] for t in b["tracks"]]


def test_the_names_are_the_ones_he_heard_work():
    """The same names the trial wrote by hand on 19 December, clip for clip."""
    _c, new = named()
    trial = clip_names(data("filled"))
    got = clip_names(new)
    assert {k: v for k, v in got.items()} == {k: trial[k] for k in got}
    assert [t["deluge_name"] for t in A.read(new)["tracks"]][1] == "Bass"


def test_a_second_sync_writes_nothing():
    c, new = named()
    assert sync(c, new) == new and sync(c, saved_again(new)) == saved_again(new)


def test_names_the_deluge_could_not_hold_are_made_plain():
    assert N.clean('Café & "Roll" <2>') == "Cafe and Roll 2"
    c = card("gaps")
    G.name_section(c, 0, 'A & B "x"')
    assert G.of(c)["sections"][0]["name"] == "A and B x"
    sync(c, data("gaps"))


def test_a_kit_is_never_renamed():
    c = card("gaps")
    G.name_track(c, "kit:syntakt", "Drums")
    new = sync(c, data("gaps"))
    assert b'presetName="Syntakt"' in new and b"Drums" not in new
    assert G.track_label(G.of(c)["tracks"][0]) == "Drums", "the card keeps its own word for it"


def test_two_clips_on_one_track_never_share_a_name():
    c = card("gaps")
    G.name_section(c, 0, "Verse")                           # Bass A plays here first, Bass B in the Verse
    G.name_section(c, 4, "Verse")
    assert on_track(sync(c, data("gaps")), "midi6") == ["Verse", "Verse 2"]


def test_a_write_that_would_change_anything_else_is_refused():
    d = data("gaps")
    for bad in (d.replace(b'length="768"', b'length="384"', 1), d.replace(b'colour="0"', b'colour="1"', 1),
                d.replace(b'presetName="Syntakt"', b'presetName="Other"', 1), d[:-20]):
        assert bad != d
        with pytest.raises(N.NamesError):
            N.check(d, bad)


# ---------------------------------------------------------------- the Deluge always wins
def test_a_name_changed_on_the_deluge_replaces_the_cards():
    c, new = named()
    G.name_section(c, 4, "Hook")                            # changed on the card...
    there = rename(new, "Verse", "Groove")                  # ...and on the Deluge
    out = sync(c, there)
    assert G.of(c)["sections"][4]["name"] == "Groove" and out == there


def test_a_name_changed_only_on_the_card_goes_to_the_deluge():
    c, new = named()
    G.name_section(c, 4, "Hook")
    out = sync(c, saved_again(new))
    assert on_track(out, "midi6") == ["Hook", "Intro"] and b'"Verse"' not in out
    G.name_section(c, 4, "Zap")                             # and again, though neither is one of the usual words
    assert on_track(sync(c, out), "midi6") == ["Intro", "Zap"]


def test_a_clip_he_named_himself_is_left_alone():
    d = data("gaps").replace(b'clipName=""', b'clipName="Acid"', 1)
    c = card()
    G.apply(c, A.read(d))
    for i, s in enumerate(G.of(c)["sections"]):
        if s["kind"] == "section":
            G.name_section(c, i, f"Part {'ABCDEFG'[i // 2]}")
    assert "Acid" in clip_names(sync(c, d)).values()


def test_a_name_that_ends_in_a_number_comes_back_whole():
    c = card("gaps")
    G.name_section(c, 4, "Drop 2")
    new = sync(c, data("gaps"))
    sync(c, saved_again(new))
    assert G.of(c)["sections"][4]["name"] == "Drop 2"


def test_saving_the_copy_that_was_already_loaded_does_not_lose_the_names():
    """Sync, play on without loading it again, save: every name Sync wrote is gone from the file at once."""
    c, new = named()
    G.name_section(c, 4, "Hook")
    G.name_track(c, "midi6", "Roller")
    newer = sync(c, new)
    out = sync(c, saved_again(new))                         # he saved what was loaded before that Sync
    assert G.of(c)["sections"][4]["name"] == "Hook" and clip_names(out) == clip_names(newer)
    assert G.track_label(G.of(c)["tracks"][1]) == "Roller" and b'presetName="Roller"' in out


def test_one_name_put_back_by_hand_is_him_and_the_deluge_wins():
    c, new = named()
    G.name_section(c, 4, "Hook")
    G.name_section(c, 0, "Start")
    newer = sync(c, new)
    there = saved_again(re.sub(rb'clipName="Hook( 2)?"', b'clipName="Verse"', newer))
    sync(c, there)
    assert [G.of(c)["sections"][i]["name"] for i in (0, 4)] == ["Start", "Verse"]


def test_transitions_are_renumbered_in_playing_order():
    d = data("filled")
    d = re.sub(rb'clipName="Transition (\d)"', lambda m: b'clipName="Transition %d"' % (int(m.group(1)) + 1), d)
    c = card()
    assert clip_names(sync(c, d)) == clip_names(data("filled"))


def test_an_undone_sync_is_not_written_again_until_the_name_changes():
    c, _new = named()
    G.undone(c)
    d = data("gaps")
    assert sync(c, d) == d
    G.name_section(c, 4, "Hook")
    assert on_track(sync(c, d), "midi6") == ["", "Hook"]


def test_a_section_with_no_clip_of_its_own_is_said_to_stay_on_the_card():
    c, new = named()
    assert G.only_here(c) == ["Outro"], "its one clip is the Break's"
    G.name_section(c, 8, "Reprise")                         # the second Verse plays only the first one's clips
    assert sync(c, new) == new and G.only_here(c) == ["Reprise", "Outro"]


# ---------------------------------------------------------------- the window, and the Deluge itself
@pytest.fixture
def said(monkeypatch):
    out = []
    for k in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, k, staticmethod(lambda _p, _t, m, *a, **kw: out.append(m)))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    return out


def press(w, what="sync"):
    w._card_action(what)
    pump_until(QApplication.instance(), lambda: w.card.sync.isEnabled(), 20)


def start(w):
    (w.sd / SONG).write_bytes(data("gaps"))
    press(w)
    for i, n in ((0, "Intro"), (4, "Verse")):
        w.card.arrangement.name_section(i, n)


def test_the_sync_button_writes_keeps_the_old_song_and_undo_puts_it_back(win, said):  # noqa: F811
    assert not win.card.b_undo.isVisible()
    start(win)
    assert (win.sd / SONG).read_bytes() == data("gaps") and said == [], "nothing was named, so nothing was written"
    press(win)
    now = (win.sd / SONG).read_bytes()
    assert on_track(now, "midi6") == ["Intro", "Verse"]
    old = list((win.sd / "SM_TRASH").rglob("ER01 Iridium.XML"))
    assert len(old) == 1 and old[0].read_bytes() == data("gaps")
    assert "Now load ER01 Iridium on the Deluge" in said[-1] and "names written" in win.statusBar().currentMessage()
    assert not [p for p in (win.sd / "SONGS").iterdir() if p.suffix == ".TMP"]
    kept = deluge.newest_kept(win.studio.song("ER01").folder)
    assert open(kept, "rb").read() == now, "the newest kept copy is the one on the Deluge"
    assert len(os.listdir(os.path.dirname(kept))) >= 2, "and the one before it is kept too"
    if os.environ.get("SM_SHOTS"):
        win.grab().save(os.path.join(os.environ["SM_SHOTS"], "names.png"))
    assert win.card.b_undo.isVisible()
    press(win, "undosync")
    pump_until(QApplication.instance(), lambda: win.card.sync.isEnabled() and not win.card.b_undo.isVisible(), 20)
    assert (win.sd / SONG).read_bytes() == data("gaps")
    press(win)
    assert (win.sd / SONG).read_bytes() == data("gaps"), "what was undone is not written straight back"


def test_undo_leaves_a_song_he_has_saved_since(win, said):  # noqa: F811
    start(win)
    press(win)
    later = saved_again((win.sd / SONG).read_bytes())
    (win.sd / SONG).write_bytes(later)
    press(win, "undosync")
    assert (win.sd / SONG).read_bytes() == later and "changed this file since" in said[-1]


def test_a_song_saved_while_sync_was_working_is_read_again(win, said, monkeypatch):  # noqa: F811
    start(win)
    real, later = deluge.write_song, saved_again(data("gaps"))

    def slow(*a, **k):
        if (win.sd / SONG).read_bytes() == data("gaps"):
            (win.sd / SONG).write_bytes(later)
        return real(*a, **k)
    monkeypatch.setattr(deluge, "write_song", slow)
    win._card_action("sync")
    pump_until(QApplication.instance(), lambda: bool(said), 20)
    now = (win.sd / SONG).read_bytes()
    assert b'yScroll="61"' in now and on_track(now, "midi6") == ["Intro", "Verse"]


class Broken:
    """A Deluge that goes away, or copies wrongly, at a chosen moment."""
    how = "test"

    def __init__(self, root, fail):
        from sm.patterns.send import CardTarget
        self.t, self.fail, self.moves = CardTarget(str(root)), fail, 0

    def __getattr__(self, k):
        return getattr(self.t, k)

    def write(self, rel, d):
        self.t.write(rel, d[:-9] if self.fail == "copy" else d)

    def move(self, a, b):
        self.moves += 1
        if self.fail == "swap" and self.moves == 2:
            raise OSError("the cable came out")
        self.t.move(a, b)


@pytest.mark.parametrize("fail", ["copy", "swap"])
def test_a_failed_write_leaves_the_song_where_it_was(tmp_path, fail):
    (tmp_path / "SONGS").mkdir()
    (tmp_path / SONG).write_bytes(data("gaps"))
    f = deluge.parse(data("gaps"), SONG)
    _c, new = named()
    plan = deluge.write_song("", f, new, "song", target=Broken(tmp_path, fail))
    assert plan.lines[0].result.startswith("failed")
    assert (tmp_path / SONG).read_bytes() == data("gaps")


def test_it_works_down_the_usb_cable(tmp_path):
    """The same write through the Deluge's own file commands."""
    from sm.patterns.send import UsbTarget
    from sm.usb.link import DelugeLink
    from tests.fake_deluge import FakeDeluge
    (tmp_path / "SONGS").mkdir()
    (tmp_path / SONG).write_bytes(data("gaps"))
    t = UsbTarget(DelugeLink(FakeDeluge(str(tmp_path)), timeout=2))
    f = deluge.parse(t.read(SONG), SONG)
    _c, new = named()
    plan = deluge.write_song("usb", f, new, "song", target=t)
    assert plan.lines[0].result == "done" and (tmp_path / SONG).read_bytes() == new
    from sm.patterns import send
    steps = deluge.undo_song("usb", send.record(plan), target=t)
    assert steps[0]["result"] == "done" and (tmp_path / SONG).read_bytes() == data("gaps")
    with pytest.raises(deluge.SongMoved):
        deluge.write_song("usb", deluge.parse(new, SONG), new, "song", target=t)
