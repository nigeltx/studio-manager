"""Kit IDs for the MPC's drum programs (1.36).

Numbers lock the moment they are minted, so the rules that keep them meaning one thing are what this file
is mostly about: alphabetical within a code, never reused, never renumbered, and minting twice changes
nothing.
"""
from __future__ import annotations

import json

import pytest

from sm import genres
from sm.kits.library import ids as kitids, mpcgenres as G, mpcids as I, mpcrecord as R


@pytest.fixture(autouse=True)
def _genres():
    genres.apply({**{c: (genres.family_of(c), genres.sub_of(c)) for c in genres.DEFAULT_GENRES},
                  **G.NEEDED, **{"HT": ("House", "Tech")}})


def _entries(*names):
    """A record of `(pack identifier, file name)` pairs."""
    return {f"{pid}/{name}": {"name": name, "pack": pid.rpartition(".")[2]} for pid, name in names}


class FakeReg:
    def __init__(self, last=None, ids=None):
        self.last, self.ids, self.saved = dict(last or {}), dict(ids or {}), False

    def remember(self, kid, key=""):
        g, s, n = kitids.split(kid)
        self.last[g + s] = max(self.last.get(g + s, 0), n)
        self.ids[key or kid] = kid

    def save(self):
        self.saved = True
        return True


# ---------------------------------------------------------------- the ID itself
def test_mp_is_a_kit_id_like_the_deluge_and_the_syntakt():
    assert kitids.SYNTH_CODE["mpc"] == "MP"
    assert "mpc" in kitids.GIVEN_OUT
    assert kitids.code_for("KE", "mpc") == "KEMP"
    assert kitids.split("KEMP007") == ("KE", "MP", 7)
    assert kitids.synth_of("KEMP007") == "mpc"
    assert kitids.SYNTH_CODE["syntakt"] == "SY", "SY still reads, so its numbers stay reserved"


def test_an_id_is_read_back_off_a_file_name():
    """After the rename the name is the only copy a second PC can see — ids.json's key goes stale."""
    assert I.id_in_name("KEMP001 F9 Argon Kit 118.xtd") == "KEMP001"
    assert I.id_in_name("80s-Kit-F9 Argon Kit 118.xtd") == ""
    assert I.bare_name("KEMP001 F9 Argon Kit 118.xtd") == "F9 Argon Kit 118.xtd"


def test_the_card_name_drops_akais_genre_and_type_fields():
    """Nigel, 9 Dec 2026, by example: *TMMP001 F9 Argon Kit 118*. The ID already says the genre."""
    assert I.card_name("TMMP001", "80s-Kit-F9 Argon Kit 118.xtd") == "TMMP001 F9 Argon Kit 118.xtd"
    assert I.card_name("KEMP001", "Kit-SFM 808 Classy 124.xtd") == "KEMP001 SFM 808 Classy 124.xtd"
    assert I.card_name("KAMP001", "Acoustic-Perc-Cajon Combo.xtd") == "KAMP001 Cajon Combo.xtd"


def test_akais_own_suffix_survives_and_so_does_a_hyphen_in_the_name():
    """`.Drum` is Akai's, on an MPC 3 program. And a kit whose own name holds the separator keeps all of it,
    which is what `split(sep, 2)` is for."""
    assert I.card_name("TMMP001", "Techno-Kit-Astral Fm 135.Drum.xpm") == "TMMP001 Astral Fm 135.Drum.xpm"
    assert I.card_name("RTMP001", "Trap-Kit-Lo-Fi Thing.xtd") == "RTMP001 Lo-Fi Thing.xtd"


def test_renaming_an_already_named_file_is_a_no_op():
    assert I.card_name("KEMP001", "KEMP001 SFM 808 Classy 124.xtd") == "KEMP001 SFM 808 Classy 124.xtd"


