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


def test_bd_modern_has_no_menv():
    """Round E's one reading for it caught the filter type instead - it is not a BD Modern parameter."""
    assert "MENV" not in R.PARAMS["BD MODERN"]
    assert R.place("BD MODERN", "MENV") is None


def test_rs_hard_nlev_is_still_unplaced():
    """Not SD HARD's byte 74: that byte holds 64 in the RS HARD track of the kit Nigel built (A05)."""
    assert R.place("RS HARD", "NLEV") is None
