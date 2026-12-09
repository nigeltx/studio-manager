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
    """`Studio.save_genres` checks the new list against the codes IDs already use, applies it everywhere,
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


# ---------------------------------------------------------------- reading the separators off a real tree
def _pack(folder, pid, title, sep="-"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Expansion.xml").write_text(
        '<?xml version="1.0"?><expansion version="1.0">'
        f"<identifier>{pid}</identifier><title>{title}</title>"
        f"<manufacturer>Akai</manufacturer><separator>{sep}</separator></expansion>", encoding="utf-8")


def test_seps_for_runs_against_a_real_card(tmp_path):
    """1.34.2. This called `pack.genre_sep()` and `genre_sep` is a PROPERTY, so opening the dialog on a real
    card raised `TypeError: 'str' object is not callable` immediately.

    Nothing caught it because the screenshot harness and every test passed their own `seps` dict, so the one
    function that touches the card was never executed — the same shape as the 1.31.0 bug, where a UI harness
    with an empty library proved nothing about a loop over library rows. So this test builds a card and runs
    it.
    """
    from sm.kits.ui.mpcgenres_ui import seps_for
    card = tmp_path / "card"
    _pack(card / "Expansions" / "Techno", "com.akaipro.mpc.expansion.techno", "Techno", "-")
    _pack(card / "Expansions" / "Odd Pack", "com.akaipro.mpc.expansion.odd", "Odd", "_")
    got = seps_for([("MPC card", str(card))])
    assert got == {"com.akaipro.mpc.expansion.techno": "-", "com.akaipro.mpc.expansion.odd": "_"}
    assert all(isinstance(v, str) for v in got.values()), "a separator, not a bound method"


def test_seps_for_reads_manifests_not_every_program(tmp_path):
    """The separators live one per pack. Going through `plan_folder` visited all 454 of Nigel's programs to
    learn 20 answers, on the UI thread."""
    import inspect
    from sm.kits.ui import mpcgenres_ui as U
    body = inspect.getsource(U.seps_for).split('"""')[-1]      # the code, not the docstring that explains it
    assert "plan_folder" not in body and "pack_at" in body

    card = tmp_path / "card"
    _pack(card / "Expansions" / "Techno", "com.akaipro.mpc.expansion.techno", "Techno")
    for i in range(5):
        # deliberately not real programs: seps_for must not open them at all
        (card / "Expansions" / "Techno" / f"Techno-Kit-{i}.xtd").write_bytes(b"not a program")
    assert U.seps_for([("MPC card", str(card))]) == {"com.akaipro.mpc.expansion.techno": "-"}


def test_seps_for_skips_the_apps_own_folder_and_the_data_folders(tmp_path):
    """A kept original sits under the app's folder with its pack's name; a project's manifest is not a pack
    of kits. Same skips as plan_folder, or the two disagree about what a pack is."""
    from sm import marker
    from sm.kits.ui.mpcgenres_ui import seps_for
    from sm.kits.library import mpcrecord as R2
    card = tmp_path / "card"
    _pack(card / "Expansions" / "Techno", "com.akaipro.mpc.expansion.techno", "Techno")
    _pack(card / "Samples" / marker.NAME / R2.ORIGINALS / "Techno", "com.akaipro.backup", "Backup")
    _pack(card / "Expansions" / "Demo_[ProjectData]", "com.akaipro.project", "Project")
    assert seps_for([("MPC card", str(card))]) == {"com.akaipro.mpc.expansion.techno": "-"}


def test_the_genres_survey_runs_off_the_ui_thread():
    """1.34.2. `mpc_genres` walked the card inline, so the window stopped answering Windows while it did —
    `sm.stuck` logged it and wrote frozen.txt on Nigel's PC. That is the 1.28.1 bug class, and Kits is where
    it was found the first time; a new window action in this section has no excuse for repeating it."""
    import inspect
    from sm.kits.ui import mpcgenres_ui as U
    src = inspect.getsource(U.MpcGenresMixin.mpc_genres)
    assert "run_job" in src, "the survey belongs on the shared job helper"
    before = src.split("def work(")[0]
    assert "seps_for(" not in before and "G.survey(" not in before, \
        "and nothing may read the card before the job starts"


# ---------------------------------------------------------------- the hook, actually called
def test_the_hook_calls_methods_that_exist_on_studio():
    """1.34.3. `_kit_hooks.add_genres` called `st.set_genres(...)`. The method is `save_genres` — the name
    was invented from a glance at the file, and clicking "Add the Rap family…" raised
    `AttributeError: 'Studio' object has no attribute 'set_genres'`.

    The 1.34.2 test asserted the string "add_genres" appeared in the source, which a wrong method name sails
    straight through. This one takes every `st.<method>(` the hook calls and asks the real class, so a rename
    or a typo fails here instead of in Nigel's hands.
    """
    import inspect
    import re
    from sm.studio import Studio
    from sm.ui.main_window import MainWindow
    src = inspect.getsource(MainWindow._kit_hooks)
    called = set(re.findall(r"\bst\.([A-Za-z_]\w*)\s*\(", src))
    assert called, "the hook is supposed to call Studio"
    for name in sorted(called):
        assert hasattr(Studio, name), f"the Kits hook calls Studio.{name}, which does not exist"


