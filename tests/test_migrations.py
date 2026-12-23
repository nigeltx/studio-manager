"""Every one-time move in one place, run once (1.19.1).

By 1.19 there were five of these and every launch walked Drive five times to find nothing to do; three of
them also lived in the Patterns window's start-up, so on a PC that already had a Studio they waited until
that section was first opened — while Songs reads Patterns\\AI\\Claude at start-up.
"""
from __future__ import annotations

import os

from sm import migrations


class FakeSettings(dict):
    saved = 0

    def save(self):
        FakeSettings.saved += 1


def test_it_does_nothing_at_all_once_the_studio_is_up_to_date(tmp_path, monkeypatch):
    """The whole point: a normal launch must not touch Drive."""
    walked = []
    monkeypatch.setattr(migrations, "STEPS", (("a step", lambda root: walked.append(root) or []),))
    monkeypatch.setattr(migrations, "LEVEL", 1)
    s = FakeSettings({migrations.KEY: 1})
    assert migrations.run(s, str(tmp_path)) == []
    assert walked == [], "nothing should have been looked at"


def test_a_studio_that_needs_bringing_up_to_date_is_migrated_once(tmp_path, monkeypatch):
    runs = []
    monkeypatch.setattr(migrations, "STEPS", (("first", lambda r: runs.append("first") or ["did a thing"]),
                                              ("second", lambda r: runs.append("second") or [])))
    monkeypatch.setattr(migrations, "LEVEL", 2)
    s = FakeSettings()
    said = migrations.run(s, str(tmp_path))
    assert runs == ["first", "second"], "every step, in order"
    assert said == ["first: did a thing"]
    assert s[migrations.KEY] == 2
    runs.clear()
    assert migrations.run(s, str(tmp_path)) == [] and runs == [], "and never again"


def test_a_step_that_fails_is_tried_again_next_time(tmp_path, monkeypatch):
    """A Drive that was offline or mid-sync must not cost a migration for ever."""
    tries = []

    def flaky(root):
        tries.append(1)
        if len(tries) == 1:
            raise OSError("Drive is not there")
        return ["worked the second time"]

    monkeypatch.setattr(migrations, "STEPS", (("flaky", flaky),))
    monkeypatch.setattr(migrations, "LEVEL", 1)
    s = FakeSettings()
    migrations.run(s, str(tmp_path))
    assert migrations.KEY not in s, "a failure must not be recorded as done"
    said = migrations.run(s, str(tmp_path))
    assert said == ["flaky: worked the second time"] and s[migrations.KEY] == 1


