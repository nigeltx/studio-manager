"""The Akai MPC One (spec 33): its drum programs in Kits, its card as a sample target, the DRUMS-3 pads, built kits
and Read MPC. Its code still lives in Kits, Samples and Songs; it moves into this package in a 1.69.x step."""
from ..base import Instrument


class Mpc(Instrument):
    key, label = "mpc", "MPC"
    roles = ("kits", "samples", "songs")
    aliases = ("mpc one", "akai")
    kit_code = "MP"


INSTRUMENT = Mpc()
