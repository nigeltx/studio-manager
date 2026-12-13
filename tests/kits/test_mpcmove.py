"""DRUMS-3 kit conversion, `sm/kits/library/mpcmove.py` (1.57). Every rule here was settled by ear on Nigel's
MPC on 12 Dec 2026 and proved over all 491 of his kits in the dry run (claude/drums-3-dry-run-2026-12-12.md).
Real program containers throughout - the conftest builders - never a stub."""
from __future__ import annotations

import gzip
import json
import os

import pytest

from tests.kits.conftest import XTD_HEAD, mpc_program
from sm.kits.library import mpcmove as drums3
from sm.kits.library import mpcnorm
from sm.kits.library import mpcrecord as R

KIT = {1: "Kick Deep.wav", 2: "Kick Sub Rumble.wav", 3: "Snare Crack.wav", 4: "Rim Shot.wav",
       5: "Clap Wide.wav", 6: "Closed Hat.wav", 7: "Open Hat.wav", 8: "Shaker Loop Hit.wav",
       9: "Perc Bongo.wav", 10: "Tom Low.wav", 11: "Tom Mid.wav", 12: "Tom High.wav",
       13: "Crash Big.wav", 14: "Ride Bell.wav", 15: "Vocal Hey.wav", 17: "Snare Ghost.wav"}


def _rich_xtd(path, on_pads):
    """An .xtd shaped like Akai's: pad groups, pad colours and per-pad Q-Links as well as the sounds."""
    prog = {"name": "K", "type": 0,
            "programPads": {"Universal": {"value0": False}, "universalPad": 1,
                            "pads": {f"value{i}": 1000 + i for i in range(128)}},
            "customQLinks": [{"name": "Tune", "targetData": [{"instrumentIndex": p - 1, "parameter": 5}
                                                             for p in on_pads] + [{"instrumentIndex": 257}]}],
            "padNoteMap": {"noteForPad": {f"value{i}": (i + 36) % 128 for i in range(128)}},
            "drum": {"padGroup": {f"value{i}": i % 3 for i in range(128)},
                     "instruments": [{"whichMuteGroup": i, "muteTargets": {"value0": 0},
                                      "simultPlayTargets": {"value0": 0},
                                      "layersv": [{"sampleName": on_pads.get(i + 1, ""), "gain": 0.49900054931640625}]}
                                     for i in range(128)]}}
    body = {"data": {"name": "K", "program": prog}}
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write((XTD_HEAD + json.dumps(body)).encode())
    return path


def test_moving_pads_puts_the_voices_on_bank_a_and_carries_everything(tmp_path):
    src = _rich_xtd(str(tmp_path / "K.xtd"), KIT)
    plan = drums3.MovePlan(src)
    assert plan.ok, plan.problem
    out = plan.write(str(tmp_path / "out" / "K.xtd"))
    raw = gzip.open(out).read().decode()
    assert "0.49900054931640625" in raw                      # text surgery, never re-serialised
    prog = json.loads(raw[raw.index("\n{") + 1:])["data"]["program"]
    names = [i["layersv"][0]["sampleName"] for i in prog["drum"]["instruments"]]
    assert names[:13] == ["Kick Deep.wav", "Snare Crack.wav", "Closed Hat.wav", "Open Hat.wav", "Rim Shot.wav",
                          "Clap Wide.wav", "Ride Bell.wav", "Crash Big.wav", "Shaker Loop Hit.wav", "Tom Low.wav",
                          "Tom Mid.wav", "Tom High.wav", "Perc Bongo.wav"]
    assert names[13:16] == ["", "", ""]                      # Perc/FX 2-4: nothing to put there
    # bank B mirrors bank A: the rumble is the second kick (B01), the ghost snare the second snare (B02);
    # the vocal has no place in the mirror, so it goes straight after the last mirrored pad: B03
    assert names[16:19] == ["Kick Sub Rumble.wav", "Snare Ghost.wav", "Vocal Hey.wav"]
    assert names[19:32] == [""] * 13
    # each pad's group, colour and mute group travelled with its sound (old pad 3 = snare -> new pad 2)
    assert prog["drum"]["padGroup"]["value1"] == 2 % 3
    assert prog["programPads"]["pads"]["value1"] == 1002
    assert prog["drum"]["instruments"][1]["whichMuteGroup"] == 2
    # per-pad Q-Links follow their sound; the program-wide one (257) is untouched
    targets = [t["instrumentIndex"] for t in prog["customQLinks"][0]["targetData"]]
    assert targets[-1] == 257
    assert sorted(targets[:-1]) == sorted(plan.new_from_old.index(p - 1) for p in KIT)
    assert [prog["padNoteMap"]["noteForPad"][f"value{i}"] for i in range(128)] == drums3.chromatic()


