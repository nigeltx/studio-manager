"""Set programs in the Deluge song (0.1.2): only the TAKE 5 clip's tag changes; safe write on the card and over USB."""
import os

import pytest

from sm import deluge as D
from sm import deluge_write as W
from tests.conftest import DATA


def _card(studio):
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    studio.plan_slots(s)                    # Take 5 PT01A = U16-14 (U16-15 holds Glass Choir in the test index)
    s.save()
    return s


def test_set_programs_changes_only_the_clip_tag():
    data = open(os.path.join(DATA, "real_pt01.XML"), "rb").read()
    new = W.set_programs(data, {16: (None, 15, 13)})
    ds = D.parse(new, "SONGS/Pt01.XML")
    take5 = [m for m in ds.midi if m["channel"] == 16][0]
    sub37 = [m for m in ds.midi if m["channel"] == 15][0]
    assert (take5["bank"], take5["sub"], take5["pgm"]) == (None, 15, 13)
    assert (sub37["bank"], sub37["sub"], sub37["pgm"]) == (None, None, None)
    assert len(new) - len(data) == len(b'\n\t\t\tmidiSub="15"\n\t\t\tmidiPGM="13"') or b'midiSub="15"' in new
    i = new.index(b'midiChannel="15"')
    assert new[:i] == data[:i]                                   # nothing before the clip changed
    tail = new[new.index(b"midiPGM=\"13\"") + len(b'midiPGM="13"'):]
    assert data.endswith(tail)                                   # nor anything after it
    again = W.set_programs(new, {16: (None, 15, 12)})            # an existing value is changed in place
    assert len(again) == len(new) and b'midiPGM="12"' in again


def test_plan_and_apply_on_a_card(studio, tmp_path):
    s = _card(studio)
    card = tmp_path / "card"
    (card / "SONGS").mkdir(parents=True)
    data = open(os.path.join(DATA, "real_pt01.XML"), "rb").read()
    (card / "SONGS" / "Pt01.XML").write_bytes(data)
    plan, t = W.prepare(str(card), s, "SONGS/Pt01.XML")
    acts = {c.synth: c.action for c in plan.changes}
    assert acts == {"sub37": "set", "take5": "set"}
    labels = " | ".join(c.label for c in plan.todo)
    assert "Sub 1 · Pgm 127" in labels and "Sub 15 · Pgm 13" in labels and "PT01A" in labels
    trash = W.apply(plan, t, s, stamp="2026-11-28 200000")
    assert trash == "SM_TRASH/2026-11-28 200000/SONGS/Pt01.XML"
    assert (card / "SM_TRASH" / "2026-11-28 200000" / "SONGS" / "Pt01.XML").read_bytes() == data
    now = (card / "SONGS" / "Pt01.XML").read_bytes()
    assert b'midiPGM="13"' in now and not (card / "SONGS" / "~SM0001.TMP").exists()
    assert os.listdir(os.path.join(s.folder, "Deluge"))         # the old song kept on Drive
    D.apply(s, D.parse(now, "SONGS/Pt01.XML"), studio)
    assert D.program_checks(s) == []
    plan2, _ = W.prepare(str(card), s, "SONGS/Pt01.XML")
    assert [c.action for c in plan2.changes] == ["ok", "ok"] and W.apply(plan2, t, s) == ""


def test_changed_on_the_deluge_meanwhile_writes_nothing(studio, tmp_path):
    s = _card(studio)
    card = tmp_path / "card"
    (card / "SONGS").mkdir(parents=True)
    data = open(os.path.join(DATA, "real_pt01.XML"), "rb").read()
    (card / "SONGS" / "Pt01.XML").write_bytes(data)
    plan, t = W.prepare(str(card), s, "SONGS/Pt01.XML")
    (card / "SONGS" / "Pt01.XML").write_bytes(data + b" ")
    with pytest.raises(W.WriteError):
        W.apply(plan, t, s)
    assert (card / "SONGS" / "Pt01.XML").read_bytes() == data + b" "


def test_apply_over_usb(studio, tmp_path):
    from sm.usb.link import DelugeLink
    from tests.fake_deluge import FakeDeluge
    s = _card(studio)
    card = tmp_path / "card"
    (card / "SONGS").mkdir(parents=True)
    data = open(os.path.join(DATA, "real_pt01.XML"), "rb").read()
    (card / "SONGS" / "Pt01.XML").write_bytes(data)
    t = W.UsbTarget(DelugeLink(FakeDeluge(str(card)), timeout=5))
    plan, _ = W.prepare("usb", s, "SONGS/Pt01.XML", target=t)
    W.apply(plan, t, s)
    assert b'midiSub="15"' in (card / "SONGS" / "Pt01.XML").read_bytes()
    assert list((card / "SM_TRASH").rglob("Pt01.XML"))


def test_two_clips_on_a_channel_are_left_alone(studio):
    s = _card(studio)
    data = open(os.path.join(DATA, "real_pt01.XML"), "rb").read()
    i = data.index(b"<instrumentClip", data.index(b'midiChannel="15"') - 400)
    j = data.index(b"</instrumentClip>", i) + len(b"</instrumentClip>")
    two = data[:j] + data[i:j] + data[j:]
    plan = W.make_plan(s, "SONGS/Pt01.XML", two)
    c = [c for c in plan.changes if c.synth == "take5"][0]
    assert c.action == "skip" and "2 clips" in c.reason
    after = [m for m in D.parse(plan.new, "x").midi if m["channel"] == 16]
    assert len(after) == 2 and all(m["pgm"] is None for m in after)      # both TAKE 5 clips left as they were