# ---------------------------------------------------------------- the plan
def test_numbers_go_alphabetically_by_the_kits_own_name():
    """Nigel, 9 Dec 2026. Stable: the same library mints the same numbers, and a pack bought later appends
    rather than renumbering."""
    e = _entries(("com.a", "Techno-Kit-Zulu 120.xtd"),
                 ("com.a", "Techno-Kit-alpha 100.xtd"),
                 ("com.a", "Techno-Kit-Mike 110.xtd"))
    rows = I.plan(e, {"techno": "TL"}, {}, FakeReg())
    assert [r.kid for r in rows] == ["TLMP001", "TLMP002", "TLMP003"]
    assert [I.bare_name(r.name) for r in rows] == ["Techno-Kit-alpha 120.xtd".replace(" 120", " 100"),
                                                   "Techno-Kit-Mike 110.xtd", "Techno-Kit-Zulu 120.xtd"]


def test_a_kit_with_no_genre_takes_no_id():
    """1 of Nigel's 454 — `Multi-F9 Neptune Kick` — and that is his decision, not a gap to fill with UN."""
    e = _entries(("com.a", "Techno-Kit-One.xtd"), ("com.a", "Multi-F9 Neptune Kick.xpm"))
    rows = I.plan(e, {"techno": "TL"}, {}, FakeReg())
    assert [r.name for r in rows] == ["Techno-Kit-One.xtd"]


def test_a_word_mapped_to_no_genre_takes_no_id_either():
    e = _entries(("com.a", "Acoustic-Kit-One.xtd"))
    assert I.plan(e, {"acoustic": G.NONE}, {}, FakeReg()) == []


def test_the_pack_fallback_feeds_the_mint():
    """82 of Nigel's have no genre word at all, so their ID comes from the pack's genre."""
    e = _entries(("com.a", "Kit-SFM 808 Classy 124.xtd"))
    rows = I.plan(e, {}, {"com.a": "KE"}, FakeReg())
    assert [(r.kid, I.card_name(r.kid, r.name)) for r in rows] == \
        [("KEMP001", "KEMP001 SFM 808 Classy 124.xtd")]


def test_the_same_file_in_two_packs_gets_two_ids():
    """32 of Nigel's are shipped by Akai in both MPC Factory Kits and the pack of their own. They are two
    files on the card and the ID goes into the file NAME, so one ID could not name both."""
    e = _entries(("com.a", "Kit-SFM 808 Classy 124.xtd"), ("com.b", "Kit-SFM 808 Classy 124.xtd"))
    rows = I.plan(e, {}, {"com.a": "KE", "com.b": "KE"}, FakeReg())
    assert len({r.kid for r in rows}) == 2
    assert sorted(r.kid for r in rows) == ["KEMP001", "KEMP002"]


def test_an_id_already_held_is_kept_and_its_number_reserved():
    """Minting twice changes nothing — the whole reason the plan can be shown before it is run."""
    e = _entries(("com.a", "Techno-Kit-Alpha.xtd"), ("com.a", "Techno-Kit-Beta.xtd"))
    key = next(k for k in e if "Beta" in k)
    e[key]["id"] = "TLMP009"
    rows = I.plan(e, {"techno": "TL"}, {}, FakeReg())
    got = {I.bare_name(r.name): (r.kid, r.fresh) for r in rows}
    assert got["Techno-Kit-Beta.xtd"] == ("TLMP009", False), "kept"
    assert got["Techno-Kit-Alpha.xtd"][0] == "TLMP010", "and 009 was reserved before a new one was given"


def test_an_id_on_the_file_name_counts_as_held():
    e = _entries(("com.a", "TLMP004 Alpha.xtd"), ("com.a", "Techno-Kit-Beta.xtd"))
    rows = I.plan(e, {"techno": "TL"}, {}, FakeReg())
    got = {r.name: r.kid for r in rows}
    assert got["TLMP004 Alpha.xtd"] == "TLMP004"
    assert got["Techno-Kit-Beta.xtd"] == "TLMP005"