def test_mute_targets_follow_their_pads_and_a_stop_pad_survives(tmp_path):
    src = _rich_xtd(str(tmp_path / "K.xtd"), KIT)
    raw = gzip.open(src).read().decode()
    # old pad 6 (closed hat) chokes old pad 7 (open hat); empty old pad 20 is a stop pad that cuts old pad 15
    ins_at = [m.start() for m in __import__("re").finditer('"whichMuteGroup"', raw)]
    def set_target(text, pad, value):
        at = text.find('"muteTargets": {"value0": 0}', ins_at[pad - 1])
        return text[:at] + '"muteTargets": {"value0": %d}' % value + text[at + len('"muteTargets": {"value0": 0}'):]
    raw = set_target(set_target(raw, 20, 15), 6, 7)
    with gzip.GzipFile(src, "wb", mtime=0) as fh:
        fh.write(raw.encode())
    plan = drums3.MovePlan(src)
    assert plan.ok, plan.problem and plan.stop_pads == [20]
    out = plan.write(str(tmp_path / "o" / "K.xtd"))
    r = gzip.open(out).read().decode()
    prog = json.loads(r[r.index("\n{") + 1:])["data"]["program"]["drum"]["instruments"]
    # closed hat is now pad 3, open hat pad 4: the choke points at the open hat's new pad
    assert prog[2]["muteTargets"]["value0"] == 4
    # the stop pad was carried (after the extras) and still cuts the vocal, wherever that now is
    stop_new = plan.new_from_old.index(19) + 1
    vocal_new = plan.new_from_old.index(14) + 1
    assert stop_new in [a + 1 for a in plan.leftover_at] and prog[stop_new - 1]["muteTargets"]["value0"] == vocal_new


def test_xml_mute_targets_follow_their_pads(tmp_path):
    import xml.etree.ElementTree as ET
    src = _rich_xpm(str(tmp_path / "K.xpm"), KIT, mute=7)     # pad 1 (kick) chokes old pad 7 (open hat)
    plan = drums3.MovePlan(src)
    assert plan.ok, plan.problem
    out = plan.write(str(tmp_path / "o" / "K.xpm"))
    kick = ET.parse(out).getroot().find("Program").find("Instruments")[0]
    assert kick.findtext("MuteTarget1") == "4"                 # the open hat now lives on pad 4


def test_the_move_never_writes_over_its_source(tmp_path):
    src = _rich_xtd(str(tmp_path / "K.xtd"), KIT)
    with pytest.raises(ValueError):
        drums3.MovePlan(src).write(src)


def test_rs_is_a_rimshot_and_extra_perc_fills_perc_fx_2_to_4_in_pad_order(tmp_path):
    kit = {1: "Kick A.wav", 2: "Snare Hit.wav", 3: "Acoustic-Snare-VT DM RS 08.wav", 4: "Closed Hat.wav",
           5: "Perc Cowbell.wav", 6: "Perc Conga 1.wav", 7: "Disco-Loop Groove.wav", 8: "Perc Conga 2.wav",
           9: "House-FX Pressure.wav", 10: "Perc Woodblock.wav", 11: "Perc Tamb.wav"}
    plan = drums3.MovePlan(_rich_xtd(str(tmp_path / "K.xtd"), kit))
    assert plan.ok, plan.problem
    v = plan.by_voice
    assert v["rim"] == 3
    assert [v["perc"], v["perc2"], v["perc3"], v["perc4"]] == [5, 6, 8, 9]   # pad order; the loop is skipped
    assert plan.extras == [7, 10, 11]
    assert plan.second == {"perc": 10, "perc2": 11}      # more percussion mirrors onto B13, B14
    assert plan.leftover == [7] and plan.leftover_at == [30]   # after B13, B14: the loop is on B15


def test_rs_inside_a_word_is_not_a_rimshot(tmp_path):
    kit = {1: "Kick A.wav", 2: "Snare Hit.wav", 3: "Perc Rasp.wav", 4: "Brs Hit.wav"}
    plan = drums3.MovePlan(_rich_xtd(str(tmp_path / "K.xtd"), kit))
    assert "rim" not in plan.by_voice


