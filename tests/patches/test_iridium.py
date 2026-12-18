"""1.67: the Iridium as a target, on a transfer card (spec section 32).

Everything here rests on five bench results from 17 Dec 2026 (sm/patches/library/iridium.py says which), and
the tests use Nigel's own factory files from tests/patches/data/iridium - including the two-layer
BT Sabers of Sinai, which is the file bench check 47 renamed to PG04 on the instrument.
"""
import os
import shutil

import pytest

from sm.patches.library import iridium as I
from sm.patches.library import qpat
from sm.patches.library.db import DB
from sm.patches.library.formats import sha
from sm.patches.library.scanner import Scanner

DATA = os.path.join(os.path.dirname(__file__), "data", "iridium")


def raw(name):
    with open(os.path.join(DATA, name), "rb") as f:
        return f.read()


GAL = "00001-Distant Galaxies Wheel 3.qpat"
SAB = "00202-BT Sabers of Sinai.qpat"


@pytest.fixture
def lib(tmp_path):
    root = tmp_path / "Patches"
    fac = root / "Iridium" / "Sources" / "Factory" / "Iridium_Factories" / "Patches+Samples"
    fac.mkdir(parents=True)
    for f in os.listdir(DATA):
        shutil.copy(os.path.join(DATA, f), fac / f)
    db_path = str(tmp_path / "t.db")
    Scanner(db_path, [(str(root), "library")]).run()
    return DB(db_path), str(root)


@pytest.fixture
def card(tmp_path):
    c = tmp_path / "E"
    c.mkdir()
    I.claim(str(c))
    return str(c)


# ---------------------------------------------------------------- the card
def test_a_drive_without_the_marker_is_not_a_card(tmp_path):
    d = tmp_path / "F"; d.mkdir()
    assert not I.is_ours(str(d))
    with pytest.raises(ValueError):
        I.send(str(d), [("x.qpat", b"x")])
    I.claim(str(d))
    assert I.is_ours(str(d))


def test_send_writes_whole_files_into_to_iridium(card):
    data = raw(GAL)
    [p] = I.send(card, [("PD0412 Distant Galaxies.qpat", data)])
    assert p == os.path.join(card, I.HOME, I.OUTGOING, "PD0412 Distant Galaxies.qpat")
    assert open(p, "rb").read() == data
    assert not [f for f in os.listdir(os.path.dirname(p)) if f.endswith(".~sm")]
    assert I.clear_outgoing(card) == 1
    assert not os.listdir(os.path.dirname(p))
    assert os.path.isdir(os.path.join(card, I.TRASH))           # moved, never deleted


# ---------------------------------------------------------------- names and slots
def test_the_slot_is_the_five_digit_prefix():
    assert I.slot_in_name("07003-PG04.qpat") == 7003
    assert I.slot_in_name(GAL) == 1
    assert I.slot_in_name("PG04.qpat") is None
    assert I.slot_in_name("7003-PG04.qpat") is None              # Export always writes five digits
    assert I.slot_file(7003, "PG04") == "07003-PG04.qpat"


def test_rename_changes_only_the_first_layers_name_and_bank():
    """Exactly what was taken to the instrument on 17 Dec and listed as PG04 in bank Songs (bench check 47)."""
    data = raw(SAB)
    out = I.rename(data, "PG04", I.SONG_BANK)
    assert len(out) == len(data)
    ls = qpat.layers(out)
    assert ls[0].name == "PG04" and ls[0].bank == "Songs"
    assert ls[1].name == "BT Sabers of Sinai"                    # the second layer is untouched
    assert sum(a != b for a, b in zip(out, data)) == 23          # the same 23 bytes the bench file changed
    assert qpat.layers(data)[-1].end == len(out)


def test_a_name_too_long_for_the_instrument_is_refused():
    with pytest.raises(ValueError):
        I.rename(raw(GAL), "X" * 33)


# ---------------------------------------------------------------- the record
def test_factory_slots_come_from_the_file_names(lib):
    db, _ = lib
    fac = I.factory_slots(db)
    assert fac[1][1] == "Distant Galaxies Wheel 3"
    assert fac[202][1] == "BT Sabers of Sinai"
    assert set(fac) == {1, 184, 202, 403}


def test_the_record_goes_into_slot_state(lib):
    db, root = lib
    rec = I.load(root)
    I.mark(rec, 7003, sha(raw(SAB)), "PG04", "imported")
    I.mark(rec, 184, None)                                       # a factory slot he deleted
    I.save(root, rec)
    I.to_db(db, I.load(root))
    rows = {r["slot"]: r for r in db.slot_rows("iridium")}
    assert rows[1]["place"] == "1" and rows[1]["info"] == "factory"
    assert 184 not in rows                                       # known empty
    assert rows[7003]["name"] == "PG04" and rows[7003]["bank"] == 0
    assert [s["place"] for s in db.slots_of(sha(raw(SAB)))] == ["202", "7003"]


def test_free_slots_skip_the_song_range_and_whatever_is_recorded(lib):
    db, root = lib
    rec = I.load(root)
    assert I.free_slots(db, rec, 3, start=1) == [2, 3, 4]
    assert I.free_slots(db, rec, 2, start=6999) == [6999, 8000]


