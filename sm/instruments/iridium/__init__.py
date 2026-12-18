"""The Waldorf Iridium MK2 (spec 32, 33). No SysEx of Waldorf's: presets travel as .qpat files on a transfer card.
Its code (sm/patches/library/iridium.py, qpat.py, ui/iridium_ui.py, midi/midici.py) moves into this package first,
in 1.69.1."""
import re

from ..base import Instrument


class Iridium(Instrument):
    key, label = "iridium", "Iridium"
    roles = ("presets", "card")
    ports = ("iridium",)
    preset_ext = ".qpat"
    reads = ("get", "init", "backup", "refresh")
    audition_note = ("The Iridium has no SysEx route, so nothing can be sent to it: its Computer USB port carries "
                     "MIDI only and Waldorf publishes no model ID. Load the preset on the instrument itself.")
    tags_first = True           # a .qpat states its type in four attributes (1.49)
    rebuilt = False             # 1,248 files and 152 MB: a by-type copy would buy nothing (1.50.1)
    copies = renames = regenre_inside = True
    unplaced = "not in a slot Presets has on record"
    unplaced_help = "Sync song presets (Presets › Iridium ▾) puts a song's copy there."

    def slot_text(self, slot):
        if not slot:
            return ""
        return str(slot[1])                       # one run of numbered slots, as the Load page shows them

    def parse_slot(self, text):
        m = re.match(r"^\s*(\d{1,4})\s*$", text or "")
        n = int(m.group(1)) if m else 0
        return [0, n] if 1 <= n <= 9999 else None

    def name_of(self, data):
        from sm.patches.library import iridium
        return iridium.name_of(data)

    def rename(self, data, name):
        from sm.patches.library import iridium
        return iridium.rename(data, name, iridium.SONG_BANK)


INSTRUMENT = Iridium()
