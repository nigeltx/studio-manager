"""Targets › Presets as the synth lays them out (Nigel, 27 Nov 2026): banks down, programs across.

  Take 5   U1–U16 then F1–F16, 16 programs each (32 rows)
  Sub 37   banks 1–16, 16 presets each

What each slot holds comes from the last read of the synth (slot_state). Colours: green — a patch in your library;
amber — a sound in no source yet (Get from synth keeps it); grey text — a factory bank; blank — empty or not read.
Clicking a slot holding a library patch selects it, as if it were picked in the list. Right-click initializes the
selected slots (Nigel, 27 Nov 2026): Take 5 user slots to Basic Program. Factory banks and the Sub 37 (until
its writes arrive) are not offered.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QMenu, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ..library import factory
from sm.ui import look, style

from .theme import paint
from ..library.formats import place

IN_LIB, AMBER, FACTORY_BG = "in_lib", "warn_bg", "raised"      # shades, for theme.paint


def layout_for(synth: str):
    """-> (row labels, column labels, [(row, col, bank, slot)])."""
    cells = []
    if synth == "take5":
        banks = list(range(1, 33))                   # 1–16 user, 17–32 factory
        rows = [place("take5", b, 1).split("-")[0] for b in banks]
        for r, b in enumerate(banks):
            for c in range(16):
                cells.append((r, c, b, c + 1))
        return rows, [f"{c + 1:02d}" for c in range(16)], cells
    if synth == "sub37":
        rows = [f"Bank {b}" for b in range(1, 17)]
        for r in range(16):
            for c in range(16):
                cells.append((r, c, r + 1, c + 1))
        return rows, [str(c + 1) for c in range(16)], cells
    # 1.46: the Syntakt's one-bank-at-a-time grid was the fall-through here. Only the two synths above reach
    # this function (a Presets node is built for the ones with an "onsynth" target), so an unknown synth is a
    # mistake and says so rather than being drawn as somebody else's bank.
    raise ValueError(f"no bank layout for '{synth}'")


class BankView(QWidget):
    picked = Signal(str)                             # the hash of a library patch clicked in the grid
    initialize = Signal(str, list)                   # synth, [(bank, slot)] to set to the empty program

    def __init__(self, db):
        super().__init__()
        self.db, self.synth = db, None
        v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 12); v.setSpacing(10)
        look.mark(self, pane=True); self.setAttribute(Qt.WA_StyledBackground)
        top = QHBoxLayout()
        self.title = style.title(QLabel()); self.count = style.muted(QLabel())
        top.addWidget(self.title); top.addSpacing(8); top.addWidget(self.count, 1, Qt.AlignBottom)
        v.addLayout(top)
        self.grid = QTableWidget()
        self.grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._menu)
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.grid.verticalHeader().setDefaultSectionSize(24)
        self.grid.setStyleSheet("QTableWidget { font-size: 8pt; } "
                                "")
        self.grid.cellClicked.connect(self._clicked)
        v.addWidget(self.grid, 1)
        self.legend = QLabel(); self.legend.setTextFormat(Qt.RichText)

        def key():                                   # its swatches are the theme's, so it is written again with it
            def sw(bg, fg, text):
                return f"<span style='background:{look.c(bg)}; color:{look.c(fg)}'>&nbsp;{text}&nbsp;</span> &nbsp; "
            self.legend.setText(sw("in_lib", "ink", "in your library")
                                + sw("warn_bg", "warn", "in no source yet — Get from synth keeps it")
                                + sw("raised", "muted", "factory bank") + "blank: empty or not read")
        look.on_change(self.legend, key)
        v.addWidget(self.legend)
        self.cells = {}
        self.where = {}                              # (row, col) → (bank, slot)

    def show_synth(self, synth: str, label: str, library_hashes: set[str]):
        self.synth, self.label, self.library = synth, label, library_hashes
        self.fill()

    def fill(self):
        synth = self.synth
        if not synth:
            return
        rows, cols, cells = layout_for(synth)
        state = {(r["bank"], r["slot"]): r for r in self.db.q(
            "SELECT s.bank, s.slot, s.name, s.hash, s.read_at, CASE WHEN pi.code IS NULL THEN '' ELSE "
            "printf('%s%03d', pi.code, pi.num) END AS pid FROM slot_state s LEFT JOIN pid pi ON pi.hash=s.hash "
            "WHERE s.synth=?", (synth,))}
        try:
            fac = factory.parse_banks(synth, self.db.factory_banks(synth))
        except ValueError:
            fac = set()
        self.grid.clear()
        self.grid.setRowCount(len(rows)); self.grid.setColumnCount(len(cols))
        self.grid.setVerticalHeaderLabels(rows); self.grid.setHorizontalHeaderLabels(cols)
        self.cells = {}
        n_on = 0
        for r, c, b, s in cells:
            st = state.get((b, s))
            it = QTableWidgetItem(st["name"] if st else "")
            where = place(synth, b, s)
            if st:
                n_on += 1
                bg = IN_LIB if st["hash"] in self.library else AMBER
                tip = ("in your library — click to select it" if bg == IN_LIB
                       else "in no source yet — Get from synth keeps it")
                paint(it, bg, "soft" if b in fac and bg == IN_LIB else None)
                if b in fac:
                    tip += " · factory bank"
                pid = f"{st['pid']}  " if st["pid"] else ""
                it.setToolTip(f"{where}  {pid}{st['name']}\n{tip}")
            else:
                it.setToolTip(f"{where}  empty or not read yet")
                if b in fac:
                    paint(it, FACTORY_BG)
            self.grid.setItem(r, c, it)
            self.cells[(r, c)] = st
            self.where[(r, c)] = (b, s)
        when = self.db.one("SELECT MAX(read_at) FROM slot_state WHERE synth=?", (synth,))
        import time
        stamp = time.strftime("%d %b %Y %H:%M", time.localtime(when)) if when else "never"
        self.title.setText(f"{self.label} · on the synth")
        self.count.setText(f"{style.plural(n_on, 'slot')} {'holds' if n_on == 1 else 'hold'} a sound · last read {stamp}")

    def _clicked(self, r, c):
        st = self.cells.get((r, c))
        if st and st["hash"] in self.library:
            self.picked.emit(st["hash"])

    # ---------------------------------------------------------------- right-click: initialize
    def writable(self, bank, slot) -> bool:
        if self.synth == "take5":
            return 1 <= bank <= 16
        return False

    def _menu(self, pos):
        ix = self.grid.indexAt(pos)
        if ix.isValid() and not self.grid.item(ix.row(), ix.column()).isSelected():
            self.grid.clearSelection()
            self.grid.item(ix.row(), ix.column()).setSelected(True)
        picked = sorted({self.where[(i.row(), i.column())] for i in self.grid.selectedIndexes()})
        ok = [p for p in picked if self.writable(*p)]
        m = QMenu(self)
        what = {"take5": "Basic Program"}.get(self.synth)
        if not what:
            a = m.addAction("Initialize… (Sub 37 slot writes come with milestone M5)")
            a.setEnabled(False)
        else:
            one = place(self.synth, *ok[0]) if len(ok) == 1 else f"{len(ok)} slots"
            a = m.addAction(f"Initialize {one} to {what}…" if ok else "Initialize… (factory or audition slots can't be)")
            a.setEnabled(bool(ok))
            a.triggered.connect(lambda: self.initialize.emit(self.synth, ok))
            if len(ok) < len(picked) and ok:
                skip = m.addAction(f"({len(picked) - len(ok)} factory or audition slot(s) left out)")
                skip.setEnabled(False)
        m.exec(self.grid.viewport().mapToGlobal(pos))
