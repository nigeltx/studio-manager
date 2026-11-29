"""Prepare song (0.2): copies named for the song, written into their slots, only over blanks or this song's copies."""
import json
import os

from sm import prepare as P
from sm import synths as Y
from tests.conftest import DATA
from tests.fake_synths import FakeSub37, FakeTake5

T5 = open(os.path.join(DATA, "t5_mystery_bells.syx"), "rb").read()
S37 = open(os.path.join(DATA, "s37_at_pad_mute.syx"), "rb").read()


def test_copies_get_the_song_name_and_a_good_checksum():
    m = Y.s37_preset(S37, "PT01", 16, 16)
    assert m[:7] == bytes.fromhex("f0040c0208017f") and Y.s37_name(m) == "PT01" and Y.s37_checksum_ok(m)
    assert Y.s37_preset(S37, "103 AT Pad - Mute", 16, 16)[7:] == S37[7:]          # same name back = same data
    t = Y.t5_program(T5, "PT01A", 16, 15)
    assert len(t) == 4695 and t[4:6] == bytes([15, 14]) and Y.t5_name(t) == "PT01A"


def _setup(studio, tmp_path):
    files = tmp_path / "Patches"
    files.mkdir()
    (files / "bells.syx").write_bytes(T5)
    (files / "pad.syx").write_bytes(S37)
    for p in studio.patches:
        if p["id"] in ("PD003", "LD011"):
            p["file"] = str(files / "bells.syx")
        if p["id"] == "BS014":
            p["file"] = str(files / "pad.syx")
    # the Patch Manager's last read of the Sub 37: 16-16 and 16-15 blank
    bs = next(p for p in studio.patches if p["id"] == "BS014")
    studio.patches.append({"id": "UN103", "name": "Init Preset", "synth": "sub37", "slots": [
        {"place": "16-16", "name": "Init Preset"}, {"place": "16-15", "name": "Init Preset"}]})
    from tests.test_core import _two_take5
    s = _two_take5(studio)
    studio.plan_slots(s)
    s.save()
    return s, bs


def test_prepare_writes_both_synths(studio, tmp_path):
    s, _ = _setup(studio, tmp_path)
    t5, s37 = FakeTake5(T5), FakeSub37()
    plan = P.make_plan(s, studio, {"take5": t5, "sub37": s37}.get)
    assert [(ln.synth, ln.place, ln.name, ln.action) for ln in plan.lines] == [
        ("sub37", "16-16", "PT01", "write"), ("take5", "U16-14", "PT01A", "write"), ("take5", "U16-13", "PT01B", "write")]
    assert plan.lines[1].now == "Basic Program"
    P.apply(plan, s)
    assert all(ln.result.startswith(("written", "sent")) for ln in plan.lines)
    assert Y.t5_name(t5.slots[(16, 14)]) == "PT01A" and Y.t5_name(t5.slots[(16, 13)]) == "PT01B"
    assert Y.s37_name(s37.slots[255]) == "PT01" and s37.sent[0] == bytes([0xBE, 32, 1]) and s37.sent[1] == bytes([0xCE, 127])
    assert os.listdir(os.path.join(s.folder, "Backups"))                          # the old Take 5 programs kept
    saved = json.load(open(s.path, encoding="utf-8"))
    assert all(x.get("hash") for x in saved["sounds"] if x["synth"] in ("take5", "sub37"))
    # again: the Take 5 copies read back the same, the Sub 37 line is known → nothing to write
    studio.patches[-1]["slots"][0]["name"] = "PT01"
    again = P.make_plan(s, studio, {"take5": t5, "sub37": s37}.get)
    assert [ln.action for ln in again.lines] == ["ok", "ok", "ok"]


def test_never_over_a_sound_of_yours(studio, tmp_path):
    s, _ = _setup(studio, tmp_path)
    t5 = FakeTake5(T5)
    t5.slots[(16, 14)] = Y.t5_program(T5, "My Lovely Pad", 16, 14)
    studio.patches[-1]["slots"][0]["name"] = "Fat Bass"
    plan = P.make_plan(s, studio, {"take5": t5, "sub37": FakeSub37()}.get)
    acts = {ln.place: (ln.action, ln.reason) for ln in plan.lines}
    assert acts["U16-14"][0] == "blocked" and "My Lovely Pad" in acts["U16-14"][1]
    assert acts["16-16"][0] == "blocked" and "Fat Bass" in acts["16-16"][1]
    assert acts["U16-13"][0] == "write"


def test_bad_read_back_puts_the_old_program_back(studio, tmp_path):
    s, _ = _setup(studio, tmp_path)
    t5 = FakeTake5(T5, broken=True)
    plan = P.make_plan(s, studio, {"take5": t5, "sub37": None}.get)
    assert [ln.action for ln in plan.lines if ln.synth == "sub37"] == ["blocked"]
    P.apply(plan, s)
    ln = [x for x in plan.lines if x.synth == "take5"][0]
    assert ln.result.startswith("failed") and Y.t5_name(t5.slots[(16, 14)]) == "Basic Program"
    assert "hash" not in ln.sound


def test_missing_patch_file_is_blocked(studio, tmp_path):
    s, _ = _setup(studio, tmp_path)
    for p in studio.patches:
        p["file"] = ""
    plan = P.make_plan(s, studio, {"take5": FakeTake5(T5), "sub37": FakeSub37()}.get)
    assert all(ln.action == "blocked" and "patch file" in ln.reason for ln in plan.lines)