def test_bank_b_mirrors_bank_a(tmp_path):
    kit = {1: "Kick 1.wav", 2: "Kick 2.wav", 3: "Snare 1.wav", 4: "Snare 2.wav", 5: "Snare 3.wav",
           6: "Hat Cl 1.wav", 7: "Hat Cl 2.wav", 8: "Hat Op 1.wav", 9: "Hat Op 2.wav", 10: "Clap A.wav",
           11: "Clap B.wav", 12: "Tom Low.wav", 13: "Tom High.wav", 14: "Tom High 2.wav", 15: "Crash 1.wav",
           16: "Crash 2.wav"}
    plan = drums3.MovePlan(_rich_xtd(str(tmp_path / "K.xtd"), kit))
    assert plan.ok, plan.problem
    s = plan.second
    assert (s["kick"], s["snare"], s["chat"], s["ohat"], s["clap"], s["tomh"], s["crash"]) == (2, 4, 7, 9, 11, 14, 16)
    assert plan.leftover == [5]                            # a third snare: after the last mirrored pad (B12 tom)
    assert plan.leftover_at == [28]                        # B13
    assert plan.new_from_old[16] == 1 and plan.new_from_old[17] == 3    # B01 = old pad 2, B02 = old pad 4
    assert plan.new_from_old[28] == 4


def test_leftovers_carry_into_bank_c_only_when_bank_b_is_full(tmp_path):
    kit = {1: "Kick 1.wav", 2: "Snare 1.wav", 3: "Perc A.wav", 4: "Perc B.wav", 5: "Perc C.wav", 6: "Perc D.wav",
           7: "Perc E.wav", 8: "Perc F.wav", 9: "Perc G.wav", 10: "Perc H.wav", 11: "Loop 1.wav"}
    plan = drums3.MovePlan(_rich_xtd(str(tmp_path / "K.xtd"), kit))
    assert plan.ok, plan.problem
    assert plan.leftover == [11] and plan.leftover_at == [32]            # B16 was the last mirrored: C01


def _rich_xpm(path, on_pads, mute=0):
    """An MPC-V XML drum program shaped like F9 Neptune's: instruments, note map, pad groups, escaped-JSON pad
    colours and per-pad Q-Links."""
    instr = "".join(
        f'<Instrument number="{i}"><Volume>0.{i:03d}</Volume><MuteTarget1>{mute if i == 1 else 0}</MuteTarget1>'
        f"<Layers><Layer number=\"1\"><SampleName>{on_pads.get(i, '')}</SampleName></Layer></Layers></Instrument>"
        for i in range(1, 129))
    colours = ",".join(f"&quot;value{i}&quot;: {5000 + i}" for i in range(128))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<MPCVObject><Program type="Drum">'
                 "<ProgramName>K</ProgramName>"
                 "<ProgramPads-v2.10>{&quot;ProgramPads-v2.10&quot;: {&quot;pads&quot;: {" + colours + "}}}"
                 "</ProgramPads-v2.10><Volume>0.670222</Volume>"
                 f"<Instruments>{instr}</Instruments>"
                 "<PadNoteMap>" + "".join(f'<PadNote number="{i}"><Note>{(i + 35) % 128}</Note></PadNote>'
                                          for i in range(1, 129)) + "</PadNoteMap>"
                 "<PadGroupMap>" + "".join(f'<PadGroup number="{i}"><Group>{i % 4}</Group></PadGroup>'
                                           for i in range(1, 129)) + "</PadGroupMap>"
                 "<QLinkAssignments><ProgramMode>" + "".join(
                     f'<QLink index="{k}"><Pad>{k - 1}</Pad><Parameter>518</Parameter></QLink>' for k in range(1, 17))
                 + "</ProgramMode></QLinkAssignments></Program></MPCVObject>")
    return path


