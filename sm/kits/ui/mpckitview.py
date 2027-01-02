"""An MPC kit's page (1.39): where it came from, and which pad each voice landed on.

Read-only, like the Deluge kit page and for the same reason — the kit is Akai's file and the app's job here
is to say what is there. What differs is what "there" means. A Deluge kit has rows to list; an MPC program
has a hundred and twenty-eight pads, of which this app only ever cared about the handful that carry a DRUMS-3
voice. So the table is the seventeen voices, not the pads: for each one, the note the standard gives it and
the pad it is on after the conversion.

**Everything on this page comes from the record, not the card.** The page therefore opens with no MPC
plugged in, and it says what was written down when the kit was normalized rather than what the file holds
this minute. Checking the file is a different question with a different answer, and it belongs to
**MPC kits…**.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from sm.ui import style

log = logging.getLogger("sm.kits")
# "Bank" would only repeat the letter the pad label already starts with; what the fourth
# column is actually for is saying which voices this kit has not got.
COLUMNS = ("Voice", "Note", "Pad", "Plays")
BANKS = "ABCDEFGH"


def pad_label(pad: int) -> tuple[str, str]:
    """1 -> ('A01', 'A'). The MPC shows sixteen pads a bank, eight banks; the record stores 1-128."""
    if not 1 <= pad <= 128:
        return ("—", "")
    bank = BANKS[(pad - 1) // 16]
    return (f"{bank}{(pad - 1) % 16 + 1:02d}", bank)


class MpcKitView(QWidget):
    """One MPC kit: its ID, pack and genre, and the voice-to-pad map the app wrote."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.kit = None

        self.title = style.title(QLabel(""))
        self.sub = style.muted(QLabel(""))
        self.sub.setWordWrap(True)
        self.note = style.muted(QLabel(""))
        self.note.setWordWrap(True)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        style.table(self.table, name=0)
        for col, width in ((0, 110), (1, 70), (2, 70)):
            self.table.setColumnWidth(col, width)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        v = QVBoxLayout(self)
        style.pane(self, v)
        self.setAttribute(Qt.WA_StyledBackground)
        v.addWidget(self.title)
        v.addWidget(self.sub)
        v.addWidget(style.heading("Voices"))
        v.addWidget(self.table, 1)
        v.addWidget(self.note)

    # ------------------------------------------------------------------
    def show_kit(self, kit, notes: dict | None = None, kits_root: str = ""):
        """`notes` is voice -> note from the standards registry; passed in so the page never loads it twice."""
        self.kit = kit
        self.title.setText(f"{kit.kid + '  ' if kit.kid else ''}{kit.name}")

        bits = [kit.pack or "no pack"]
        bits.append(kit.genre.title() if kit.genre else "no genre yet")
        if kit.ext:
            bits.append(kit.ext.lstrip(".").upper())
        if kit.normalized:
            bits.append(f"normalized {kit.normalized}" + (f" ({kit.by})" if kit.by else ""))
        self.sub.setText("  ·  ".join(b for b in bits if b))

        places = dict(notes or {})
        rows = sorted(places.items(), key=lambda kv: kv[1])
        self.table.setRowCount(len(rows))
        for i, (voice, note) in enumerate(rows):
            pad = int(kit.voices.get(voice) or 0)
            label, _bank = pad_label(pad)
            silent = voice in kit.silent or not pad
            cells = (voice, str(note), label, "not in this kit" if silent else "")
            for c, text in enumerate(cells):
                it = QTableWidgetItem(text)
                if silent:
                    it.setToolTip("The note is parked on an empty pad, so the row is silent rather than wrong")
                self.table.setItem(i, c, it)

        where = ""
        if kit.original:
            where = f"Akai's original is kept at  {kit.original}"
        silent = (f"{len(kit.silent)} voice{'' if len(kit.silent) == 1 else 's'} this kit hasn't got "
                  f"({', '.join(sorted(kit.silent))}) are parked on empty pads, so they stay silent.") \
            if kit.silent else ""
        self.note.setText("\n".join(t for t in (silent, where) if t))
