"""The Sub 37 preset format (1.10): the checksum, the groups, the bit stream, and building from a recipe.

tests/data/sub37_presets.syx is eight presets split out of a real ALL PRESETS backup off Nigel's Sub 37 on
1 December 2026 — six of his own sounds and two untouched Init Presets. Every check here was also run against
all 256 presets of that backup when the map was made: 41,984 readings, every one inside its parameter's range.
"""
from __future__ import annotations

import os

import pytest

from sm.patches.library import sub37 as S
from sm.patches.library.formats import FormatError, S37_BUFFER, S37_PRESET, split_sysex
from sm.patches.library.sub37_params import CHOICES, NRPN, PARAMS

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRESETS = os.path.join(HERE, "data", "sub37_presets.syx")


@pytest.fixture(scope="module")
def presets():
    with open(PRESETS, "rb") as fh:
        msgs = split_sysex(fh.read())
    assert len(msgs) == 8
    return msgs


# ---------------------------------------------------------------- the map itself

def test_the_map_is_the_shape_it_claims():
    assert len(PARAMS) == 164
    assert len(NRPN) == 164
    groups = [k for k, v in PARAMS.items() if v[0] == "group"]
    bits = [k for k, v in PARAMS.items() if v[0] == "bits"]
    assert len(groups) == 73 and len(bits) == 91
    assert sum(1 for k in bits if PARAMS[k][2] == 1) == 49       # plain on/off
    assert sum(1 for k in bits if PARAMS[k][2] > 1) == 42        # short lists and small ranges


def test_no_two_parameters_claim_the_same_bit_or_group():
    seen = {}
    for name, (kind, where, _top) in PARAMS.items():
        places = [("g", where, i) for i in range(3)] if kind == "group" else [("b", b, m) for b, m in where]
        for p in places:
            key = (p[1], p[2]) if p[0] == "b" else (where + p[2],)
            assert key not in seen, f"{name} and {seen.get(key)} share {key}"
            seen[key] = name


def test_a_wide_field_carries_on_in_the_byte_below():
    """ARP CLK DIV runs 0-20, which needs five bits and so cannot fit in one byte: six bits is a byte's lot."""
    kind, where, top = PARAMS["Arp Clk Div"]
    assert (kind, top) == ("bits", 20)
    assert where == ((71, 0x04), (71, 0x08), (71, 0x10), (71, 0x20), (70, 0x01))


def test_the_amplifier_envelope_the_manual_never_names():
    for name in ("A EG Attack", "A EG Decay", "A EG Sustain", "A EG Release", "A EG Delay", "A EG Hold",
                 "A EG Vel Amt", "A EG KB Track"):
        kind, _where, top = PARAMS[name]
        assert (kind, top) == ("group", 16383), name


def test_stepped_parameters_know_their_settings():
    assert CHOICES["Note Priority"] == ("LOW", "HIGH", "LAST")
    assert len(CHOICES["Filter Slope"]) == 4
    for name, choices in CHOICES.items():
        assert len(choices) <= PARAMS[name][2] + 1, name


# ---------------------------------------------------------------- against real presets

def test_checksum_reproduces_every_real_preset(presets):
    for m in presets:
        assert S.checksum_ok(m), S.name_get(S.data_of(m))


def test_every_reading_is_inside_its_own_range(presets):
    for m in presets:
        data = S.data_of(m)
        for name, (_kind, _where, top) in PARAMS.items():
            assert 0 <= S.get(data, name) <= top, f"{name} in {S.name_get(data)}"


def test_writing_every_value_back_changes_nothing(presets):
    """The strongest check there is: read all 164, write all 164, and the bytes must be identical."""
    for m in presets:
        data = bytearray(S.data_of(m))
        before = bytes(data)
        for name in PARAMS:
            S.put(data, name, S.get(data, name))
        assert bytes(data) == before, S.name_get(data)


def test_a_message_rebuilds_byte_for_byte(presets):
    for i, m in enumerate(presets):
        slot = (m[5] << 7) | m[6]
        assert S.message(S.data_of(m), S37_PRESET, slot) == m, i


def test_names_read_and_write(presets):
    data = bytearray(S.data_of(presets[1]))
    assert S.name_get(data) == "BRASH B@SS"
    S.name_set(data, "Tar Pit")
    assert S.name_get(data) == "Tar Pit"
    S.name_set(data, "a name far longer than twenty characters")
    assert len(S.name_get(data)) <= 20


def test_one_parameter_moves_only_its_own_bytes(presets):
    data = bytearray(S.data_of(presets[0]))
    before = bytes(data)
    S.put(data, "Filter Cutoff", 1234)
    assert S.get(data, "Filter Cutoff") == 1234
    moved = {i for i in range(len(data)) if data[i] != before[i]}
    assert moved <= {565, 566, 567}


