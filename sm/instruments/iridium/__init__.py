"""The Waldorf Iridium MK2 (spec 32, 33). No SysEx of Waldorf's: presets travel as .qpat files on a transfer card.

The whole instrument is in this package since 1.69.1:
    qpat.py     the .qpat preset file (1.49)
    card.py     the transfer card, the slot record, Sync song presets, reads and restores (1.67-1.68.5)
    window.py   Presets' Iridium ▾ menu and dialogs (a mixin on Presets' window)
    midici.py   the loaded preset's name over USB, universal MIDI-CI only - never Waldorf's 3E
"""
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

    # Presets' window
    slots_as_list = True
    onsynth_tip = ("What the record says is in each slot: the factory presets in their own slots, and what you "
                   "synced, restored or marked")
    copy_note = "Sync song presets puts it on the Iridium."
    presence_tips = {"absent": "No transfer card in the PC", "ready": "The transfer card is in the PC"}

    def window_mixin(self):
        from .window import IridiumMixin
        return IridiumMixin

    def menu(self, window, m):
        window.iridium_menu(m)
        return True

    def read(self, window, mode):
        window.iridium_read(mode)
        return True

    def row_menu(self, window, m, sounds):
        window.iridium_row_menu(m, sounds)

    def apply(self, window):
        window.iridium_apply()

    def presence(self):
        from .card import find_cards
        return "ready" if find_cards() else "absent"

    def name_of(self, data):
        from . import card
        return card.name_of(data)

    def rename(self, data, name):
        from . import card
        return card.rename(data, name, card.SONG_BANK)


INSTRUMENT = Iridium()
