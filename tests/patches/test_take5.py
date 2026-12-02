"""The Take 5's program format, its parameter map, the safe write path and Randomize (1.18).

The map came from a bench sweep and was cross-checked against 384 factory programs (spec 23.3), so what these
tests guard is that the code agrees with the map and that nothing can quietly lose a parameter: the two message
lengths Sequential publishes, every parameter reading back what was written without touching its neighbours, the
three non-adjacent pairs, the five that are excluded staying unwritten, and a write never going ahead without a
backup.
"""
from __future__ import annotations

import pytest

from sm.patches.drivers.take5 import program_to
from sm.patches.library import take5 as T
from sm.patches.library import take5random as R
from sm.patches.library import take5send as W
from sm.patches.library.formats import T5_EDIT, T5_ID, T5_PROGRAM, FormatError, unpack_ms
from sm.patches.library.take5_params import EXCLUDED, GROUPS, PARAMS


# ---------------------------------------------------------------- the bytes
def test_message_lengths_are_what_sequential_publishes():
    """4,693 for an edit buffer and 4,695 for a program. Both only come out right because the last packed group
    is padded to seven rather than cut short — the manual calls the mismatch an inconsistency (spec 23.2)."""
    data = T.init_data()
    assert len(T.message(data, T5_EDIT)) == 4693
    assert len(T.message(data, T5_PROGRAM, 16, 15)) == 4695


def test_a_program_message_carries_its_own_slot():
    """The difference from the Sub 37: the app writes where it was told, not wherever the synth is sitting."""
    m = T.message(T.init_data(), T5_PROGRAM, 16, 15)
    assert m[:4] == T5_ID + bytes([T5_PROGRAM])
    assert (m[4], m[5]) == (15, 14)                      # banks and slots count from 1 in the app, 0 on the wire


def test_a_program_survives_the_round_trip():
    data = bytearray(T.init_data())
    data[1000] = 0xFF                                    # a byte with its top bit set, which is what packing is for
    assert T.data_of(T.message(data, T5_EDIT)) == bytes(data)
    assert T.data_of(T.message(data, T5_PROGRAM, 1, 1)) == bytes(data)


def test_unpacking_a_short_message_is_refused_rather_than_guessed():
    with pytest.raises(FormatError):
        T.data_of(T5_ID + bytes([T5_EDIT]) + b"\x00" * 80 + b"\xF7")


def test_the_init_program_is_basic_program():
    data = T.init_data()
    assert len(data) == T.DATA_LEN
    assert T.name_get(data) == "Basic Program"


def test_the_name_is_twenty_characters_at_195():
    data = T.init_data()
    T.name_set(data, "A very long name indeed that will not fit")
    assert len(T.name_get(data)) <= 20
    T.name_set(data, "Glass Veil")
    assert T.name_get(data) == "Glass Veil"
    assert T.data_of(T.message(data, T5_EDIT))[195:215].rstrip() == b"Glass Veil"


