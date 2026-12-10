"""The MPC pack registry and where a pack's untouched originals live (1.38).

The defaults are frozen the way the genre codes and the sample type codes are frozen: a pack's kind decides
a folder name on Drive, and moving a pack between Factory, Paid and Free after the fact would leave 453
originals filed under a path the record no longer points at.
"""
from __future__ import annotations

import json
import os

import pytest

from sm.kits.library import layout as L
from sm.kits.library import mpcrecord as R
from sm.kits.library import mpcsources as S


# ---------------------------------------------------------------- the thirteen
def test_the_six_packs_his_first_pass_called_free_are_factory_now():
    """9 December 2026 he placed them from memory, against the kit counts: *38, 36, 33, 21, 43 are paid. the
    rest are free*. On 10 December Akai's own "MPC One G2 Included Sound Content" turned out to name six of
    those "free" packs — plus F9 Apollo, which he had called paid — as shipping with the instrument, and he
    chose the research (*use the research you found*).

    Frozen here because the change was not free: seven folders moved under `Kits\\MPC\\Sources` and 236 of
    the record's 491 entries had their kept `original` repointed with them. Putting one of them back is
    another migration, so this test is the place that has to be argued with first."""
    was_free = ("com.akaipro.mpc.expansion.classicdrummachines",
                "com.akaipro.mpc.expansion.producerkitessentials",
                "com.akaipro.mpc.expansion.marcopololofiboomvol1",
                "com.akaipro.mpc.expansion.welcometoatlkits",
                "com.akaipro.mpc.expansion.acousticdrumtools",
                "com.akaipro.mpc.expansion.percussiontools")
    for pid in was_free:
        assert S.DEFAULTS[pid] == "factory", f"{pid} was free in his first pass and is bundled"
    assert S.DEFAULTS["com.akaipro.mpc.expansion.f9apolloretrodrumkits"] == "factory"
    # The five he placed paid that the research agrees with, so the override is not wholesale.
    for pid in ("com.akaipro.mpc.expansion.infiniteescapempcexpansion",
                "com.akaipro.mpc.expansion.loneforestmpcexpansion",
                "com.akaipro.mpc.expansion.techno",
                "com.akaipro.mpc.expansion.f9neptune",
                "com.akaipro.mpc.expansion.progressivetechno"):
        assert S.DEFAULTS[pid] == "paid", pid


def test_every_default_kind_is_one_the_layout_has_a_folder_for():
    for pid, kind in S.DEFAULTS.items():
        assert kind in S.KINDS, pid
        assert kind in L.TYPES, f"{kind} has no folder name in the Kits layout"


def test_there_are_only_two_states_because_every_pack_came_from_somewhere():
    """mpcgenres needs a deliberate "no genre" — a kit can honestly have none. A pack cannot, so an absent
    entry means undecided and nothing else; there is no NONE to confuse it with."""
    assert not hasattr(S, "NONE")
    assert S.kind_for("com.akaipro.mpc.expansion.nobodyhasthis", {}) == ""


# ---------------------------------------------------------------- the file wins
def test_the_file_wins_over_the_defaults(tmp_path):
    root = str(tmp_path / "Kits")
    assert S.kind_for("com.akaipro.mpc.expansion.techno", kits_root=root) == "paid"
    S.save(root, {"com.akaipro.mpc.expansion.techno": "free"})
    assert S.kind_for("com.akaipro.mpc.expansion.techno", kits_root=root) == "free"


def test_a_pack_only_the_file_knows_is_read(tmp_path):
    root = str(tmp_path / "Kits")
    S.save(root, {"com.akaipro.mpc.expansion.boughtlater": "paid"})
    t = S.read(root)
    assert t["com.akaipro.mpc.expansion.boughtlater"] == "paid"
    assert t["com.akaipro.mpc.expansion.percussiontools"] == "factory", "the defaults are still there"