def test_a_switch_moves_one_bit_and_no_other(presets):
    data = bytearray(S.data_of(presets[0]))
    name = next(k for k, v in PARAMS.items() if v[0] == "bits" and v[2] == 1)
    byte, mask = PARAMS[name][1][0]
    before = bytes(data)
    S.put(data, name, 1 - S.get(data, name))
    assert [i for i in range(len(data)) if data[i] != before[i]] == [byte]
    assert (data[byte] ^ before[byte]) == mask


# ---------------------------------------------------------------- audition and storing

def test_a_stored_preset_becomes_a_buffer_one_without_touching_the_checksum(presets):
    m = presets[0]
    buf = S.as_buffer(m)
    assert buf[3] == S37_BUFFER and len(buf) == len(m)
    assert S.checksum_ok(buf)
    assert S.data_of(buf) == S.data_of(m)


def test_storing_puts_the_slot_in_the_message(presets):
    m = S.as_stored(presets[0], 255)
    assert m[3] == S37_PRESET and (m[5] << 7 | m[6]) == 255
    assert S.checksum_ok(m)


# ---------------------------------------------------------------- the recipe

def recipe(**over):
    d = {"format": "studio-manager-patch", "schema": 1, "id": "BS219", "name": "Tar Pit", "synth": "sub37",
         "type": "bass", "values": {"Filter Cutoff": 4200, "Filter Resonance": 2600,
                                    "A EG Attack": 0, "A EG Decay": 2600, "Note Priority": "LAST"}}
    d.update(over)
    return S.Recipe(d)


def test_a_recipe_builds_what_it_asks_for():
    data, left = recipe().build()
    assert left == []
    assert S.get(data, "Filter Cutoff") == 4200
    assert S.get(data, "Filter Resonance") == 2600
    assert S.get(data, "A EG Decay") == 2600
    assert S.get(data, "Note Priority") == 2                 # "LAST"
    assert S.name_get(data) == "Tar Pit"


def test_what_a_recipe_does_not_set_is_left_at_the_init_preset():
    data, _ = recipe().build()
    init = S.init_data()
    untouched = [k for k in PARAMS if k not in recipe().values]
    for name in untouched:
        assert S.get(data, name) == S.get(init, name), name


def test_a_built_preset_is_a_whole_valid_message():
    msg, left = recipe().preset(slot=255)
    assert len(msg) == 756 and msg[3] == S37_PRESET and left == []
    assert S.checksum_ok(msg)
    assert (msg[5] << 7 | msg[6]) == 255


def test_a_name_the_map_does_not_have_is_named_not_guessed_at():
    r = recipe(values={"Filter Cutoff": 100, "Wobble Depth": 7})
    assert r.unknown() == ["Wobble Depth"]
    assert any("Wobble Depth" in b for b in r.check())
    with pytest.raises(FormatError):
        r.build()


def test_a_value_out_of_range_is_refused():
    assert any("Filter Slope" in b for b in recipe(values={"Filter Slope": 9}).check())
    assert any("goes from 0 to" in b for b in recipe(values={"Filter Cutoff": 99999}).check())


def test_a_setting_can_be_given_by_its_name_or_its_number():
    a, _ = recipe(values={"Note Priority": "HIGH"}).build()
    b, _ = recipe(values={"Note Priority": 1}).build()
    assert S.get(a, "Note Priority") == S.get(b, "Note Priority") == 1
    assert any("no setting called" in x for x in recipe(values={"Note Priority": "SIDEWAYS"}).check())


def test_a_recipe_for_another_synth_is_refused():
    assert any("Sub 37" in b for b in recipe(synth="take5").check())


def test_a_preset_read_off_the_synth_can_be_written_out_as_a_recipe(presets):
    d = S.recipe_from(presets[1], rid="BS220", ptype="bass")
    assert d["name"] == "BRASH B@SS" and len(d["values"]) == 164
    rebuilt, left = S.Recipe(d).build(base=S.data_of(presets[1]))
    assert left == []
    was = S.data_of(presets[1])
    # every parameter is back where it started, and so is the name it reads as. The padding after the name is
    # not: a name is written out to its full twenty characters, and the synth's own padding may differ.
    for name in PARAMS:
        assert S.get(rebuilt, name) == S.get(was, name), name
    assert S.name_get(rebuilt) == S.name_get(was)
    nm = range(S.NAME_AT, S.NAME_AT + 3 * 10)
    assert [i for i in range(len(was)) if rebuilt[i] != was[i] and i not in nm] == []