def test_numbers_already_handed_out_are_never_given_again():
    """The registry's `last` is the memory of every number, including kits that are gone — the same rule
    `sm/deletion.py` and `sm/regenre.py` keep for songs."""
    e = _entries(("com.a", "Techno-Kit-One.xtd"))
    rows = I.plan(e, {"techno": "TL"}, {}, FakeReg(last={"TLMP": 40}))
    assert rows[0].kid == "TLMP041"


def test_the_separator_comes_from_the_pack():
    e = _entries(("com.a", "Techno_Kit_One.xtd"))
    rows = I.plan(e, {"techno": "TL"}, {}, FakeReg(), seps={"com.a": "_"})
    assert rows and rows[0].kid == "TLMP001"
    assert I.card_name(rows[0].kid, rows[0].name, "_") == "TLMP001 One.xtd"


# ---------------------------------------------------------------- minting
def test_minting_writes_the_id_to_the_record_and_the_registry(tmp_path):
    root = str(tmp_path / "Kits")
    rec = R.Record(root)
    rec.entries = _entries(("com.a", "Techno-Kit-One.xtd"), ("com.a", "Techno-Kit-Two.xtd"))
    rec.save()
    reg = FakeReg()
    rows = I.plan(rec.entries, {"techno": "TL"}, {}, reg)
    assert I.mint(rec, rows, reg) == 2
    assert reg.saved
    assert sorted(reg.ids.values()) == ["TLMP001", "TLMP002"]

    back = R.Record(root)
    assert sorted(e["id"] for e in back.entries.values()) == ["TLMP001", "TLMP002"]
    assert I.mint(back, I.plan(back.entries, {"techno": "TL"}, {}, FakeReg()), FakeReg()) == 0, \
        "minting again gives nothing away"


def test_minting_renames_nothing(tmp_path):
    """Step 4 is the rename, with its own plan, journal and undo. This one only writes bookkeeping."""
    import inspect
    src = inspect.getsource(I.mint)
    for forbidden in ("os.rename(", "os.replace(", "shutil.", "put_file", "write_bytes"):
        assert forbidden not in src, f"mint must not call {forbidden}"

    root = str(tmp_path / "Kits")
    rec = R.Record(root)
    rec.entries = _entries(("com.a", "Techno-Kit-One.xtd"))
    rec.save()
    reg = FakeReg()
    I.mint(rec, I.plan(rec.entries, {"techno": "TL"}, {}, reg), reg)
    assert list(R.Record(root).entries) == ["com.a/Techno-Kit-One.xtd"], "the key, and the file, are untouched"


def test_a_renamed_kit_still_holds_its_number(tmp_path):
    """The one the first draft got wrong. After the rename a file is `KEMP001 SFM 808 Classy 124.xtd` —
    Akai's genre field is gone, so resolving the genre from the NAME dropped it out of the plan and stopped
    reserving its number. The genre comes from the ID once there is one."""
    e = _entries(("com.unmapped", "KEMP004 SFM 808 Classy 124.xtd"),
                 ("com.a", "Kit-SFM 909 Crisp 123.xtd"))
    rows = I.plan(e, {}, {"com.a": "KE"}, FakeReg())
    got = {r.name: (r.kid, r.fresh) for r in rows}
    assert got["KEMP004 SFM 808 Classy 124.xtd"] == ("KEMP004", False), \
        "in the plan, keeping its ID, even though its pack is unmapped and its name has no genre word"
    assert got["Kit-SFM 909 Crisp 123.xtd"] == ("KEMP005", True), "and 004 was reserved first"


def test_a_nonsense_id_falls_back_to_the_name():
    e = _entries(("com.a", "Techno-Kit-One.xtd"))
    key = next(iter(e))
    e[key]["id"] = "not an id"
    rows = I.plan(e, {"techno": "TL"}, {}, FakeReg())
    assert rows and rows[0].kid == "TLMP001" and rows[0].fresh
