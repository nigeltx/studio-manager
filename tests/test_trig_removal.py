"""TRIG out of DRUMS-2, and DRUMS-1 and GM1 retired (1.50).

Nigel, 12 Dec 2026: *remove the TRIG row, I'm never going to use it*, then *why are we keeping drums-1?* and
*get rid of gm, i'm never going to use it*.

The release changes a STANDARD, which is the thing CLAUDE.md warns hardest about: *a standard changing shape
silently invalidates every card file written in it*, and that cost release 1.33.4. So the property these
tests exist for is the one in `test_a_patterns_hash_does_not_change`: a pattern's identity is the same before
and after the migration, for every one of Nigel's. If that holds, a PC that has migrated and one that has
not agree about every pattern, and nothing already on the card is orphaned.
"""
from __future__ import annotations

import json
import os

from sm import migrations
from sm.patterns import library as L
from sm.patterns import model as PM
from sm.patterns import standards as S

# A drum pattern as a pre-1.50 file holds one: notes by ROW NAME, TRIG among them, and a `standards` claim
# naming two standards that no longer exist.
OLD = {"format": PM.PATTERN_FORMAT, "schema": 1, "id": "PCDR001", "name": "Velvet Groove", "revision": 1,
       "genre": "psychill", "part": "drums", "kind": "kit", "bars": 1, "layout": "DRUMS-2",
       "standards": ["GM1", "MPC"],
       "notes": [[0, 6, "kick", 100, 100, None, None], [96, 6, "snare", 100, 100, None, None],
                 [0, 6, "trig", 100, 100, None, None], [96, 6, "trig", 100, 100, None, None]]}


