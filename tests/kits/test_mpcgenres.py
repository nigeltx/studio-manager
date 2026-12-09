"""Akai's genre words mapped onto Nigel's genres (1.34).

The numbers in these tests are from his real card on 9 December 2026: 454 kits in the record, 372 carrying a
genre word, 82 without, 28 distinct words once near-duplicates fold together.
"""
from __future__ import annotations

import json

import pytest

from sm import genres
from sm.kits.library import mpcgenres as G


@pytest.fixture(autouse=True)
def _builtin_genres():
    """The built-in genre list, so a test does not depend on Nigel's own edited one."""
    genres.apply(genres.DEFAULT_GENRES)


# ---------------------------------------------------------------- reading the word off a name
def test_the_genre_word_is_read_not_guessed():
    assert G.word_of("HipHop-Kit-F9 Belmont Kit 98.xtd") == "HipHop"
    assert G.word_of("Techno-Kit-Astral Fm 135.Drum.xpm") == "Techno"
    assert G.word_of("Prog Techno-Kit-Acend Gm 122.Drum.xpm") == "Prog Techno", "a word may hold a space"


def test_a_type_word_where_the_genre_goes_is_not_a_genre():
    """Classic Drum Machines names every kit `Kit-SFM 808 Classy 124`. 82 of his 454 are like this, and
    Nigel's decision is that they keep no genre and are never renamed — so they must not arrive as a word
    to be asked about."""
    assert G.word_of("Kit-SFM 808 Classy 124.xtd") == ""
    assert G.word_of("Program 001.Drum.xpm") == "", "no separator at all is no word"
    assert G.word_of("Drums-Kit-Something.xtd") == ""


def test_the_separator_is_the_packs_own():
    assert G.word_of("Techno_Kit_Astral.xtd", sep="_") == "Techno"
    assert G.word_of("Techno-Kit-Astral.xtd", sep="_") == "", "a pack that declares _ does not split on -"


def test_a_near_duplicate_spelling_is_one_decision():
    """`Lofi` and `LoFi` both appear on his card, and so would `AfroHouse` beside `Afro House`. Asking twice
    for the same word is the kind of thing that made the kit record double."""
    assert G.norm("Lofi") == G.norm("LoFi") == "lofi"
    assert G.norm("Afro House") == G.norm("AfroHouse")
    counts, spelled, _none = G.survey({
        "p/Lofi-Kit-A.xtd": {"name": "Lofi-Kit-A.xtd"},
        "p/LoFi-Kit-B.xtd": {"name": "LoFi-Kit-B.xtd"},
    })
    assert counts == {"lofi": 2}, "one word, two kits"
    assert spelled["lofi"] in ("Lofi", "LoFi"), "the spelling Akai used is kept for display"


# ---------------------------------------------------------------- the three states
def test_decided_to_have_no_genre_is_not_the_same_as_undecided(tmp_path):
    """The distinction the whole file exists for. "I looked at Acoustic and it is not one of my genres" has
    to survive a save, or the dialog asks about it for ever — the for-ever loop that cost four releases in
    the kit record."""
    root = str(tmp_path / "Kits")
    assert G.code_for("Acoustic", {}) is None, "absent means undecided"
    G.save(root, {"acoustic": G.NONE, "techno": "TM"}, {"acoustic": "Acoustic", "techno": "Techno"})
    back = G.read(root)
    assert back["acoustic"] == G.NONE and "acoustic" in back, "a decision of 'none' is kept, not dropped"
    assert G.code_for("Acoustic", back) == G.NONE
    assert G.code_for("Trap", back) is None


def test_no_word_at_all_is_never_a_question():
    assert G.code_for("", {}) == G.NONE


def test_the_file_wins_over_the_defaults(tmp_path):
    """Same arrangement as genres.json, standards.json and sample-types.json: the defaults are only a start,
    so a default can be corrected without a release."""
    root = str(tmp_path / "Kits")
    assert G.DEFAULTS["techno"] == "TM"
    G.save(root, {"techno": "TN"}, {"techno": "Techno"})
    assert G.table_for(root)["techno"] == "TN"
    assert G.table_for(root)["trap"] == "RT", "and everything the file does not mention still comes from them"


def test_an_era_or_a_texture_is_left_undecided():
    """Nigel, 9 Dec 2026, asked to be shown each of these rather than have one guessed: Acoustic, 80s, Lofi,
    Disco, Garage, Latin, Funk, Multi and every House variant. A default here would file 86 kits under a
    guess, which is exactly what he said not to do."""
    for word in ("acoustic", "80s", "90s", "lofi", "disco", "garage", "latin", "funk", "multi",
                 "deephouse", "techhouse", "afrohouse", "basshouse", "classichouse", "futurehouse",
                 "lofihouse"):
        assert word not in G.DEFAULTS, f"{word} must arrive undecided"


def test_the_words_whose_family_is_not_in_doubt_are_pre_filled():
    for word, code in (("techno", "TM"), ("house", "HT"), ("boombap", "RB"), ("trap", "RT"),
                       ("hiphop", "RH"), ("rnb", "RR"), ("drill", "RD"), ("jersey", "RJ"),
                       ("phonk", "RP"), ("neosoul", "RN"), ("hyphy", "RY")):
        assert G.DEFAULTS[word] == code


# ---------------------------------------------------------------- the survey
def test_the_survey_counts_words_and_the_kits_with_none():
    programs = {
        "com.akaipro.a/Techno-Kit-One.xtd": {"name": "Techno-Kit-One.xtd"},
        "com.akaipro.a/Techno-Kit-Two.xtd": {"name": "Techno-Kit-Two.xtd"},
        "com.akaipro.b/Trap-Kit-Three.xtd": {"name": "Trap-Kit-Three.xtd"},
        "com.akaipro.b/Kit-SFM 808.xtd": {"name": "Kit-SFM 808.xtd"},
    }
    counts, spelled, none = G.survey(programs)
    assert counts == {"techno": 2, "trap": 1}
    assert none == 1
    assert spelled["techno"] == "Techno-Kit-One.xtd".split("-")[0]