def test_one_step_failing_does_not_stop_the_others(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(migrations, "STEPS", (
        ("bad", lambda r: (_ for _ in ()).throw(OSError("no"))),
        ("good", lambda r: ran.append("good") or ["fine"]),
    ))
    monkeypatch.setattr(migrations, "LEVEL", 2)
    assert "good: fine" in migrations.run(FakeSettings(), str(tmp_path))
    assert ran == ["good"]


def test_a_studio_folder_that_is_not_there_is_not_a_problem():
    assert migrations.run(FakeSettings(), "") == []
    assert migrations.run(FakeSettings(), "/definitely/not/here") == []


def test_the_real_steps_are_all_there_and_in_the_right_order():
    """The marker rename must come first — everything after it writes into that folder — and the kits move
    before any kit is read. The MPC originals need that rename to have happened, because the record they
    repoint lives IN the marker folder; the song cards come after it for the same reason."""
    names = [w for w, _ in migrations.STEPS]
    assert "the library folders' one name" == names[0]
    assert "the kits into the Kits library" == names[1]
    assert "the MPC originals into the right tier" in names
    assert "the TRIG notes out of the pattern library" == names[-8]
    assert "the pattern send onto DRUMS-3" == names[-7]       # 1.57; touches no folder, so order is free
    # 1.58: the library into DRUMS-3 comes after the TRIG strip, so a file still carrying TRIG has it taken
    # out first; the DRUMS-2 send tick is a setting and touches no folder
    assert "the pattern library into DRUMS-3" == names[-6]
    assert "a DRUMS-2 send tick onto DRUMS-3" == names[-5]
    # 1.61: after DRUMS-3, so a lettered file it keeps is already in the library's layout
    assert "the lettered sections down to one each" == names[-4]
    assert "a song's duplicate patterns down to one" == names[-3]       # 1.61.1
    assert "Julianna in line on the Sub 37" == names[-2]                # 1.72; touches Effects alone
    assert "the mixer's channels renamed for Setup Guide v3.5" == names[-1]     # 1.72.1; Effects alone too
    assert migrations.LEVEL == len(migrations.STEPS) == 15


def test_the_real_steps_run_on_a_real_studio(tmp_path):
    """End to end, with the actual functions: an old marker folder and an old Claude folder both move."""
    import json
    root = str(tmp_path / "Studio")
    for lib in ("Patterns", "Patches", "Samples", "Kits", "Songs"):
        os.makedirs(os.path.join(root, lib), exist_ok=True)
    os.makedirs(os.path.join(root, "Patterns", "_Pattern Manager"), exist_ok=True)
    with open(os.path.join(root, "Patterns", "_Pattern Manager", "ids.json"), "w", encoding="utf-8") as f:
        json.dump({"k": "PCDR001"}, f)

    s = FakeSettings()
    migrations.run(s, root)
    from sm import marker
    assert os.path.isdir(os.path.join(root, "Patterns", marker.NAME))
    assert os.path.isfile(os.path.join(root, "Patterns", marker.NAME, "ids.json"))
    assert s[migrations.KEY] == migrations.LEVEL


def test_the_patterns_window_no_longer_does_them_itself():
    """They were there, and ran only when that section was first opened. The source is the honest check."""
    import inspect

    from sm.patterns.ui.main_window import MainWindow
    src = inspect.getsource(MainWindow._startup)
    for gone in ("move_to_ai", "split_genre_folders", "retire_sets"):
        assert gone not in src, f"{gone} is still in the Patterns window's start-up"
    assert "make_folders" in src, "but making a missing library is not a migration and should stay"


# ---------------------------------------------------------------- 1.43: the MPC originals into the right tier
def _kits_with(tmp_path, packs):
    """A Kits library whose record holds one entry per kit, each with its kept original on disk where the
    record says. `packs` is {identifier: (title, tier, [kit names])} — the tier is where they sit NOW."""
    import json

    from sm import marker
    kits = str(tmp_path / "Kits")
    os.makedirs(os.path.join(kits, marker.NAME), exist_ok=True)
    progs = {}
    for pid, (title, tier, names) in packs.items():
        for n in names:
            rel = "/".join(("MPC", "Sources", tier, title, n))
            progs[f"{pid}/{n}"] = {"pack": title, "pack_id": pid, "original": rel, "written_sha1": "x"}
            p = os.path.join(kits, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(f"{pid}/{n}")          # the content names the kit, so a move can be proven to carry it
    with open(os.path.join(kits, marker.NAME, "mpc-normalized.json"), "w", encoding="utf-8") as f:
        json.dump({"format": "studio-manager-mpc-normalized", "programs": progs}, f)
    return kits, progs


def _record(kits):
    from sm.kits.library import mpcrecord
    return mpcrecord.Record(kits).entries


def _orig(kits, key):
    return _record(kits)[key]["original"].replace("\\", "/")


FREE_THEN = {"com.akaipro.mpc.expansion.percussiontools": ("Percussion Tools", "Free", ["a.xtd", "b.xtd"])}
PAID_STILL = {"com.akaipro.mpc.expansion.techno": ("Techno", "Paid", ["t.xtd"])}


def test_a_packs_originals_move_to_its_tier_and_the_record_follows(tmp_path):
    """The two have to travel together. An entry's `original` is the only thing that finds Akai's untouched
    file for a renamed kit — `original_for`'s fallback builds the path from the kit's CURRENT name — so a
    moved folder with a stale record is Revert dead for the whole pack."""
    root = str(tmp_path)
    kits, progs = _kits_with(tmp_path, dict(FREE_THEN, **PAID_STILL))
    said = migrations._mpc_packs(root)

    assert any("Percussion Tools" in s and "Factory" in s for s in said), said
    for key in progs:
        rel = _orig(kits, key)
        here = os.path.join(kits, rel.replace("/", os.sep))
        assert os.path.isfile(here), f"{key} lost its original"
        with open(here, encoding="utf-8") as f:
            assert f.read() == key, "the move carried the wrong file"
    assert "Sources/Factory/" in _orig(kits, "com.akaipro.mpc.expansion.percussiontools/a.xtd")
    assert "Sources/Paid/" in _orig(kits, "com.akaipro.mpc.expansion.techno/t.xtd"), "paid is left alone"
    assert not os.path.exists(os.path.join(kits, "MPC", "Sources", "Free", "Percussion Tools"))


def test_running_it_again_does_nothing(tmp_path):
    root = str(tmp_path)
    _kits_with(tmp_path, FREE_THEN)
    assert migrations._mpc_packs(root)
    assert migrations._mpc_packs(root) == []


def test_an_interrupted_run_heals_itself(tmp_path):
    """The rename and the save are two steps, so a crash between them leaves files moved and paths stale.
    Every run therefore repoints an entry whose original is gone from where the record says and present where
    the table says — which is also exactly what makes the step idempotent."""
    root = str(tmp_path)
    kits, _ = _kits_with(tmp_path, FREE_THEN)
    src = os.path.join(kits, "MPC", "Sources", "Free", "Percussion Tools")
    dst = os.path.join(kits, "MPC", "Sources", "Factory", "Percussion Tools")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.replace(src, dst)                       # moved, record untouched: the crash
    key = "com.akaipro.mpc.expansion.percussiontools/a.xtd"
    assert "Sources/Free/" in _orig(kits, key)
    migrations._mpc_packs(root)
    assert "Sources/Factory/" in _orig(kits, key)
    assert os.path.isfile(os.path.join(kits, _orig(kits, key).replace("/", os.sep)))


def test_a_part_moved_pack_is_finished_rather_than_skipped(tmp_path):
    """Both folders exist, so the whole-folder rename cannot be used and it falls to moving file by file."""
    root = str(tmp_path)
    kits, progs = _kits_with(tmp_path, FREE_THEN)
    src = os.path.join(kits, "MPC", "Sources", "Free", "Percussion Tools")
    dst = os.path.join(kits, "MPC", "Sources", "Factory", "Percussion Tools")
    os.makedirs(dst, exist_ok=True)
    os.replace(os.path.join(src, "a.xtd"), os.path.join(dst, "a.xtd"))
    migrations._mpc_packs(root)
    for key in progs:
        assert "Sources/Factory/" in _orig(kits, key)
        assert os.path.isfile(os.path.join(kits, _orig(kits, key).replace("/", os.sep)))
    assert not os.path.exists(src), "the folder it emptied should not be left behind"


def test_a_pack_nobody_has_placed_is_left_exactly_where_it_is(tmp_path):
    """`originals_dir` answers "" for an unplaced pack rather than guessing a tier, and this step must not
    undo that by inventing one — filing a paid pack under Free is the thing that rule exists to prevent."""
    root = str(tmp_path)
    kits, _ = _kits_with(tmp_path, {"com.akaipro.mpc.expansion.boughtlater":
                                    ("Bought Later", "Paid", ["z.xtd"])})
    assert migrations._mpc_packs(root) == []
    assert "Sources/Paid/" in _orig(kits, "com.akaipro.mpc.expansion.boughtlater/z.xtd")


def test_the_file_a_user_edited_decides_the_tier_not_the_built_in_table(tmp_path):
    """`mpc-packs.json` wins, so Nigel putting F9 Apollo back to paid moves its originals back without a
    release — which is the only reason overriding the research is cheap."""
    from sm.kits.library import mpcsources
    root = str(tmp_path)
    pid = "com.akaipro.mpc.expansion.f9apolloretrodrumkits"
    kits, _ = _kits_with(tmp_path, {pid: ("F9 Apollo Retro Drum Kits", "Paid", ["k.xtd"])})
    mpcsources.save(kits, {pid: "paid"})
    assert migrations._mpc_packs(root) == []
    assert "Sources/Paid/" in _orig(kits, f"{pid}/k.xtd")


def test_no_kits_library_is_not_an_error(tmp_path):
    assert migrations._mpc_packs(str(tmp_path)) == []


# ---------------------------------------------------------------- 1.46: the Syntakt's sound lines
#
# Nigel, 10 Dec 2026: *remove everything from the app that applies to the syntakt and the roland. I have
# finally landed on the only drum machine I'm going to use - the MPC*, and he chose to have the sound lines
# stripped from the song cards rather than left in place unread. So this is the one migration that edits a
# song card, and what matters is that nothing is lost and that a second run does nothing.
def _card(root, sid, name, sounds):
    import json
    folder = os.path.join(root, "Songs", f"{sid} {name}")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{sid}.song")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"format": "studio-manager-song", "schema": 1, "id": sid, "name": name,
                   "genre": "Psy", "subgenre": "Goa", "sounds": sounds,
                   "syntakt": {"kit": "A05", "note": "the old kit block"}}, f)
    return path