def test_xml_kit_moves_with_everything_attached(tmp_path):
    import xml.etree.ElementTree as ET
    src = _rich_xpm(str(tmp_path / "K.xpm"), KIT)
    before = open(src, encoding="utf-8").read()
    plan = drums3.MovePlan(src)
    assert plan.ok, plan.problem
    out = plan.write(str(tmp_path / "out" / "K.xpm"))
    assert open(src, encoding="utf-8").read() == before
    prog = ET.parse(out).getroot().find("Program")
    names = [i.findtext("Layers/Layer/SampleName") or "" for i in prog.find("Instruments")]
    assert [i.get("number") for i in prog.find("Instruments")] == [str(n) for n in range(1, 129)]
    assert names[:4] == ["Kick Deep.wav", "Snare Crack.wav", "Closed Hat.wav", "Open Hat.wav"]
    # old pad 3 (snare) moved to pad 2: its volume, group and colour came too
    snare = prog.find("Instruments")[1]
    assert snare.findtext("Volume") == "0.003"
    assert prog.find("PadGroupMap")[1].findtext("Group") == str(3 % 4)
    assert "&quot;value1&quot;: 5002" in open(out, encoding="utf-8").read()
    assert [int(p.findtext("Note")) for p in prog.find("PadNoteMap")] == drums3.chromatic()
    # Q-Link 3 tuned old pad 3 (index 2, the snare): it now points at the snare's new pad, index 1
    assert prog.findall(".//QLink")[2].findtext("Pad") == "1"
    assert prog.findtext("Volume") == "0.670222"          # program-level settings untouched


def test_akai_type_word_rescues_a_kick_named_kik(tmp_path):
    kit = {1: "HipHop-Kik-Groove1 SM.wav", 2: "HipHop-Snr-Groove1 SM.wav", 3: "HipHop-Hat-Groove2 SM.wav",
           4: "HipHop-Hat-Groove3 SM.wav", 5: "HipHop-Kik-Groove2 SM.wav"}
    plan = drums3.MovePlan(_rich_xtd(str(tmp_path / "K.xtd"), kit))
    assert plan.ok, plan.problem
    assert plan.by_voice["kick"] == 1 and plan.by_voice["snare"] == 2
    assert plan.second["kick"] == 5                     # the second Kik mirrors onto B01
    assert drums3.akai_type_word("Closed Hat.wav") == "Closed Hat.wav"   # a name that already reads is untouched

# ------------------------------------------------------------------ the app knowing a DRUMS-3 kit (1.57)
def test_a_moved_kit_is_recognised_and_an_untouched_akai_kit_is_not(tmp_path):
    """The map alone proves nothing: a DRUMS-3 kit and Akai's untouched kit carry the SAME chromatic map.
    The 1.41.2 trap, from the other side - so the sounds decide."""
    akai = _rich_xtd(str(tmp_path / "Akai.xtd"), KIT)                # chromatic, kick on pad 1 by luck
    assert mpcnorm.is_akai_default(mpcnorm.current_notes(akai))
    assert not drums3.is_drums3_layout(akai) and not mpcnorm.looks_normalized(akai)
    moved = drums3.MovePlan(akai).write(str(tmp_path / "out" / "D3.xtd"))
    assert drums3.is_drums3_layout(moved) and mpcnorm.looks_normalized(moved)


def test_converting_twice_changes_nothing(tmp_path):
    """Idempotent - so a full run that stops half way can simply be run again."""
    for src in (_rich_xtd(str(tmp_path / "K.xtd"), KIT), _rich_xpm(str(tmp_path / "K.xpm"), KIT, mute=7)):
        name = os.path.basename(src)
        once = drums3.MovePlan(src).write(str(tmp_path / "one" / name))
        again = drums3.MovePlan(once)
        assert again.ok and again.identity, again.problem
        twice = again.write(str(tmp_path / "two" / name))
        assert open(twice, "rb").read() == open(once, "rb").read() or name.endswith(".xtd")
        assert mpcnorm.pads_of(twice) == mpcnorm.pads_of(once)


def test_the_kits_window_plans_drums3_and_records_it(tmp_path):
    root = str(tmp_path / "Kits")
    card = tmp_path / "card" / "Pack"
    card.mkdir(parents=True)
    path = _rich_xtd(str(card / "K.xtd"), KIT)
    pack = mpcnorm.pack_for(path, str(tmp_path / "card"))
    plan = mpcnorm.plan_for(path, pack)
    assert isinstance(plan, drums3.MovePlan) and plan.standard == "DRUMS-3"
    assert plan.filled == 13                                        # of sixteen
    rec = R.Record(root)
    plan.write()                                                    # in place, as the window does
    entry = rec.put(plan, path, where="card")
    assert entry["standard"] == "DRUMS-3" and entry["map"]["snare"] == 2
    assert rec.state_of(path, plan.pack_id, plan.name)[0] == R.OK
    # a save on the MPC rewrites the file but keeps the layout: rewritten, not lost
    raw = gzip.open(path).read().decode().replace('"Snare Crack.wav"', '"Snare Crack.wav" ', 0)
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write((raw + " ").encode())
    assert rec.state_of(path, plan.pack_id, plan.name)[0] == R.REWRITTEN
    # an update that puts Akai's own layout back is lost
    _rich_xtd(path, KIT)
    assert rec.state_of(path, plan.pack_id, plan.name)[0] == R.LOST


