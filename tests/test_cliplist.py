"""The song card's Patterns list (1.70.1), on Nigel's real ER01: seven clips he made on the Deluge, none of them from a
requested pattern, which is normal and must not read as a fault."""
import os
from types import SimpleNamespace as NS

from PySide6.QtWidgets import QApplication

from sm import cliplist, deluge, sheet
from sm import grid as G
from tests.conftest import pump_until
from tests.test_arrangement_grid import win  # noqa: F401 - the window with ER01 on its card


class Studio:
    """Only what the list asks of the library."""
    def __init__(self, **pats):
        self.p = {k.replace("_", " "): NS(pid=k.replace("_", " "), label=k.replace("_", " "), bars=4) for k in pats}

    def pattern(self, pid):
        return self.p.get(pid)


def synced(win):  # noqa: F811
    win._synced("ER01", *deluge.read_song(str(win.sd), "ER01"))
    return win.studio.song("ER01")


def test_one_line_for_each_clip_in_the_order_of_the_grid(win):  # noqa: F811
    s = synced(win)
    r = cliplist.rows(s, win.studio)
    assert [(x.clip, x.plays) for x in r] == [
        ("Syntakt A", "Intro, Verse"), ("Syntakt B", "Chorus"), ("Bass A", "Intro, Chorus"), ("Bass B", "Verse"),
        ("Drone", "Chorus"), ("Melody", "Verse, Break, Chorus"), ("Low G", "Break, Chorus, Bars 101–104")]
    assert {x.pattern for x in r} == {"Made on the Deluge"} and cliplist.count(s) == "7 clips"
    h = sheet.build_html(s, win.studio)
    assert "Bass B" in h and "not in the library" not in h.split("<h2>Patterns")[1].split("</table>")[0]


def test_a_requested_pattern_is_named_and_says_when_it_was_changed(win):  # noqa: F811
    s = synced(win)
    by = {x.clip: s.patterns()[x.at] for x in cliplist.rows(s, win.studio)}
    by["Bass B"]["id"] = "ER01 BS Verse"
    by["Bass A"]["near"] = {"id": "ER01 BS Intro", "score": 0.7}          # his own song's: changed, however much
    by["Drone"]["near"] = {"id": "PCCH001", "score": 0.6}                 # a library pattern it only resembles
    s.add_pattern("ER01 LD Outro")
    st = Studio(ER01_BS_Verse=1, ER01_BS_Intro=1, PCCH001=1, ER01_LD_Outro=1)
    r = {x.clip: x for x in cliplist.rows(s, st)}
    assert r["Bass B"].pattern == "ER01 BS Verse"
    assert r["Bass A"].pattern == "ER01 BS Intro, changed on the Deluge" and r["Bass A"].pid == "ER01 BS Intro"
    assert r["Drone"].pattern == "Made on the Deluge" and "PCCH001" in r["Drone"].tip
    assert (r["—"].plays, r["—"].pattern) == ("Not in the song", "ER01 LD Outro")
    assert cliplist.count(s) == "7 clips · 2 patterns"


def test_names_follow_the_grid(win):  # noqa: F811
    s = synced(win)
    assert win.card.arrangement.name_track("midi6", "Roller")
    win.card.arrangement.name_section(4, "Hook")                          # the first Verse
    t = win.card.patterns
    assert [t.item(3, j).text() for j in range(4)] == ["Roller B", "Hook, Verse", "4", "Made on the Deluge"]
    assert G.of(s)["sections"][4]["name"] == "Hook"


def test_a_card_from_before_this_version_still_lists_its_clips(win):  # noqa: F811
    s = synced(win)
    for x in s.patterns():
        x["clip"].pop("play")
    r = cliplist.rows(s, win.studio)
    assert len(r) == 7 and r[0].clip == "Clip 1" and r[0].plays == "Sync to see"


def test_a_request_from_a_clip_is_filled_in(win, monkeypatch):  # noqa: F811
    synced(win)
    from sm.patterns.ui import dialogs
    got = []

    def look(d):
        got.append(d)
        if os.environ.get("SM_SHOTS"):
            d.show(); d.grab().save(os.path.join(os.environ["SM_SHOTS"], "request.png"))
        return 0
    monkeypatch.setattr(dialogs.RequestDialog, "exec", look)
    c = win.card
    assert not c.pat_buttons["requestpattern"].isEnabled(), "nothing is selected"
    c.patterns.selectRow(3)
    assert c.pat_buttons["requestpattern"].isEnabled() and not c.pat_buttons["removepattern"].isEnabled()
    c.pat_buttons["requestpattern"].click()
    pump_until(QApplication.instance(), lambda: got, 20)      # the library is read first, in the background
    f = got[0].fields()
    assert (f["part"], f["sections"], f["bars"], f["ids"]) == ("Bass", ["Verse"], "4 bars", ["ER01 BS Verse"])
    text = got[0].out.toPlainText()
    assert "Plays on the song's Bass track, MIDI channel 6." in text and "SUB 37" not in text and got[0].copy_btn.isEnabled()
    c.patterns.selectRow(0)
    m = c.request_menu(c.current_clip())
    assert [a.text() for a in m.actions()] == ["Request a pattern for Intro…", "Request a pattern for Verse…"]
    if os.environ.get("SM_SHOTS"):
        c.scroll.ensureWidgetVisible(c.pat_buttons["removepattern"])
        win.grab().save(os.path.join(os.environ["SM_SHOTS"], "patterns.png"))


def test_there_is_no_way_to_save_a_clip_to_the_library(win):  # noqa: F811
    """His choice, 19 Dec 2026: a clip made on the Deluge stays only in the song."""
    synced(win)
    win.card.patterns.selectRow(0)
    texts = [a.text() for a in win.card.request_menu(win.card.current_clip()).actions()]
    texts += [b.text() for b in win.card.pat_buttons.values()]
    assert not [t for t in texts if "library" in t.lower() or "save" in t.lower()]
    assert not win.card.pat_buttons["copypattern"].isEnabled()