def test_the_survey_uses_each_packs_declared_separator():
    programs = {"com.akaipro.a/Techno_Kit_One.xtd": {"name": "Techno_Kit_One.xtd"}}
    assert G.survey(programs, {"com.akaipro.a": "_"})[0] == {"techno": 1}
    assert G.survey(programs, {"com.akaipro.a": "-"})[2] == 1, "the wrong separator reads as no word"


def test_undecided_is_biggest_first():
    counts = {"a": 2, "b": 30, "c": 7}
    assert G.undecided(counts, {"a": "TM"}) == ["b", "c"]


# ---------------------------------------------------------------- the Rap family
def test_the_rap_codes_are_frozen():
    """These lock the moment an ID uses one — `RBMP001` is written into a file name on the card. A code that
    changed hands would repoint IDs already minted, the same reason `tests/samples/test_typereg.py` freezes
    every sample type code."""
    assert G.RAP_FAMILY == ("R", "Rap")
    assert G.RAP_SUBS == {"RB": "Boom Bap", "RT": "Trap", "RH": "Hip Hop", "RR": "RnB", "RD": "Drill",
                          "RJ": "Jersey", "RP": "Phonk", "RN": "Neo Soul", "RY": "Hyphy"}
    assert all(c[0] == "R" for c in G.RAP_SUBS), "every sub-genre sits in the family whose letter is R"
    assert len(set(G.RAP_SUBS)) == 9, "and nine distinct second letters, so none is a fudge"


def test_rap_is_reported_missing_until_it_is_in_the_list():
    assert len(G.rap_missing(genres.SUBS)) == 9
    genres.apply({**{c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS},
                  **{c: ("Rap", n) for c, n in G.RAP_SUBS.items()}})
    assert G.rap_missing(genres.SUBS) == {}
    assert genres.FAMILIES["R"] == "Rap"


def test_a_default_naming_a_genre_this_install_lacks_reads_as_undecided(tmp_path):
    """`HT` (House › Tech) is in Nigel's own genres.json and in no built-in list, and the nine Rap codes do
    not exist until he adds them. Filing a kit into a genre the app cannot show would be worse than asking,
    so such a default is dropped and the dialog asks."""
    root = str(tmp_path / "Kits")
    plain = G.table_for(root, genres.SUBS)
    assert "trap" not in plain, "RT does not exist yet, so Trap is still a question"
    assert plain["techno"] == "TM", "and a default that does name a real genre is kept"

    genres.apply({**{c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS},
                  **{c: ("Rap", n) for c, n in G.RAP_SUBS.items()}})
    with_rap = G.table_for(root, genres.SUBS)
    assert with_rap["trap"] == "RT", "once the family is there the default applies"
    for word, code in with_rap.items():
        assert not code or code in genres.SUBS, f"{word} -> {code} is not a genre"


def test_a_decision_of_no_genre_is_never_filtered_out():
    """`usable` drops a code the list has not got, but NONE names no code at all."""
    assert G.usable({"acoustic": G.NONE, "trap": "RT"}, {}) == {"acoustic": G.NONE}


# ---------------------------------------------------------------- the one path that may change genres.json
def test_kits_never_writes_the_genre_list_itself():
    """`Studio.set_genres` checks the new list against the codes IDs already use, applies it everywhere,
    saves it and journals the change. Kits writing genres.json directly would skip all four and lose the
    race with Settings › Genres…, which holds the list in memory while it is open — the ui.json trap."""
    import inspect
    from sm.kits.ui import mpcgenres_ui as U
    code = "\n".join(l.split("#")[0] for l in inspect.getsource(U).split("\n")
                      if not l.strip().startswith(("#", '"', "*")))
    assert "genres.save(" not in code and "genres.apply(" not in code
    assert "add_genres" in inspect.getsource(U.MpcGenresMixin._add_rap_family)


def test_saving_the_mapping_writes_one_file_and_nothing_else(tmp_path):
    """Step 2 of the plan mints nothing and renames nothing: a correction before the mint is free."""
    import inspect
    from sm.kits.ui import mpcgenres_ui as U
    src = inspect.getsource(U.MpcGenresDialog._save)
    assert "G.save(" in src
    for forbidden in ("os.rename(", "os.replace(", "shutil.", "give_ids(", "Plan(", ".write("):
        assert forbidden not in src, f"_save must not call {forbidden}"

    root = str(tmp_path / "Kits")
    G.save(root, {"techno": "TM"}, {"techno": "Techno"})
    data = json.load(open(G.path(root), encoding="utf-8"))
    assert data["format"] == "studio-manager-mpc-genres"
    assert data["genres"] == {"Techno": "TM"}, "the file reads in Akai's own spelling"


def test_the_heading_count_is_rebuilt_not_fixed_at_open(tmp_path, qapp=None):
    """It said "25 still to decide" over a list showing 16 after the Rap family arrived. A number on screen
    that no longer matches the list under it is worse than no number."""
    import inspect
    from sm.kits.ui import mpcgenres_ui as U
    assert "self.sub.setText" in inspect.getsource(U.MpcGenresDialog._changed), \
        "the heading has to be rebuilt whenever a combo moves or the genre list changes"
    assert "setText" not in inspect.getsource(U.MpcGenresDialog.__init__).split("self.sub")[0], \
        "and not written once at open"