# ---------------------------------------------------------------- the map
def test_every_parameter_reads_back_what_was_written():
    for name, (_kind, _where, lo, hi) in PARAMS.items():
        for v in {lo, hi, (lo + hi) // 2}:
            data = T.init_data()
            T.put(data, name, v)
            assert T.get(data, name) == v, f"{name} at {v}"


def test_no_parameter_touches_a_byte_outside_its_own():
    """A wrong offset would show up here as one parameter moving another's byte."""
    for name, (kind, where, _lo, hi) in PARAMS.items():
        a, b = T.init_data(), T.init_data()
        T.put(b, name, hi)
        moved = {i for i in range(T.DATA_LEN) if a[i] != b[i]}
        own = {where} if kind == "byte" else (set(where) if kind == "pair" else {where[0]})
        assert moved <= own, f"{name} also moved {sorted(moved - own)}"


def test_no_byte_is_claimed_by_two_parameters():
    owner = {}
    for name, (kind, where, _lo, _hi) in PARAMS.items():
        for byte in ([where] if kind == "byte" else (list(where) if kind == "pair" else [where[0]])):
            assert byte not in owner, f"byte {byte} is claimed by both {owner.get(byte)} and {name}"
            owner[byte] = name


def test_nothing_is_mapped_inside_the_name():
    inside = [n for n, (kind, where, _l, _h) in PARAMS.items()
              for b in ([where] if kind == "byte" else (list(where) if kind == "pair" else [where[0]]))
              if 195 <= b < 215]
    assert inside == []


def test_the_oscillator_pairs_are_not_adjacent():
    """Settled against the 384 factory programs: that order gives 0-1400 in all of them (spec 23.3)."""
    assert PARAMS["Osc1FreqFine"][:2] == ("pair", (2, 4))
    assert PARAMS["Osc2FreqFine"][:2] == ("pair", (3, 5))
    data = T.init_data()
    T.put(data, "Osc1FreqFine", 1400)
    T.put(data, "Osc2FreqFine", 700)
    assert (data[2], data[4]) == (1400 & 0xFF, 1400 >> 8)
    assert T.get(data, "Osc1FreqFine") == 1400 and T.get(data, "Osc2FreqFine") == 700


def test_the_ranges_are_what_the_synth_stores_not_what_the_manual_says():
    """Checked against 384 factory programs; these four are the ones worth naming (spec 23.3)."""
    assert PARAMS["Env1Amt"][3] == 254                   # bipolar about 127
    assert PARAMS["Env2Amt"][3] == 127                   # unipolar: the amplifier envelope
    assert PARAMS["FilterResonance"][3] == 255           # an 8-bit store behind a 7-bit parameter number
    assert PARAMS["FXSelect"][3] == 12                   # more effects than the published 0-8
    assert PARAMS["GlideMode"][3] == 3                   # the byte only ever reaches 3


def test_the_mod_matrix_slots_all_share_one_range():
    for suffix in ("Source", "Amt", "Dest"):
        tops = {PARAMS[f"Mod{i}{suffix}"][3] for i in range(1, 17)}
        assert len(tops) == 1, f"Mod*{suffix} ranges differ: {tops}"


def test_the_page_groups_cover_every_mapped_parameter():
    seen = [n for _g, names in GROUPS for n in names]
    assert sorted(seen) == sorted(PARAMS), "a parameter the page would never show"
    assert len(seen) == len(set(seen)), "a parameter in two groups"


def test_clamping_holds_a_value_inside_what_is_stored():
    data = T.init_data()
    T.put(data, "FXSelect", 99)
    assert T.get(data, "FXSelect") == 12
    T.put(data, "Env2Amt", 255)
    assert T.get(data, "Env2Amt") == 127


# ---------------------------------------------------------------- recipes
def _recipe(**values):
    return T.Recipe({"id": "PD092", "name": "Glass Veil", "synth": "take5", "type": "pad", "values": values})


def test_a_recipe_builds_and_names_the_program():
    data, left = _recipe(FilterFreq=800, Env2Rel=90).build()
    assert left == []
    assert T.name_get(data) == "Glass Veil"
    assert T.get(data, "FilterFreq") == 800 and T.get(data, "Env2Rel") == 90


def test_a_recipe_for_another_synth_is_refused():
    r = T.Recipe({"name": "x", "synth": "sub37", "values": {}})
    assert any("Take 5" in m for m in r.check())


def test_a_value_out_of_range_is_named_not_clamped_at_check_time():
    r = _recipe(Env2Amt=200)                             # stored range is 0-127
    assert any("Env2Amt" in m and "0 to 127" in m for m in r.check())


def test_an_unknown_parameter_is_named():
    r = _recipe(NotAParameter=1)
    assert r.unknown() == ["NotAParameter"]
    assert any("NotAParameter" in m for m in r.check())


def test_an_excluded_parameter_is_listed_rather_than_written():
    """The five the bench test could not establish are never written (spec 23.3)."""
    name = sorted(EXCLUDED)[0]
    r = _recipe(**{name: 1, "FilterFreq": 700})
    assert r.check() == [], "an excluded parameter must not stop the build"
    assert r.excluded() == [name]
    data, left = r.build()
    assert left == [name]
    assert T.get(data, "FilterFreq") == 700


def test_switches_may_be_written_as_words():
    for given, want in (("on", 1), ("off", 0), (True, 1), (False, 0), (1, 1)):
        data, _ = _recipe(GlideOnOff=given).build()
        assert T.get(data, "GlideOnOff") == want, given


def test_a_program_read_off_the_synth_becomes_a_recipe_again():
    msg = T.message(T.init_data(), T5_EDIT)
    d = T.recipe_from(msg, rid="PD001", ptype="pad")
    again, left = T.Recipe(d).build()
    assert left == []
    assert bytes(again) == bytes(T.init_data()), "round trip through a recipe changed the program"


# ---------------------------------------------------------------- slots
def test_slot_labels_and_numbers_agree():
    assert T.slot_label(16, 15) == "U16-15"
    assert T.slot_number("U16-15") == (16, 15)
    assert T.slot_number("16-15") == (16, 15)
    for bad in ("U17-01", "U16-17", "U0-01", "nonsense"):
        with pytest.raises(ValueError):
            T.slot_number(bad)


def test_the_program_a_deluge_clip_sends():
    """Proven on the synth 27 Nov 2026: U16-15 is Sub 15, Pgm 14."""
    assert T.program_number(16, 15) == (15, 14)


def test_free_slot_counts_down_and_never_offers_the_init_slot():
    assert W.free_slot([]) == (16, 15)
    assert W.free_slot([(16, 15)]) == (16, 14)
    taken = [(b, s) for b in range(1, 17) for s in range(1, 17) if (b, s) != (16, 16)]
    assert W.free_slot(taken) is None, "U16-16 holds Basic Program and is never handed out"


# ---------------------------------------------------------------- the write path
class FakeTake5:
    """Answers like the synth for the one thing the write path needs: read a slot, take a program, read it back."""

    def __init__(self, blank=True, deaf=False, ignores=False):
        self.slots = {}
        self.sent = []
        self.deaf, self.ignores = deaf, ignores
        if blank:
            for b in range(1, 17):
                for s in range(1, 17):
                    data = bytearray(T.init_data())
                    T.name_set(data, f"Sound {b}-{s}")
                    self.slots[(b, s)] = T.message(data, T5_PROGRAM, b, s)

    def read_program(self, bank, prog, timeout=2.0):
        return None if self.deaf else self.slots.get((int(bank), int(prog)))

    def send(self, msg):
        self.sent.append(bytes(msg))
        if msg[3] == T5_PROGRAM and not self.ignores:
            self.slots[(msg[4] + 1, msg[5] + 1)] = bytes(msg)


def test_read_slot_names_what_is_there():
    assert W.read_slot(FakeTake5(), 16, 15)["name"] == "Sound 16-15"


def test_nothing_is_written_to_a_slot_that_cannot_be_read_first():
    dev = FakeTake5(deaf=True)
    with pytest.raises(W.Take5Error):
        W.send_program(dev, 16, 15, T.message(T.init_data(), T5_EDIT))
    assert dev.sent == [], "a program was sent without a backup"


def test_the_init_slot_is_never_written_over():
    dev = FakeTake5()
    with pytest.raises(W.Take5Error):
        W.send_program(dev, 16, 16, T.message(T.init_data(), T5_EDIT))
    assert dev.sent == []


def test_a_write_keeps_a_backup_and_reads_back_byte_for_byte():
    dev = FakeTake5()
    data = bytearray(T.init_data())
    T.name_set(data, "Glass Veil")
    res = W.send_program(dev, 16, 15, T.message(data, T5_EDIT))
    assert res["ok"] and res["differ"] == 0
    assert T.name_get(T.data_of(res["backup"])) == "Sound 16-15"
    assert T.name_get(T.data_of(dev.slots[(16, 15)])) == "Glass Veil"


def test_put_back_restores_what_was_there():
    dev = FakeTake5()
    data = bytearray(T.init_data())
    T.name_set(data, "Glass Veil")
    res = W.send_program(dev, 16, 15, T.message(data, T5_EDIT))
    W.put_back(dev, 16, 15, res["backup"])
    assert T.name_get(T.data_of(dev.slots[(16, 15)])) == "Sound 16-15"


def test_a_synth_that_ignores_the_send_is_reported_as_such():
    dev = FakeTake5(ignores=True)
    res = W.send_program(dev, 16, 15, T.message(T.init_data(), T5_EDIT))
    assert not res["ok"] and "ignored it" in res["note"]


def test_audition_touches_no_slot():
    dev = FakeTake5()
    W.audition(dev, T.message(T.init_data(), T5_PROGRAM, 16, 15))
    assert len(dev.sent) == 1 and dev.sent[0][3] == T5_EDIT
    assert T.name_get(T.data_of(dev.slots[(16, 15)])) == "Sound 16-15"


def test_build_and_send_names_what_it_left():
    dev = FakeTake5()
    name = sorted(EXCLUDED)[0]
    res = W.build_and_send(dev, _recipe(**{name: 1, "FilterFreq": 700}), 16, 15)
    assert res["ok"] and res["left"] == [name] and name in res["note"]


def test_check_stored_reads_the_slot_by_number():
    dev = FakeTake5()
    data = bytearray(T.init_data())
    T.name_set(data, "Glass Veil")
    res = W.send_program(dev, 16, 15, T.message(data, T5_EDIT))
    assert W.check_stored(dev, 16, 15, res["sent"])["ok"]


# ---------------------------------------------------------------- Randomize
def test_every_roll_builds():
    for seed in range(60):
        rec = R.recipe("any", wild=R.WILD_MAX, seed=seed)
        assert rec.check() == [], (seed, rec.check())
        data, left = rec.build()
        assert left == []


def test_a_roll_is_never_silent():
    """A randomizer that gives you nothing half the time is of no use (spec 20.8)."""
    for seed in range(60):
        data, _ = R.recipe("any", wild=R.WILD_MAX, seed=seed).build()
        levels = sum(T.get(data, n) for n in ("Osc1Level", "Osc2Level", "Osc1SubLevel", "NoiseLevel"))
        assert levels > 0, seed
        assert T.get(data, "ProgramVolume") > 0, seed
        assert T.get(data, "FilterFreq") >= 0.1 * PARAMS["FilterFreq"][3], seed
        assert T.get(data, "Env2Dec") + T.get(data, "Env2Sus") > 0, seed


def test_a_roll_never_sets_an_excluded_parameter():
    for seed in range(60):
        assert not (set(R.recipe("any", R.WILD_MAX, seed).values) & set(EXCLUDED))


def test_holding_a_part_still_leaves_it_alone():
    rolled = R.recipe("pad", 5, seed=11).values
    held = R.recipe("pad", 5, seed=11, keep=("filter", "effects")).values
    assert "FilterFreq" in rolled and "FilterFreq" not in held
    assert "ReverbMix" in rolled and "ReverbMix" not in held
    assert "Env2Dec" in held, "holding the filter must not hold the envelopes too"


def test_the_same_seed_gives_the_same_program():
    a, _ = R.recipe("bass", 3, seed=5).build()
    b, _ = R.recipe("bass", 3, seed=5).build()
    assert bytes(a) == bytes(b)


def test_each_kind_aims_somewhere_of_its_own():
    cut = {k: R.values(k, wild=1, seed=3)[0]["FilterFreq"] for k in R.KINDS if k != "any"}
    assert cut["bass"] < cut["lead"], "a bass should sit darker than a lead"
    assert R.values("pluck", 1, 3)[0]["Env2Sus"] < R.values("drone", 1, 3)[0]["Env2Sus"]


# ---------------------------------------------------------------- the request
def test_the_request_names_the_take_5_and_the_five_it_must_not_set():
    from sm.patches.library import patchrequest as PR
    assert "take5" in PR.SYNTHS
    out = PR.build({"synth": "take5", "type": "Pad", "pid": "PD092", "bank": 16, "t5slot": 15})
    assert "Take 5" in out and "U16-15" in out and "PD092" in out
    for n in EXCLUDED:
        assert n in out, f"the request should tell Claude not to set {n}"
    assert ".take5_prog" in PR.where({"synth": "take5"})


# ---------------------------------------------------------------- 1.18.1: a synth that answers slowly
def test_a_slow_synth_is_asked_again_before_giving_up():
    """Nigel, 2 Dec 2026: the Sub 37 "is just a bit slow and needs more time". One short attempt read that as
    not connected."""
    from sm.patches.midi.hub import ask
    calls = []

    class Slow:
        key = "sub37"

        def request(self, msg, test, timeout=2.0):
            calls.append(timeout)
            return b"reply" if len(calls) > 1 else None        # answers on the second, longer, attempt

    assert ask(Slow(), b"\xF0\x7E\x7F\x06\x01\xF7", lambda m: True) == b"reply"
    assert len(calls) == 2 and calls[1] > calls[0], "the second attempt must wait longer"


def test_a_synth_that_never_answers_still_gives_up():
    from sm.patches.midi.hub import ask

    class Deaf:
        key = "take5"

        def request(self, msg, test, timeout=2.0):
            return None

    assert ask(Deaf(), b"\xF0", lambda m: True, timeouts=(0.01, 0.01)) is None