def _read(path):
    import json
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def test_the_syntakt_sound_lines_go_and_the_others_stay(tmp_path):
    root = str(tmp_path)
    p = _card(root, "PG04", "Ember Gate",
              [{"synth": "take5", "origin": "KK001"}, {"synth": "syntakt", "origin": "ST007"},
               {"synth": "sub37", "origin": "BS002"}, {"synth": "Syntakt", "origin": "ST008"}])
    said = migrations._syntakt_sound_lines(root)
    got = _read(p)["sounds"]
    assert [x["synth"] for x in got] == ["take5", "sub37"], "both Syntakt lines went, whatever their case"
    assert any("2 sound lines removed" in x for x in said)


def test_what_was_removed_is_written_down_before_the_card_is_saved(tmp_path):
    """A card is the only record of which sound a song used on which synth. The instrument leaving the app is
    no reason for that to stop being recoverable, so the lines go to a file in the Songs marker folder."""
    from sm import marker
    root = str(tmp_path)
    _card(root, "PG04", "Ember Gate", [{"synth": "syntakt", "origin": "ST007", "name": "BASS SLAP"}])
    migrations._syntakt_sound_lines(root)
    rec = _read(os.path.join(root, "Songs", marker.NAME, "syntakt-sounds-removed.json"))
    assert rec["PG04"] == [{"synth": "syntakt", "origin": "ST007", "name": "BASS SLAP"}]


