"""Akai's genre words mapped onto Nigel's genres (1.34).

The numbers in these tests are from his real card on 9 December 2026: 454 kits in the record, 372 carrying a
genre word, 82 without, 28 distinct words once near-duplicates fold together.
"""
from __future__ import annotations

import re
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
    assert G.DEFAULTS["techno"] == "TL"
    G.save(root, {"techno": "TN"}, {"techno": "Techno"})
    assert G.table_for(root)["techno"] == "TN"
    assert G.table_for(root)["trap"] == "RT", "and everything the file does not mention still comes from them"


def test_acoustic_is_kit_acoustic():
    """Settled with Nigel on 9 Dec 2026 with the counts in front of him. 25 of the 32 carry a second word
    (Funk 9, Pop 5, Hip Hop 3, Smooth Jazz 3, Latin 2, Drum And Bass, Metal, Rock) that would have needed six
    more codes for 13 kits; he chose one genre for all of them instead — *for the Acoustic side, Kit
    Acoustic*."""
    assert G.DEFAULTS["acoustic"] == "KA"


def test_the_agreed_mapping_is_what_ships():
    """Nigel's own decisions, 9 Dec 2026, against his own genre list. Frozen because a changed default
    silently re-files kits — and after the mint it would re-file their IDs."""
    assert G.DEFAULTS == {
        "techno": "TL", "progtechno": "TP", "prog techno": "TP",
        "house": "HT", "techhouse": "HT", "deephouse": "HD", "afrohouse": "HA", "basshouse": "HB",
        "classichouse": "HC", "futurehouse": "HF", "lofihouse": "HL", "garage": "HG",
        "boombap": "RB", "trap": "RT", "hiphop": "RH", "rnb": "RR", "drill": "RD", "jersey": "RJ",
        "phonk": "RP", "neosoul": "RN", "hyphy": "RY", "lofi": "RL",
        "disco": "DD", "latin": "LL", "funk": "FC", "80s": "YE", "90s": "YN",
        "acoustic": "KA",
    }


def test_multi_is_a_type_word_not_a_genre():
    """`Multi-F9 Neptune Kick` reached Nigel as a genre to decide. `Multi` is Akai's program TYPE, and
    `mpcnorm.Pack.genre_of` had always known that — the two lists simply disagreed."""
    from sm.kits.library import mpcnorm as N
    assert set(N.TYPE_WORDS) <= set(G.TYPE_WORDS), "one list, not two answers to the same question"
    assert G.word_of("Multi-F9 Neptune Kick.xpm") == ""
    assert G.word_of("Kit-SFM 808 Classy 124.xtd") == ""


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
    assert none == {"com.akaipro.b": 1}, "the wordless are counted BY PACK — the pack is all they have"
    assert spelled["techno"] == "Techno-Kit-One.xtd".split("-")[0]


def test_the_survey_uses_each_packs_declared_separator():
    programs = {"com.akaipro.a/Techno_Kit_One.xtd": {"name": "Techno_Kit_One.xtd"}}
    assert G.survey(programs, {"com.akaipro.a": "_"})[0] == {"techno": 1}
    assert G.survey(programs, {"com.akaipro.a": "-"})[2] == {"com.akaipro.a": 1}, \
        "the wrong separator reads as no word"


def test_undecided_is_biggest_first():
    counts = {"a": 2, "b": 30, "c": 7}
    assert G.undecided(counts, {"a": "TM"}) == ["b", "c"]


# ---------------------------------------------------------------- the genres the mapping needs
def test_the_codes_are_frozen():
    """Every one of these locks the moment an ID uses it — `RBMP001` goes into a file name on the card. All
    were agreed with Nigel before anything was minted, which is the only reason they can be frozen here."""
    assert G.NEEDED == {
        "RB": ("Rap", "Boom Bap"), "RT": ("Rap", "Trap"), "RH": ("Rap", "Hip Hop"), "RR": ("Rap", "RnB"),
        "RD": ("Rap", "Drill"), "RJ": ("Rap", "Jersey"), "RP": ("Rap", "Phonk"), "RN": ("Rap", "Neo Soul"),
        "RY": ("Rap", "Hyphy"),
        "TL": ("Techno", "Classic"),
        "YE": ("Year", "80s"), "YN": ("Year", "90s"),
        "KE": ("Kit", "Electronic"), "KA": ("Kit", "Acoustic"),
    }
    for code in G.NEEDED:
        assert re.fullmatch(r"[A-Z]{2}", code), f"{code} is not a genre code"