def test_adding_the_rap_family_really_adds_it(tmp_path):
    """The whole path the button runs, against a real Studio: nine genres in, genres.json out, and the list
    in force everywhere. Nothing in 1.34 or 1.34.2 executed this — both tests read source text."""
    from tests.conftest import make_studio
    from sm.studio import open_studio
    root = make_studio(str(tmp_path / "Studio"), seed=False)
    st = open_studio(root)

    table = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS}
    for code, sub in G.RAP_SUBS.items():
        table[code] = ("Rap", sub)
    problems = st.save_genres(table)
    assert problems == [], problems

    assert G.rap_missing(genres.SUBS) == {}, "all nine are in the list in force"
    assert genres.FAMILIES["R"] == "Rap"
    on_disk = genres.read(st.genres_path)
    assert on_disk["RB"] == ("Rap", "Boom Bap"), "and written to genres.json, not only applied in memory"

    # and now the defaults that were dropped for naming a genre this install lacked come back
    assert G.table_for(str(tmp_path / "Kits"), genres.SUBS)["trap"] == "RT"


def test_the_whole_action_runs_against_a_card(tmp_path, monkeypatch):
    """The toolbar action itself — `mpc_genres()` through `run_job`, the Rap button, then Save — with only
    *which card* stubbed.

    This is the test that was missing. 1.34 shipped `pack.genre_sep()` on a property and 1.34.2 shipped
    `st.set_genres(...)` under the wrong name, and neither could survive one real run; both got through
    because every test fed the code its answers instead of making it go and fetch them.
    """
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    from sm.studio import open_studio
    from sm.kits.ui import mpcnorm_ui as MN
    from sm.kits.ui.main_window import MainWindow as KitsWindow
    from sm.kits.library import mpcrecord as R2
    app = QApplication.instance() or QApplication([])

    sroot = tmp_path / "Studio"
    (sroot / "Songs").mkdir(parents=True)
    (sroot / "Patches").mkdir()
    (sroot / "Patterns").mkdir()
    st = open_studio(str(sroot))
    st.save_genres({c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS})

    kroot = sroot / "Kits"
    rec = R2.Record(str(kroot))
    rec.entries = {
        "com.akaipro.mpc.expansion.techno/Techno-Kit-One.xtd":
            {"name": "Techno-Kit-One.xtd", "pack_id": "com.akaipro.mpc.expansion.techno"},
        "com.akaipro.mpc.expansion.techno/Trap-Kit-Two.xtd":
            {"name": "Trap-Kit-Two.xtd", "pack_id": "com.akaipro.mpc.expansion.techno"},
        "com.akaipro.mpc.expansion.techno/Kit-Plain.xtd":
            {"name": "Kit-Plain.xtd", "pack_id": "com.akaipro.mpc.expansion.techno"},
    }
    rec.save()

    card = tmp_path / "card"
    _pack(card / "Expansions" / "Techno", "com.akaipro.mpc.expansion.techno", "Techno")
    monkeypatch.setattr(MN, "places", lambda: [("MPC card", str(card))])

    class Hooks:                                 # what sm/ui/main_window.py builds, on the real Studio
        def add_genres(self, family, subs):
            letter, name = family
            table = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS}
            for code, sub in subs.items():
                table[code] = (name if code[:1] == letter else genres.family_of(code), sub)
            return st.save_genres(table) or []

    seen = {}
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: seen.setdefault("info", a)))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: seen.setdefault("warn", a)))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QDialog, "exec", lambda self: (seen.setdefault("dialog", self), 0)[1])

    w = KitsWindow(str(kroot), hooks=Hooks())
    w.mpc_genres()
    for _ in range(600):
        app.processEvents()
        if "dialog" in seen or "warn" in seen:
            break
    assert "warn" not in seen, seen.get("warn")
    d = seen.get("dialog")
    assert d is not None, "the action never reached the dialog"
    assert "2 words across 2 kits" in d.sub.text(), d.sub.text()
    assert "1 kits carry no genre word" in d.sub.text(), "the Kit- one is counted as having none"

    d._rap()                                     # the button whose hook called a method that did not exist
    assert G.rap_missing(genres.SUBS) == {}
    assert genres.read(st.genres_path)["RT"] == ("Rap", "Trap"), "written to genres.json, not just applied"

    d._save()
    saved = json.load(open(G.path(str(kroot)), encoding="utf-8"))["genres"]
    assert saved == {"Techno": "TM", "Trap": "RT"}
    w.close()