def test_the_old_syntakt_kit_block_is_not_touched(tmp_path):
    """It has been left in the file unread since 1.26 on purpose (sm/song.py). A kit is not a sound line."""
    root = str(tmp_path)
    p = _card(root, "PG04", "Ember Gate", [{"synth": "syntakt", "origin": "ST007"}])
    migrations._syntakt_sound_lines(root)
    assert _read(p)["syntakt"] == {"kit": "A05", "note": "the old kit block"}


def test_a_card_with_no_syntakt_line_is_not_rewritten_and_a_second_run_does_nothing(tmp_path):
    root = str(tmp_path)
    clean = _card(root, "PG05", "Other", [{"synth": "take5", "origin": "KK001"}])
    was = os.path.getmtime(clean)
    dirty = _card(root, "PG04", "Ember Gate", [{"synth": "syntakt", "origin": "ST007"}])
    assert migrations._syntakt_sound_lines(root)
    assert os.path.getmtime(clean) == was, "a card with nothing to change is not saved"
    assert migrations._syntakt_sound_lines(root) == [], "idempotent"
    assert _read(dirty)["sounds"] == []


def test_a_card_that_cannot_be_read_is_left_alone_and_said_so(tmp_path):
    """Never half-written: the same rule the rest of the app follows for a file it does not understand."""
    root = str(tmp_path)
    folder = os.path.join(root, "Songs", "PG06 Broken")
    os.makedirs(folder)
    bad = os.path.join(folder, "PG06.song")
    open(bad, "w", encoding="utf-8").write("{ not json")
    said = migrations._syntakt_sound_lines(root)
    assert any("left alone" in x for x in said)
    assert open(bad, encoding="utf-8").read() == "{ not json"


def test_no_songs_folder_is_not_an_error(tmp_path):
    assert migrations._syntakt_sound_lines(str(tmp_path)) == []