def test_a_genre_code_is_two_capital_letters():
    """Nigel asked for `YR80`, then `Y8`. Neither is a code: about a dozen regexes across every section read
    song, pattern and kit IDs as `[A-Z]{2}` + digits, so `Y804` would be unparseable to all of them. YE and
    YN group the same kits and leave ID handling alone."""
    assert genres.CODE_RX.pattern == r"^[A-Z]{2}$"
    for bad in ("YR80", "Y8", "Y", "y8"):
        assert not genres.CODE_RX.match(bad)


def test_missing_genres_until_they_are_in_the_list():
    assert len(G.missing_genres(genres.SUBS)) == len(G.NEEDED)
    genres.apply({**{c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS},
                  **G.NEEDED})
    assert G.missing_genres(genres.SUBS) == {}
    assert genres.FAMILIES["R"] == "Rap" and genres.FAMILIES["Y"] == "Year"
    assert genres.sub_of("TL") == "Classic"


def test_every_default_names_a_genre_once_they_are_added():
    """A default pointing at a code that does not exist would put a kit in a genre the app cannot show. The
    ones Nigel added himself (TP, HD, HA, HB, HC, HF, HL, HG, RL, DD, LL, FC) are not in NEEDED, so this also
    says plainly which codes the mapping expects HIM to have."""
    genres.apply({**{c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS},
                  **G.NEEDED,
                  **{"HT": ("House", "Tech"),      # Nigel's too: House is in no built-in list at all
                     "TP": ("Techno", "Progressive"), "HD": ("House", "Deep"), "HA": ("House", "Afro"),
                     "HB": ("House", "Bass"), "HC": ("House", "Classic"), "HF": ("House", "Future"),
                     "HL": ("House", "LoFi"), "HG": ("House", "Garage"), "RL": ("Rap", "LoFi"),
                     "DD": ("Dance", "Disco"), "LL": ("Latin", "Classic"), "FC": ("Funk", "Classic")}})
    for word, code in G.DEFAULTS.items():
        assert code in genres.SUBS, f"{word} -> {code} is not a genre"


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
    assert "add_genres" in inspect.getsource(U.MpcGenresMixin._add_missing_genres)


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
    learn 20 answers, on the UI thread.

    Asserted by running it with the program reader wired to explode, which is the only way to prove nothing
    is opened — the 1.34.3 rule. It used to read the source for `pack_at`, and that broke in 1.41.1 when the
    walk moved into `mpcnorm.find_packs` without the behaviour changing at all."""
    import pytest as _pytest
    from sm.kits.library import mpcnorm as _N
    from sm.kits.ui import mpcgenres_ui as U

    boom = tmp_path / "boom"
    _pack(boom / "Expansions" / "Techno", "com.akaipro.mpc.expansion.techno", "Techno")
    (boom / "Expansions" / "Techno" / "Techno-Kit-0.xtd").write_bytes(b"not a program")
    opened = []
    real_pads = _N.pads_of
    try:
        _N.pads_of = lambda path: (_ for _ in ()).throw(AssertionError("seps_for opened " + path))
        assert U.seps_for([("MPC card", str(boom))]) == {"com.akaipro.mpc.expansion.techno": "-"}
    finally:
        _N.pads_of = real_pads
    assert opened == []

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


def test_adding_the_missing_genres_really_adds_them(tmp_path):
    """The whole path the button runs, against a real Studio: the genres in, genres.json out, and the list
    in force everywhere. Nothing in 1.34 or 1.34.2 executed this — both tests read source text."""
    from tests.conftest import make_studio
    from sm.studio import open_studio
    root = make_studio(str(tmp_path / "Studio"), seed=False)
    st = open_studio(root)

    table = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS}
    table.update(G.NEEDED)
    problems = st.save_genres(table)
    assert problems == [], problems

    assert G.missing_genres(genres.SUBS) == {}, "every one is in the list in force"
    assert genres.FAMILIES["R"] == "Rap" and genres.FAMILIES["Y"] == "Year"
    on_disk = genres.read(st.genres_path)
    assert on_disk["RB"] == ("Rap", "Boom Bap"), "and written to genres.json, not only applied in memory"
    assert on_disk["YE"] == ("Year", "80s") and on_disk["TL"] == ("Techno", "Classic")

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
        def add_genres(self, items):
            table = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS}
            table.update(items)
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
    assert "2 words" in d.sub.text() and "1 pack with no word" in d.sub.text(), d.sub.text()
    assert "3 kits in all" in d.sub.text(), "the Kit- one is a pack row, not dropped"

    d._add_genres()                              # the button whose hook called a method that did not exist
    assert G.missing_genres(genres.SUBS) == {}
    assert genres.read(st.genres_path)["RT"] == ("Rap", "Trap"), "written to genres.json, not just applied"
    assert genres.read(st.genres_path)["TL"] == ("Techno", "Classic")

    # the pack row, the thing 1.35 exists for: a kit with no genre word of its own
    packrow = next(b for (kind, _k), b in d.boxes.items() if kind == "Pack")
    packrow.setCurrentIndex(next(i for i in range(packrow.count()) if packrow.itemData(i) == "KE"))

    d._save()
    body = json.load(open(G.path(str(kroot)), encoding="utf-8"))
    assert body["genres"] == {"Techno": "TL", "Trap": "RT"}
    assert body["packs"] == {"com.akaipro.mpc.expansion.techno": "KE"}

    words = G.table_for(str(kroot), genres.SUBS)
    packs = G.packs_table_for(str(kroot), genres.SUBS)
    assert G.code_for_kit("Techno-Kit-One.xtd", "com.akaipro.mpc.expansion.techno", words, packs) == "TL"
    assert G.code_for_kit("Kit-Plain.xtd", "com.akaipro.mpc.expansion.techno", words, packs) == "KE", \
        "word first, pack second — one pack can hold both kinds"
    w.close()


# ---------------------------------------------------------------- the pack fallback (1.35)
def test_word_first_then_pack_then_nothing():
    """82 of Nigel's kits are Sample From Mars' Classic Drum Machines, named by MACHINE — `Kit-SFM 808
    Classy 124` — so the word is a type word and the pack is all that is left. MPC Factory Kits holds both
    kinds, which is why the order matters rather than being a tidy preference."""
    words, packs = {"techno": "TL"}, {"com.akaipro.a": "KE"}
    assert G.code_for_kit("Techno-Kit-One.xtd", "com.akaipro.a", words, packs) == "TL"
    assert G.code_for_kit("Kit-SFM 808 Classy 124.xtd", "com.akaipro.a", words, packs) == "KE"
    assert G.code_for_kit("Kit-SFM 808 Classy 124.xtd", "com.akaipro.b", words, packs) is None
    assert G.code_for_kit("House-Kit-Two.xtd", "com.akaipro.a", words, packs) is None, \
        "a word the mapping has not got is undecided, NOT the pack's answer"


def test_a_pack_decided_to_have_no_genre_stays_decided(tmp_path):
    """Same three states as a word, and for the same reason: so it is never asked about twice."""
    root = str(tmp_path / "Kits")
    G.save(root, {}, {}, packs={"com.akaipro.a": G.NONE})
    back = G.read_packs(root)
    assert back == {"com.akaipro.a": G.NONE}
    assert G.code_for_kit("Kit-X.xtd", "com.akaipro.a", {}, back) == G.NONE
    assert G.code_for_kit("Kit-X.xtd", "com.akaipro.b", {}, back) is None


def test_the_pack_defaults_are_nigels_two(tmp_path):
    """Classic Drum Machines and the eleven of its kits that also sit in MPC Factory Kits. Both are the same
    SFM files, and both are Kit Electronic."""
    assert G.DEFAULT_PACKS == {"com.akaipro.mpc.expansion.classicdrummachines": "KE",
                               "com.akaipro.mpc.expansion.mpcfactorykits": "KE"}
    root = str(tmp_path / "Kits")
    assert G.packs_table_for(root) == G.DEFAULT_PACKS
    assert G.packs_table_for(root, {}) == {}, "a code this install lacks reads as undecided, as for a word"
    G.save(root, {}, {}, packs={"com.akaipro.mpc.expansion.classicdrummachines": "KA"})
    assert G.packs_table_for(root)["com.akaipro.mpc.expansion.classicdrummachines"] == "KA", "the file wins"


def test_saving_without_packs_keeps_the_ones_on_disk(tmp_path):
    """`packs=None` means "nothing to say about packs", not "forget them". Wiping the section would lose the
    mapping for the 82 kits that have no genre word — the one group a kit's name cannot recover."""
    root = str(tmp_path / "Kits")
    G.save(root, {"techno": "TL"}, {}, packs={"com.akaipro.a": "KE"})
    G.save(root, {"techno": "TN"}, {})
    assert G.read_packs(root) == {"com.akaipro.a": "KE"}, "kept"
    assert G.read(root) == {"techno": "TN"}
    G.save(root, {"techno": "TN"}, {}, packs={})
    assert G.read_packs(root) == {}, "and {} clears it deliberately"