def test_a_kind_this_version_does_not_know_is_dropped_rather_than_made_into_a_folder(tmp_path):
    root = str(tmp_path / "Kits")
    os.makedirs(os.path.join(root, "_Studio Manager"))
    with open(S.path_of(root), "w", encoding="utf-8") as f:
        json.dump({"packs": {"com.akaipro.mpc.expansion.techno": "Borrowed"}}, f)
    assert S.kind_for("com.akaipro.mpc.expansion.techno", kits_root=root) == "", \
        "an unknown kind reads as undecided, so nothing guesses and nothing invents a folder"


def test_a_file_that_will_not_parse_falls_back_to_the_defaults(tmp_path):
    root = str(tmp_path / "Kits")
    os.makedirs(os.path.join(root, "_Studio Manager"))
    with open(S.path_of(root), "w", encoding="utf-8") as f:
        f.write("{not json")
    assert S.kind_for("com.akaipro.mpc.expansion.techno", kits_root=root) == "paid"


def test_saving_keeps_only_the_placed_packs(tmp_path):
    root = str(tmp_path / "Kits")
    S.save(root, {"a": "paid", "b": "", "c": None})
    with open(S.path_of(root), encoding="utf-8") as f:
        assert json.load(f)["packs"] == {"a": "paid"}


# ---------------------------------------------------------------- the folder a pack's originals sit in
def test_the_folder_is_the_packs_title_because_a_human_has_to_find_it():
    assert S.folder_name("Classic Drum Machines", "com.akaipro.mpc.expansion.classicdrummachines") == \
        "Classic Drum Machines"


def test_two_packs_sharing_a_title_get_folders_of_their_own():
    """Nigel has two that both declare `MPC Demos and Templates`. The identifier is unique; the title is not,
    which is exactly why 1.33.6 stopped keying the record on it."""
    titles = {"com.akaipro.mpc.expansion.demos": "MPC Demos and Templates",
              "com.akaipro.mpc.expansion.demos2026": "MPC Demos and Templates"}
    a = S.folder_name(titles["com.akaipro.mpc.expansion.demos"], "com.akaipro.mpc.expansion.demos", titles)
    b = S.folder_name(titles["com.akaipro.mpc.expansion.demos2026"],
                      "com.akaipro.mpc.expansion.demos2026", titles)
    assert a != b
    assert "demos" in a and "demos2026" in b


def test_a_title_with_a_separator_in_it_cannot_make_a_subfolder():
    assert "/" not in S.folder_name("Lo/Fi \\ Boom", "com.akaipro.x")


def test_an_unplaced_pack_has_no_sources_folder_rather_than_a_guessed_one(tmp_path):
    root = str(tmp_path / "Kits")
    assert S.originals_dir(root, "com.akaipro.mpc.expansion.boughtlater", "Bought Later") == "", \
        "guessing an acquisition would file a paid pack under Free"


def test_a_placed_pack_lands_under_its_kind(tmp_path):
    root = str(tmp_path / "Kits")
    where = S.originals_dir(root, "com.akaipro.mpc.expansion.techno", "Techno")
    assert where == os.path.join(root, "MPC", "Sources", "Paid", "Techno")


# ---------------------------------------------------------------- paths that survive a drive letter
def test_a_path_inside_the_library_is_stored_relative(tmp_path):
    root = str(tmp_path / "Kits")
    inside = os.path.join(root, "MPC", "Sources", "Paid", "Techno", "Techno-Kit-Astral F#m 135.xpm")
    assert S.rel_to_root(root, inside) == os.path.join(
        "MPC", "Sources", "Paid", "Techno", "Techno-Kit-Astral F#m 135.xpm")


def test_a_path_outside_the_library_is_left_absolute(tmp_path):
    root = str(tmp_path / "Kits")
    outside = str(tmp_path / "Elsewhere" / "Kit.xtd")
    assert S.rel_to_root(root, outside) == outside, "a '..' path would be worse than the absolute one"


def test_a_stored_path_reads_back_either_way(tmp_path):
    root = str(tmp_path / "Kits")
    assert S.abs_from_root(root, os.path.join("MPC", "x.xtd")) == os.path.join(root, "MPC", "x.xtd")
    absolute = str(tmp_path / "old" / "x.xtd")
    assert S.abs_from_root(root, absolute) == absolute, "entries written before 1.38 still resolve"
    assert S.abs_from_root(root, "") == ""


