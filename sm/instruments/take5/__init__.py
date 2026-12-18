"""The Sequential Take 5 (spec 33). Its programs, slot writes and driver still live in sm/patches; they move into
this package in a 1.69.x step, and this description is already the one place the rest of the app asks."""
from ..base import Instrument


class Take5(Instrument):
    key, label = "take5", "Take 5"
    roles = ("presets", "card")
    aliases = ("take 5", "t5")
    ports = ("take 5",)
    preset_ext = ".syx"
    reads = ("get", "init", "backup", "refresh")
    read_how = ("The app reads all 256 user and 256 factory programs, one by one. About 80 seconds; nothing is "
                "written to the Take 5.")
    factory_banks = "F1-F16"
    audition = usb = True
    copies = renames = request = True
    driver_channel = 16
    channel, clip = 16, "TAKE 5"

    def slot_text(self, slot):
        if not slot:
            return ""
        b, n = slot
        return f"U{b}-{n:02d}"

    def place(self, bank, slot, path=None):
        return f"U{bank}-{slot:02d}" if bank <= 16 else f"F{bank - 16}-{slot:02d}"

    def program_for(self, slot):
        """User bank U1-U16 is Sub 0-15, program 0-15 (proven 27 Nov 2026)."""
        if not slot:
            return None
        b, n = slot
        return (None, b - 1, n - 1)

    def single_file(self, data):
        if len(data) == 4693 and data[3] == 0x03:          # edit buffer -> program dump, slot 1-1
            return b"\xF0\x01\x35\x02\x00\x00" + data[4:-1] + b"\xF7"
        return data

    def rename(self, data, name):
        from sm.patches.library.formats import T5_NAME_AT, T5_NAME_LEN, T5_PROGRAM, pack_ms, t5_payload, unpack_ms
        head = data[:6] if data[3] == T5_PROGRAM else b"\xF0\x01\x35\x02\x00\x00"   # an edit buffer -> program dump
        un = bytearray(unpack_ms(t5_payload(data)))
        raw = name.encode("latin-1", "replace")[:T5_NAME_LEN]
        un[T5_NAME_AT:T5_NAME_AT + T5_NAME_LEN] = raw + bytes(T5_NAME_LEN - len(raw))
        body = pack_ms(bytes(un))
        old = len(t5_payload(data))
        body = body[:old] + bytes(max(0, old - len(body)))
        return head + body + b"\xF7"

    def driver(self, device, channel, **kw):
        from sm.patches.drivers.take5 import Take5 as Driver
        return Driver(device)


INSTRUMENT = Take5()
