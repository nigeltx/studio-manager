"""The Moog Sub 37 (spec 33). Its preset format, request by number, Randomize and driver still live in sm/patches;
they move into this package in a 1.69.x step."""
from ..base import Instrument


class Sub37(Instrument):
    key, label = "sub37", "Sub 37"
    roles = ("presets", "card")
    aliases = ("sub 37", "s37", "moog")
    ports = ("moog sub 37", "subsequent 37", "sub 37")
    preset_ext = ".syx"
    reads = ("get", "init", "backup", "refresh")
    read_how = ("The app reads all 256 presets, one by one, with nothing to do on the synth. About 4 minutes; "
                "nothing is written to the Sub 37. On older firmware that can't be asked, it falls back to telling "
                "you to press <b>SEND</b> on the SYSEX page's <b>ALL PRESETS</b>.")
    factory_banks = "1-9"
    audition = usb = True
    copies = request = True
    driver_channel = 15
    channel, clip = 15, "SUB 37"

    def program_for(self, slot):
        """256 presets in two halves of 128: Sub 0 for 1-01...8-16, Sub 1 for 9-01...16-16, program 0-127 within the
        half (proven 28 Nov 2026: Sub 1 Pgm 127 = 16-16, Sub 12 Pgm 3 = 9-04)."""
        if not slot:
            return None
        b, n = slot
        i = (b - 1) * 16 + (n - 1)
        return (None, i // 128, i % 128)

    def single_file(self, data):
        if len(data) == 756 and data[3] == 0x02:            # stored preset -> Moog's library form
            b = bytearray(data); b[3] = 0x04
            return bytes(b)
        return data

    def driver(self, device, channel, **kw):
        from sm.patches.drivers.sub37 import Sub37 as Driver
        return Driver(device, channel)


INSTRUMENT = Sub37()