# ---------------------------------------------------------------- keep_original puts it in Sources
def _program(path: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"<MPCVObject><Program/></MPCVObject>")
    return path


def test_a_placed_packs_original_is_kept_in_sources(tmp_path):
    root = str(tmp_path / "Kits")
    p = _program(str(tmp_path / "card" / "Techno" / "Techno-Kit-Astral F#m 135.xpm"))
    rec = R.Record(root)
    stored = rec.keep_original(p, "Techno", "com.akaipro.mpc.expansion.techno")
    assert stored == os.path.join("MPC", "Sources", "Paid", "Techno", "Techno-Kit-Astral F#m 135.xpm")
    assert os.path.isfile(os.path.join(root, stored))


def test_an_unplaced_packs_original_still_goes_to_the_apps_own_folder(tmp_path):
    root = str(tmp_path / "Kits")
    p = _program(str(tmp_path / "card" / "Later" / "Kit.xtd"))
    rec = R.Record(root)
    stored = rec.keep_original(p, "Bought Later", "com.akaipro.mpc.expansion.boughtlater")
    assert R.ORIGINALS in stored, "never a guessed kind"
    assert os.path.isfile(os.path.join(root, stored))


def test_without_an_identifier_there_is_nothing_to_place_it_by(tmp_path):
    """`keep_original` is called from `adopt` and from the normalize run; a caller that has only the title
    gets the old folder rather than a lookup that cannot work."""
    root = str(tmp_path / "Kits")
    p = _program(str(tmp_path / "card" / "Techno" / "Kit.xtd"))
    stored = R.Record(root).keep_original(p, "Techno")
    assert R.ORIGINALS in stored


def test_keeping_an_original_twice_does_not_replace_akais_copy(tmp_path):
    root = str(tmp_path / "Kits")
    p = _program(str(tmp_path / "card" / "Techno" / "Kit.xpm"))
    rec = R.Record(root)
    stored = rec.keep_original(p, "Techno", "com.akaipro.mpc.expansion.techno")
    with open(p, "wb") as f:
        f.write(b"the app's own output")
    assert rec.keep_original(p, "Techno", "com.akaipro.mpc.expansion.techno") == stored
    with open(os.path.join(root, stored), "rb") as f:
        assert b"MPCVObject" in f.read(), "the first copy is the one Akai shipped"


def test_progressive_techno_is_placed_so_its_originals_reach_sources(tmp_path):
    """1.41.1. It was his 13th pack and the registry knew twelve, so normalizing it would have put all 37
    kept originals in the pre-1.38 folder and written a record pointing there — a second migration for
    nothing. The decision has to land BEFORE the first normalize, not after."""
    root = str(tmp_path / "Kits")
    pid = "com.akaipro.mpc.expansion.progressivetechno"
    table = S.read(root)
    assert S.kind_for(pid, table) == "paid"
    assert S.originals_dir(root, pid, "Progressive Techno", table, {}).endswith(
        os.path.join("MPC", "Sources", "Paid", "Progressive Techno"))