def test_restore_factory_names_the_file_by_its_own_slot(lib, card):
    db, _ = lib
    [(s, name, p)] = I.restore_factory(card, db, [202])
    assert os.path.basename(p) == "00202-BT Sabers of Sinai.qpat"
    assert open(p, "rb").read() == raw(SAB)                      # Waldorf's file, byte for byte
    with pytest.raises(ValueError):
        I.restore_factory(card, db, [7003])


# ---------------------------------------------------------------- reading the card
def test_card_patches_skip_what_the_app_put_there(card):
    I.send(card, [("A.qpat", raw(GAL))])
    exp = os.path.join(card, "TEST", "export-001"); os.makedirs(exp)
    open(os.path.join(exp, "08001-PG04.qpat"), "wb").write(I.rename(raw(SAB), "PG04"))
    open(os.path.join(card, "junk.qpat"), "wb").write(b"not a patch")
    got = {os.path.basename(x["path"]): x for x in I.card_patches(card)}
    assert "A.qpat" not in got
    assert got["08001-PG04.qpat"]["slot"] == 8001 and got["08001-PG04.qpat"]["name"] == "PG04"
    assert got["junk.qpat"]["problem"]                           # listed with its reason, never dropped


def test_the_newest_export_of_the_7000s_is_found(card):
    a = os.path.join(card, "EXPORT", "export-001"); os.makedirs(a)
    open(os.path.join(a, "07000-PG04.qpat"), "wb").write(I.rename(raw(SAB), "PG04"))
    open(os.path.join(a, "00001-x.qpat"), "wb").write(raw(GAL))
    assert I.newest_export(card) == a
    got = I.read_export(a)
    assert list(got) == [7000] and got[7000]["name"] == "PG04"


# ---------------------------------------------------------------- Sync 7000s
def _p(data, **k):
    d = {"hash": sha(data), "data": data}
    d.update(k)
    return d


def test_sync_decides_by_hash_against_the_last_sync():
    a = I.rename(raw(SAB), "PG04"); a2 = I.rename(raw(GAL), "PG04")     # PG04 changed somewhere
    b = I.rename(raw(GAL), "PT01")
    c = I.rename(raw(SAB), "IM02A"); c2 = I.rename(raw(GAL), "IM02A")
    base = {"PG04": sha(a), "PT01": sha(b), "IM02A": sha(c)}
    export = {7000: _p(a2, name="PG04"), 7001: _p(b, name="PT01"), 7002: _p(c, name="IM02A")}
    app = {"PG04": _p(a), "PT01": _p(b), "IM02A": _p(c2)}
    plan = {c.name: c.what for c in I.plan_sync(export, app, base)}
    assert plan == {"PG04": "from iridium", "PT01": "in step", "IM02A": "from app"}


def test_a_change_on_both_sides_waits_for_a_choice():
    x = I.rename(raw(SAB), "PG04")
    base = {"PG04": sha(I.rename(raw(GAL), "PG04"))}
    plan = I.plan_sync({7000: _p(x, name="PG04")}, {"PG04": _p(I.rename(raw(GAL), "PG04", "Songs"))}, base)
    assert plan[0].what == "both"
    with pytest.raises(ValueError):
        I.result_set(plan)
    plan[0].choice = "iridium"
    assert I.result_set(plan) == [("PG04", x)]
    assert I.taken_in(plan) == plan


def test_a_patch_that_is_not_a_songs_passes_through_untouched():
    """Something of his own in the 7000s that is not named by a song ID is kept in the set as it is, so
    deleting the range and importing the set never loses it."""
    odd = raw(GAL)
    plan = I.plan_sync({7005: _p(odd, name="Distant Galaxies Wheel 3")}, {}, {})
    assert plan[0].what == "not a song"
    assert I.result_set(plan) == [("Distant Galaxies Wheel 3", odd)]


def test_gone_in_the_app_drops_out_and_gone_on_the_iridium_asks():
    a = I.rename(raw(GAL), "PG04"); b = I.rename(raw(GAL), "PT01")
    base = {"PG04": sha(a), "PT01": sha(b)}
    plan = I.plan_sync({7000: _p(a, name="PG04")}, {"PT01": _p(b)}, base)
    w = {c.name: c for c in plan}
    assert w["PG04"].what == "gone in app"
    assert w["PT01"].what == "gone on iridium" and w["PT01"].choice == "drop"
    assert I.result_set(plan) == []
    w["PT01"].choice = "keep"
    assert I.result_set(plan) == [("PT01", b)]


def test_the_set_is_packed_from_7000_in_name_order_and_replaces_the_last(card):
    keep = [("PG04", I.rename(raw(GAL), "PG04")), ("IM02A", I.rename(raw(SAB), "IM02A"))]
    keep.sort(key=lambda x: x[0])
    I.write_set(card, keep)
    d = os.path.join(card, I.HOME, I.SYNC_DIR)
    assert sorted(os.listdir(d)) == ["07000-IM02A.qpat", "07001-PG04.qpat"]
    I.write_set(card, keep[:1])
    assert sorted(os.listdir(d)) == ["07000-IM02A.qpat"]           # the old set went to SM_TRASH
    rec = {"slots": {"7005": {"hash": "x"}}, "sync": {}, "sent": []}
    I.after_sync(rec, keep)
    assert set(rec["slots"]) == {"7000", "7001"}
    assert rec["sync"] == {"IM02A": sha(keep[0][1]), "PG04": sha(keep[1][1])}
