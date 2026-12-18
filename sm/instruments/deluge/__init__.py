"""The Synthstrom Deluge (spec 33): synth presets in Presets, the pattern target, Deluge kits, the sample card and
Read Deluge. Its code still lives in the sections; it moves into this package last, in a 1.69.x step, because it
is in every section."""
from ..base import Instrument


class Deluge(Instrument):
    key, label = "deluge", "Deluge"
    roles = ("presets", "card", "kits", "samples", "patterns", "songs")
    ports = ("deluge",)
    not_ports = ("midiin2", "midiin3", "midiout2", "midiout3")   # ports 2 and 3 answer a ping and nothing else
    kit_code = "DL"
    preset_ext = ".XML"
    reads = ("get", "init", "backup", "refresh")
    read_how = ("The app reads every synth preset in the Deluge's SYNTHS folder over USB (about 30 s for 170 "
                "presets). The Deluge's own USB cable must be on the PC. Nothing is written to the card.")
    audition_note = "Deluge audition over USB arrives with milestone M4."
    usb = finds_own_ports = True

    def driver(self, device, channel, **kw):
        from sm.patches.drivers.deluge import Deluge as Driver
        return Driver(None, hub=kw.get("hub"), log=kw.get("log"))


INSTRUMENT = Deluge()