# ------------------------------------------------------------------ 1.43: Akai's own lists decide the tier
#
# Frozen the way the Rap genre codes and the sample type codes are frozen, and for the same reason: a pack
# that changed tier would move its kept originals, which repoints every one of its record entries. A change
# here is a migration, never an edit.
BUNDLED_WITH_THE_ONE = (
    "com.akaipro.mpc.expansion.classicdrummachines",
    "com.akaipro.mpc.expansion.percussiontools",
    "com.akaipro.mpc.expansion.acousticdrumtools",
    "com.akaipro.mpc.expansion.marcopololofiboomvol1",
    "com.akaipro.mpc.expansion.f9apolloretrodrumkits",
    "com.akaipro.mpc.expansion.welcometoatlmelodics",
    "com.akaipro.mpc.expansion.welcometoatlsongstarters",
    "com.akaipro.mpc.expansion.welcometoatlkits",
    "com.akaipro.mpc.expansion.producerkitessentials",
)
CORE_MPC_CONTENT = (
    "com.akaipro.mpc.expansion.mpcfactorykits",
    "com.akaipro.mpc.expansion.mpcfactoryinstruments",
    "com.akaipro.mpc.expansion.mpccoreoscillators",
    "com.akaipro.mpc.expansion.mpcdemosandtemplates",
    "com.akaipro.mpc.expansion.mpcdemosandtemplates-2026",
)
BOUGHT = (
    "com.akaipro.mpc.expansion.infiniteescapempcexpansion",
    "com.akaipro.mpc.expansion.progressivetechno",
    "com.akaipro.mpc.expansion.loneforestmpcexpansion",
    "com.akaipro.mpc.expansion.techno",
    "com.akaipro.mpc.expansion.f9neptune",
    "com.akaipro.mpc.expansion.f9geminifutureclassicsynths",
    "com.akaipro.mpc.expansion.f9orionclassicworkstations",
)


def test_what_ships_with_the_instrument_is_factory():
    """Akai's "MPC One G2 Included Sound Content" names these nine, and all nine are on Nigel's card. They
    came with the hardware, so they are Factory — the same thing Samples means by `Factory\\MPC`."""
    for pid in BUNDLED_WITH_THE_ONE:
        assert S.DEFAULTS.get(pid) == "factory", pid


def test_the_mpc_branded_packs_are_core_content():
    for pid in CORE_MPC_CONTENT:
        assert S.DEFAULTS.get(pid) == "factory", pid


def test_the_bought_packs_are_paid():
    """F9 Gemini and F9 Orion are the two where the model matters: Akai bundle them with the Live III and the
    XL, not the One, so on Nigel's One they were bought."""
    for pid in BOUGHT:
        assert S.DEFAULTS.get(pid) == "paid", pid


def test_every_pack_is_placed_and_none_is_free():
    """Twenty-one packs, fourteen Factory and seven Paid. `free` stays a kind — the next pack may be one —
    but nothing Nigel owns was given away, so an entry under Free would be a leftover from his first pass."""
    assert len(S.DEFAULTS) == 21
    assert sorted(S.DEFAULTS.values()).count("factory") == 14
    assert sorted(S.DEFAULTS.values()).count("paid") == 7
    assert "free" not in S.DEFAULTS.values()
    assert "free" in S.KINDS, "the kind itself must stay"
    assert set(S.DEFAULTS) == set(BUNDLED_WITH_THE_ONE + CORE_MPC_CONTENT + BOUGHT)


def test_f9_apollo_can_be_put_back_to_paid_without_a_release(tmp_path):
    """Nigel placed it `paid` from memory on 9 Dec and Akai's list says it ships with the One, so the table
    says factory. He may yet establish he bought it outright — and `mpc-packs.json` is exactly what makes that
    a file he edits rather than a release I build."""
    root = str(tmp_path / "Kits")
    pid = "com.akaipro.mpc.expansion.f9apolloretrodrumkits"
    assert S.kind_for(pid, S.read(root)) == "factory"
    S.save(root, dict(S.DEFAULTS, **{pid: "paid"}))
    assert S.kind_for(pid, S.read(root)) == "paid"


def test_the_two_demos_and_templates_are_told_apart_by_identifier(tmp_path):
    """They declare the same title, which is why the key is the identifier and why `folder_name` appends the
    last segment when a title is shared. Both are placed, so neither falls back to the pre-1.38 folder."""
    a = "com.akaipro.mpc.expansion.mpcdemosandtemplates"
    b = "com.akaipro.mpc.expansion.mpcdemosandtemplates-2026"
    assert a != b and S.DEFAULTS[a] == S.DEFAULTS[b] == "factory"
    titles = {a: "MPC Demos and Templates", b: "MPC Demos and Templates"}
    da = S.originals_dir(str(tmp_path), a, titles[a], S.read(str(tmp_path)), titles)
    db = S.originals_dir(str(tmp_path), b, titles[b], S.read(str(tmp_path)), titles)
    assert da and db and da != db