def _lib(tmp_path, *patterns) -> str:
    """A pattern library on disk, with each pattern under AI\\Claude\\<Genre>\\<Sub>\\Drums."""
    root = str(tmp_path / "Patterns")
    folder = os.path.join(root, L.CLAUDE, "Psy", "Chill", "Drums")
    os.makedirs(folder, exist_ok=True)
    for d in patterns:
        with open(os.path.join(folder, f"{d['id']} {d['name']}.pmpat"), "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
    return root


# ---------------------------------------------------------------- the property the release rests on
def test_a_patterns_hash_does_not_change(tmp_path):
    """The one that matters. A pattern's identity is its notes, and TRIG was never part of what it plays —
    so dropping those notes must not move the hash. If it did, every file already on the Deluge's card would
    read as a stranger's, which is exactly what 1.33.4 had to be released to undo."""
    root = _lib(tmp_path, OLD)
    f = next(iter(L.pattern_files(root))) if hasattr(L, "pattern_files") else None
    path = f or os.path.join(root, L.CLAUDE, "Psy", "Chill", "Drums", "PCDR001 Velvet Groove.pmpat")
    before = PM.load_pattern(path).hash
    assert L.drop_trig_rows(root), "the file did have TRIG notes to take out"
    after = PM.load_pattern(path).hash
    assert before == after, "the migration must not change what a pattern IS"


def test_the_notes_that_play_are_untouched(tmp_path):
    root = _lib(tmp_path, OLD)
    before = PM.load_pattern(os.path.join(root, L.CLAUDE, "Psy", "Chill", "Drums",
                                          "PCDR001 Velvet Groove.pmpat"))
    L.drop_trig_rows(root)
    after = PM.load_pattern(os.path.join(root, L.CLAUDE, "Psy", "Chill", "Drums",
                                         "PCDR001 Velvet Groove.pmpat"))
    assert sorted(before.notes) == sorted(after.notes) == [(0, 6, 0, 100, 100, 0, 0),
                                                           (96, 6, 2, 100, 100, 0, 0)]


# ---------------------------------------------------------------- the migration
def test_the_migration_strips_trig_and_prunes_retired_claims(tmp_path):
    root = _lib(tmp_path, OLD)
    path = os.path.join(root, L.CLAUDE, "Psy", "Chill", "Drums", "PCDR001 Velvet Groove.pmpat")
    said = L.drop_trig_rows(root)
    assert len(said) == 1 and "2 TRIG notes" in said[0]
    d = json.load(open(path, encoding="utf-8"))
    assert not any(str(n[2]).lower() == "trig" for n in d["notes"])
    assert d["standards"] == ["MPC"], "GM1 is retired, so the claim no longer names it"
    assert d["id"] == "PCDR001" and d["genre"] == "psychill", "every other field survives"


def test_the_migration_is_idempotent(tmp_path):
    root = _lib(tmp_path, OLD)
    assert L.drop_trig_rows(root)
    assert L.drop_trig_rows(root) == [], "a second run opens nothing for writing"


def test_the_migration_leaves_archive_revisions_alone(tmp_path):
    """Archive holds older revisions, kept so `deluge.match()` can still name a file on the card as a
    revision of a pattern. Rewriting them would change the hashes that recognise them — and they do not need
    it, because `model.trigger_rows` reads `standards.WAS_TRIGGER_ROW`."""
    root = _lib(tmp_path, OLD)
    arch = os.path.join(root, L.CLAUDE, "Psy", "Chill", "Drums", "Archive")
    os.makedirs(arch)
    with open(os.path.join(arch, "PCDR001 Velvet Groove.pmpat"), "w", encoding="utf-8") as f:
        json.dump(OLD, f, indent=1)
    L.drop_trig_rows(root)
    kept = json.load(open(os.path.join(arch, "PCDR001 Velvet Groove.pmpat"), encoding="utf-8"))
    assert sum(1 for n in kept["notes"] if str(n[2]).lower() == "trig") == 2


def test_the_migration_is_the_last_step_and_runs_from_rescan(tmp_path):
    names = [w for w, _f in migrations.STEPS]
    assert names[-1] == "the TRIG notes out of the pattern library"
    assert migrations.LEVEL == len(migrations.STEPS)
    # it is reached through the Patterns folder of a Studio, like every other pattern step
    root = str(tmp_path)
    _lib(tmp_path, OLD)
    st: dict = {}
    said = migrations.run(st, root)
    assert any("TRIG" in line for line in said)
    assert st[migrations.KEY] == migrations.LEVEL


# ---------------------------------------------------------------- a file nobody has migrated
def test_a_file_with_trig_still_loads(tmp_path):
    """The failure this guards against is the worst kind: `check_pattern` refused such a file outright while
    this was being written, which would have made every Archive revision, every pattern restored from a
    library's trash and every file from a PC that has not migrated unreadable — and made the migration a
    condition of opening the app rather than a tidy-up."""
    p = PM.pattern_from_dict(OLD)
    assert len(p.notes) == 2, "the TRIG notes are dropped on the way in"
    assert p.suits == ["MPC"]
    errs, warns = PM.check_pattern(OLD)
    assert not errs, "a TRIG note is never a reason to refuse a file"
    assert any("TRIG" in w for w in warns), "it is reported, not silently swallowed"
    # and a RETIRED standard in the claim is a warning for the same reason, while an UNKNOWN one is still
    # an error: unknown means a typo, retired means recognised, and reading the two the same way would have
    # refused every pre-1.50 pattern that claims GM1
    assert any("GM1 was retired" in w for w in warns)
    bad = PM.check_pattern(dict(OLD, standards=["DRUMS-9"]))
    assert any("unknown standard 'DRUMS-9'" in e for e in bad[0])


def test_trigger_rows_still_knows_where_trig_was():
    """No standard has a trigger row now, so the live registry alone would answer "none" — and 1.48.1's clip
    matching would go back to comparing a saved pattern's TRIG notes against a clip that has none, which is
    the bug that reported his whole drum library as missing."""
    assert PM.trigger_rows("DRUMS-2") == {15}
    assert PM.trigger_rows("DRUMS-1") == {8}
    assert S.WAS_TRIGGER_ROW == {"DRUMS-2": 15, "DRUMS-1": 8}


def test_a_trig_note_never_becomes_a_kick():
    """Until 1.50 anything DRUMS-2 could not place fell back to the kick in `D1_TO_D2`, which is right for
    the kick click — a click belongs in the kick sample — and wrong for everything else. With TRIG gone from
    DRUMS-2 that fallback would have turned all 219 TRIG notes in Nigel's library into kick hits."""
    assert PM.D1_TO_D2["trig"] == "", "dropped"
    assert PM.D1_TO_D2["click"] == "kick", "and the one deliberate fold still folds"
    d = dict(OLD, layout="DRUMS-1",
             notes=[[0, 6, "kick", 100, 100, None, None], [0, 6, "trig", 100, 100, None, None],
                    [0, 6, "click", 100, 100, None, None]])
    p = PM.pattern_from_dict(d)
    kicks = [n for n in p.notes if n[2] == 0]
    assert len(p.notes) == 2 and len(kicks) == 2, "the click folds onto the kick, the TRIG note goes"
