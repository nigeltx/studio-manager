"""What an instrument's description may say (spec section 33).

An instrument is one package under sm/instruments/. Its __init__.py holds a subclass of Instrument whose fields
say what the instrument is and what it does; every field defaults to "not this", so a description says only what
applies. The rest of the app asks the registry (sm/instruments/__init__.py) instead of naming instruments.

Hooks import the instrument's own code lazily, inside the method, so describing an instrument costs nothing and
importing the registry can never pull a section's code in a circle.
"""
from __future__ import annotations

import re

ROLES = ("presets", "card", "kits", "samples", "patterns", "songs")


class Instrument:
    key = ""                    # the app's name for it, in files and settings: "take5"
    label = ""                  # how it is shown: "Take 5"
    roles: tuple = ()           # the sections it takes part in, from ROLES; "card" = a song card's sound lines
    aliases: tuple = ()         # words that find it in search ("t5", "moog")
    folder = ""                 # its folder in each library (Patches\Take 5); the label when empty
    kit_code = ""               # the code a kit ID gives it (DL, MP)
    ports: tuple = ()           # words in its USB MIDI port names
    not_ports: tuple = ()       # words that mean a port of it is NOT the one to use

    # ---- Presets
    preset_ext = ""             # the file one of its presets is kept in (".syx")
    reads: tuple = ()           # the reads it supports: get, init, backup, refresh
    read_how = ""               # what a read does, said in the read dialog
    factory_banks = ""          # the banks that hold factory presets, as its panel numbers them
    audition = False            # can a preset be played on it from the app
    audition_note = ""          # why not, when it cannot
    tags_first = False          # its files state the type (the Iridium's attributes)
    rebuilt = True              # a Patches\<Type> view is kept for it
    copies = False              # song copies can be made of its presets
    renames = False             # the app can rename one of its presets inside the file
    regenre_inside = False      # Change genre renames a song's presets INSIDE the file too (the Iridium, 1.68.1)
    unplaced = "not in a user slot when Presets last read the synth"   # a song's sound with no slot on record
    unplaced_help = "Save it there, then use Get from synth."          # what to do about it
    request = False             # Request a preset (Claude builds one)
    usb = False                 # Presets talks to it over USB MIDI (the toolbar's connection dot)
    finds_own_ports = False     # its driver finds its own port pair by asking (the Deluge), not by name
    driver_channel = None       # the MIDI channel its driver talks on by default

    # ---- the song card
    channel = None              # the MIDI channel the Deluge plays it on
    clip = ""                   # the Deluge clip's name for it

    def __repr__(self):
        return f"<Instrument {self.key}>"

    def has(self, role: str) -> bool:
        return role in self.roles

    @property
    def dir_name(self) -> str:
        return self.folder or self.label

    # ---- slots: the bank-and-slot shape most synths share
    def slot_text(self, slot) -> str:
        """How a slot is written on the song card."""
        if not slot:
            return ""
        b, n = slot
        return f"{b}-{n:02d}"

    def parse_slot(self, text: str):
        m = re.match(r"^\s*U?(\d{1,2})\s*-\s*(\d{1,2})\s*$", (text or "").upper())
        if not m:
            return None
        b, n = int(m.group(1)), int(m.group(2))
        return [b, n] if 1 <= b <= 16 and 1 <= n <= 16 else None

    def place(self, bank: int, slot: int, path: str | None = None) -> str:
        """How its own panel names a slot."""
        return path or f"{bank}-{slot}"

    def program_for(self, slot):
        """What the Deluge's MIDI clip must send to select a slot: (bank, sub, program), or None."""
        return None

    # ---- files
    def single_file(self, data: bytes) -> bytes:
        """The one-preset file written into a rebuilt view."""
        return data

    def name_of(self, data: bytes) -> str:
        """The name inside one of its preset files, or '' when the app can't read one."""
        return ""

    def rename(self, data: bytes, name: str) -> bytes | None:
        """The same preset under a new name, or None when it can't be renamed."""
        return None

    def driver(self, device, channel, **kw):
        """The driver that talks to it over USB, or None."""
        return None

    # ---- Presets' window (spec 33): what an instrument adds to it beyond the shared shape
    slots_as_list = False       # TARGETS shows its slots as a list in slot order, not as banks
    onsynth_tip = ""            # the tooltip on TARGETS › <it> when it differs from "on it now, as of its last read"
    copy_note = "Send to slot puts it on the synth."   # said after a song copy is made
    presence_tips: dict = {}    # its toolbar dot's words when presence() decides it

    def window_mixin(self):
        """A class mixed into Presets' window for this instrument's own dialogs, or None."""
        return None

    def menu(self, window, m) -> bool:
        """Fill its toolbar menu itself. -> False to get the shared one (the reads over USB, and the rest)."""
        return False

    def read(self, window, mode) -> bool:
        """Do a read (get, init, backup, refresh) itself. -> False to use the shared USB read."""
        return False

    def row_menu(self, window, m, sounds):
        """Add to the preset list's right-click."""

    def apply(self, window):
        """After a scan or a change: put what it records about its slots into slot_state."""

    def presence(self):
        """'ready' or 'absent' when the app can tell without USB (a transfer card), else None."""
        return None
