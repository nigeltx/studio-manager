"""1.6: a kit written from its recipe. The test that matters is that the app's bytes match the kit Nigel actually
built on the Syntakt — these two dumps are his, read on 30 Nov 2026."""
import os

import pytest

from sm.patches.library import kits as K
from sm.patches.library import recipe as R

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A01 = open(os.path.join(HERE, "data", "syntakt_a01_kit.syx"), "rb").read()
A05 = open(os.path.join(HERE, "data", "syntakt_a05_kit.syx"), "rb").read()
PATTERN = open(os.path.join(HERE, "data", "syntakt_pattern_68.syx"), "rb").read()


def kit_of(tmp_path, slot):
    root = str(tmp_path / "Patches")
    K.seed(root)
    return next(k for k in K.scan(root) if k.slot == slot)


def test_the_machine_table_is_the_one_the_syntakt_gave():
    assert len(R.MACHINES) == 45
    assert R.CODE["BD MODERN"] == 0 and R.CODE["PC CARBON"] == 3 and R.CODE["SY CHORD"] == 5
    assert R.CODE["SY BITS"] == 37 and R.CODE["SP TWINSHOT"] == 44


def test_a_value_is_itself_and_a_bipolar_one_is_centred():
    assert R.place("PC CARBON", "DEC") == (78, 0)
    assert R.place("PC CARBON", "TUNE") == (64, 64)
    assert R.place("CY ALLOY", "REV") == (118, 0)            # from SHARED, not the machine's own
    assert R.place("SY CHORD", "FREQ") == (84, 0)            # a machine with no map still gets the shared bytes
    assert R.place("SY CHORD", "WAV") is None


def test_write_sound_puts_the_numbers_where_the_syntakt_keeps_them():
    b = bytearray(263)
    missed = R.write_sound(b, "PC Carbon", {"TUNE": -5, "DEC": 55, "REV": 30, "WOBBLE": 1})
    assert b[R.MACHINE_BYTE] == 3
    assert b[64] == 59 and b[78] == 55 and b[118] == 30
    assert missed == ["WOBBLE"]
    with pytest.raises(K.KitReadError):
        R.write_sound(bytearray(263), "NO SUCH MACHINE", {})


@pytest.mark.parametrize("slot, dump", [("A01", A01), ("A05", A05)])
def test_the_recipe_rebuilds_the_kit_nigel_built(tmp_path, slot, dump):
    """Write A01's recipe into a pattern, and every byte it writes must equal the kit on his Syntakt."""
    kit = kit_of(tmp_path, slot)
    out, notes = R.build(K.unpack7(PATTERN[10:-5]), kit)
    built = K.kit_payload(K.rebuild(PATTERN, out, K.SEND_ID))
    real = K.unpack7(dump[10:-5])[:K.KIT_LEN]
    wrong = []
    for t in kit.tracks:
        at = K.KIT_BEFORE_MARK + K.SOUND_LEN * (t["track"] - 1)
        assert built[at + R.MACHINE_BYTE] == real[at + R.MACHINE_BYTE], f"{slot} track {t['track']} machine"
        for name, v in (t["values"] or {}).items():
            p = R.place(t["machine"], name)
            if p and isinstance(v, (int, float)):
                if built[at + p[0]] != real[at + p[0]]:
                    wrong.append(f"{slot} t{t['track']} {t['machine']} {name}: "
                                 f"wrote {built[at + p[0]]}, his Syntakt has {real[at + p[0]]}")
    assert not wrong, "\n".join(wrong)


def test_build_leaves_the_trigs_and_the_name_alone(tmp_path):
    before = K.unpack7(PATTERN[10:-5])
    out, _ = R.build(before, kit_of(tmp_path, "A01"))
    at = K.kit_at(before)
    assert out[:at] == before[:at]                           # the trigs, the pattern name and its settings
    assert out[at + K.KIT_LEN:] == before[at + K.KIT_LEN:]


def test_build_refuses_a_pattern_of_another_size(tmp_path):
    with pytest.raises(K.KitReadError):
        R.build(K.unpack7(PATTERN[10:-5])[:-1], kit_of(tmp_path, "A01"))


def test_send_recipe_goes_through_the_one_safe_path(tmp_path, monkeypatch):
    from tests.patches.test_kits import SendFake, REAL_PATTERN
    monkeypatch.setattr(K.time, "sleep", lambda s: None)
    kit = kit_of(tmp_path, "A01")
    dev = SendFake(held=REAL_PATTERN)
    r = R.send_recipe(dev, 14, kit, name="PSYDUB")
    assert r["ok"] and "byte for byte" in r["note"]
    assert dev.programs == [kit.pgm, kit.pgm]                # selected before the read and before the read-back
    assert K.name_in(dev.held) == "PSYDUB"
    assert isinstance(r["notes"], list)