def test_a_kit_recorded_in_the_old_mpc_standard_still_reads_by_its_own_notes(tmp_path):
    """Kits normalized by 1.33-1.56 keep their entries until they are converted; they must not suddenly
    read as lost because the standard moved on."""
    path = mpc_program(str(tmp_path / "Old.xtd"), "Old", {1: "Kick A.wav", 2: "Snare A.wav", 3: "Closed Hat.wav"})
    old = mpcnorm.Plan(path)
    old.write()
    rec = R.Record(str(tmp_path / "Kits"))
    entry = rec.put(old, path)
    assert entry["standard"] == "MPC"
    assert rec.state_of(path, old.pack_id, old.name)[0] == R.OK, \
        "a kit normalized to MPC is judged by MPC's notes, not as a DRUMS-3 kit that lost its layout"


# ---------------------------------------------------------------- 1.57.1: *rumble on second kick*
def test_b01_is_kept_for_the_second_kick_even_when_there_is_none(tmp_path):
    """A pattern's Kick 2 hits play B01. With a second kick that is where it goes; without one B01 stays
    empty, so leftovers start on B02 and a rumble is silent rather than a loop or a chop."""
    plain = {1: "Kick A.wav", 2: "Snare A.wav", 3: "Closed Hat.wav", 4: "Vox Chop.wav", 5: "Loop 120.wav"}
    plan = drums3.MovePlan(_rich_xtd(str(tmp_path / "NoSecond.xtd"), plain))
    assert plan.ok and not plan.second
    assert plan.leftover_at[0] == 17, "B02 - the first leftover never takes B01"
    out = plan.write(str(tmp_path / "out" / "NoSecond.xtd"))
    assert 17 not in mpcnorm.pads_of(out), "B01 holds no sound"
    assert drums3.is_drums3_layout(out), "and the kit reads as DRUMS-3 afterwards"

    two = {**plain, 6: "Kick B.wav"}
    plan = drums3.MovePlan(_rich_xtd(str(tmp_path / "TwoKicks.xtd"), two))
    assert plan.second == {"kick": 6}
    out = plan.write(str(tmp_path / "out" / "TwoKicks.xtd"))
    assert mpcnorm.pads_of(out)[17] == "Kick B.wav" and mpcnorm.current_notes(out)[16] == drums3.RUMBLE_NOTE


# ---------------------------------------------------------------- 1.57.2: a converted kit reads as itself
@pytest.mark.parametrize("toms", [
    # F9 Mercury's four, in the order Akai ships them - the kit that showed it
    {9: "80s-Tom-F9 Mercury Tom High", 10: "80s-Tom-F9 Mercury Tom Mid Hi", 11: "80s-Tom-F9 Mercury Tom Mid Low",
     12: "80s-Tom-F9 Mercury Tom Low"},
    # SFM 606 Harmonic's shape: two of each pitch
    {9: "Punk-Tom-SFM 606 Harmonic Tom Hi 1", 10: "Punk-Tom-SFM 606 Harmonic Tom Hi 2",
     11: "Punk-Tom-SFM 606 Harmonic Tom Lo 1", 12: "Punk-Tom-SFM 606 Harmonic Tom Lo 2"},
])
def test_a_kit_with_more_toms_than_pads_is_drums3_after_its_own_conversion(tmp_path, toms):
    """Five of Nigel's 491 planned one way before their sounds moved and another way after, so the app would
    have called them lost the moment they were written. A tom that names a pitch must never fill another
    pitch's pad by pad order, because pad order is exactly what the conversion changes."""
    kit = {1: "Kick A.wav", 2: "Snare A.wav", 3: "Closed Hat.wav", **toms}
    once = drums3.MovePlan(_rich_xtd(str(tmp_path / "K.xtd"), kit)).write(str(tmp_path / "out" / "K.xtd"))
    assert drums3.is_drums3_layout(once)
    pads = mpcnorm.pads_of(once)
    assert "Lo" in pads.get(10, "") or "Low" in pads.get(10, ""), f"A10 is a low tom, not {pads.get(10)!r}"
