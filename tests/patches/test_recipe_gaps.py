"""The bytes round E of the Syntakt Kit Bench Test named on 30 November 2026.

Each one was found by changing that parameter on its own track and reading which byte moved; the centre
comes from the raw byte against the number the Syntakt showed. They are listed here so that a later edit
to recipe.PARAMS cannot quietly drop them - re-finding them costs a bench session.
"""
import pytest

from sm.patches.library import recipe as R

NAMED = [
    # machine, parameter, byte, centre
    ("BD MODERN", "TUNE", 64, 64), ("BD MODERN", "SMOD", 66, 0), ("BD MODERN", "TMOD", 68, 0),
    ("BD MODERN", "SWEP", 70, 0), ("BD MODERN", "PNCH", 74, 0),
    ("BD HARD", "TUNE", 64, 64), ("BD HARD", "WAV", 74, 0),
    ("PC CARBON", "PNCH", 74, 0), ("PC CARBON", "OVER", 80, 0),
    ("CY ALLOY", "PNCH", 74, 0),
    ("RS HARD", "TUNE", 64, 64), ("RS HARD", "SDEP", 68, 0), ("RS HARD", "TICK", 70, 0),
    ("RS HARD", "STIM", 76, 0),
    ("SP TWINSHOT", "MIX", 70, 64),
]


@pytest.mark.parametrize("machine,name,byte,centre", NAMED)
def test_round_e_byte_is_still_there(machine, name, byte, centre):
    assert R.place(machine, name) == (byte, centre)


def test_ftype_is_on_the_filter_page():
    """Proved on BD MODERN; taken to be shared, like the rest of the filter page."""
    assert R.SHARED["FTYPE"] == (82, 0)
    for machine in ("BD MODERN", "PC CARBON", "CY ALLOY"):
        assert R.place(machine, "FTYPE") == (82, 0)


def test_bd_modern_does_have_a_menv():
    """Round E's one reading for it caught the filter type; the sweep put it at knob G, byte 72 -
    exactly where PC Carbon and CY Alloy keep knob G."""
    assert R.place("BD MODERN", "MENV") == (72, 0)


def test_rs_hard_nlev_is_placed():
    """Byte 72, not SD Hard's 74: RS Hard has one more knob before TICK than the manual's list shows."""
    assert R.place("RS HARD", "NLEV") == (72, 0)


SWEPT = [
    # the sweep of 30 Nov 2026, spot checks across the families
    ("BD MODERN", "SWEP", 70, 0), ("BD MODERN", "PNCH", 74, 0), ("BD MODERN", "DEC", 78, 0),
    ("BD HARD", "SNAP", 72, 0), ("BD HARD", "HOLD", 68, 0), ("BD HARD", "DEC", 66, 0),
    ("SD HARD", "NDEC", 72, 0), ("SD HARD", "NLEV", 74, 0), ("SD HARD", "SDEP", 68, 0),
    ("CP VINTAGE", "SPCR", 70, 0), ("CP VINTAGE", "BENV", 72, 0), ("CP VINTAGE", "BODY", 66, 0),
    ("SP TWINSHOT", "FLT1", 68, 64), ("SP TWINSHOT", "SMP2", 74, 0), ("SP TWINSHOT", "TUN2", 72, 64),
    ("CY RIDE", "WASH", 76, 0), ("SY SWARM", "ANIM", 68, 0), ("DUAL VCO", "CNFG", 76, 0),
    ("CH CLASSIC", "NCOL", 68, 0), ("UT NOISE", "LEV", 62, 0),
]


@pytest.mark.parametrize("machine,name,byte,centre", SWEPT)
def test_the_sweep_is_still_there(machine, name, byte, centre):
    assert R.place(machine, name) == (byte, centre)


def test_the_sweep_covers_most_machines():
    assert len(R.PARAMS) >= 40
    assert sum(len(v) for v in R.PARAMS.values()) >= 290


def test_the_three_machines_the_sweep_left_out():
    """Their published knob list doesn't match the knobs the sweep found, so nothing is guessed for them."""
    for machine in ("CP CLASSIC", "HH LAB", "SY CHIP"):
        assert machine not in R.PARAMS
