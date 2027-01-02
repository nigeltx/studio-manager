"""A kit's page (1.26: a Deluge kit).

Before 1.26 this was the Syntakt kit page — a guide PDF, twelve tracks of machines and values, Send kit, Send
demo, Build from the recipe, and a slot and genre to retune. All of that went with that instrument (see
`library/kits.py` for the reason). What a Deluge kit has instead is what was read off the card: its rows, what
each one plays, and whether the kit is built the way DRUMS-3 (the library's standard) says.

The page is read-only. A Deluge kit is programmed on the instrument, and the app's job is to say what is there
and what does not line up — not to change it.
"""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)

import sm.patterns.standards as _S
from sm.ui import style

from ..library import delugekit as dk

log = logging.getLogger("sm.kits")
ROW_COLUMNS = ("Row", "Plays", "Voice", f"{_S.WRITTEN_IN} wants")


class KitView(QWidget):
    """One kit: where it came from, its rows, and the DRUMS-3 verdict."""

    changed = Signal()

    def __init__(self, session=None, patterns_fn=None, kits_fn=None, root_fn=None):
        super().__init__()
        self.kit = None
        self.kits_fn = kits_fn or (lambda: [])
        self.root_fn = root_fn or (lambda: "")

        v = QVBoxLayout(self)
        style.pane(self, v)
        self.setAttribute(Qt.WA_StyledBackground)
        self.title = style.title(QLabel(""))
        self.sub = style.muted(QLabel(""))
        self.back_btn = QPushButton("← All kits")
        self.back_btn.clicked.connect(lambda: self.changed.emit())
        row = QHBoxLayout()
        row.addWidget(self.title, 1)
        row.addWidget(self.back_btn)
        v.addLayout(row)
        v.addWidget(self.sub)

        self.verdict = QTextEdit()
        self.verdict.setReadOnly(True)
        self.verdict.setMaximumHeight(160)
        v.addWidget(self.verdict)

        self.table = QTableWidget(0, len(ROW_COLUMNS))
        self.table.setHorizontalHeaderLabels(list(ROW_COLUMNS))
        style.table(self.table, name=1)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        v.addWidget(self.table, 1)

        self.foot = style.muted(QLabel(""))
        v.addWidget(self.foot)

    # ------------------------------------------------------------------
    def show_kit(self, kit):
        self.kit = kit
        if kit is None:
            self.title.setText(""); self.sub.setText(""); self.verdict.clear()
            self.table.setRowCount(0); self.foot.setText("")
            return
        self.title.setText(f"{kit.kid} {kit.name}" if kit.kid else kit.name)
        bits = [kit.source_label or "", f"{len(kit.rows)} rows"]
        if kit.genre:
            bits.insert(1, kit.genre.title())
        self.sub.setText(" · ".join(b for b in bits if b))
        if kit.problem:
            self.verdict.setPlainText(f"This kit couldn't be read: {kit.problem}")
            self.table.setRowCount(0)
            self.foot.setText("")
            return
        self._fill_verdict(kit)
        self._fill_rows(kit)
        from ..library import kits as K
        n = len(K.reads(kit))
        self.foot.setText(f"Read from the Deluge {n} time{'' if n == 1 else 's'}; every reading is kept in "
                          f"this kit's Read folder." if n else "")

    def _fill_verdict(self, kit):
        v = dk.check(kit.rows)
        out = [f"<p><b>{v.summary}</b></p>"]
        for line in v.good:
            out.append(f"<div>&#10003; {line}</div>")
        if v.extra:
            out.append("<ul>" + "".join(f"<li>{x}</li>" for x in v.extra) + "</ul>")
        if v.notes:
            out.append("<ul>" + "".join(f"<li>{x}</li>" for x in v.notes) + "</ul>")
        if v.ok:
            out.append(f"<p>Every row is where {v.standard} wants it.</p>")
        self.verdict.setHtml("".join(out))

    def _fill_rows(self, kit):
        import sm.patterns.standards as S
        std = S.load().get(S.WRITTEN_IN) or {}
        names = list(S.row_names(std) or [])
        self.table.setRowCount(len(kit.rows))
        for i, r in enumerate(kit.rows):
            wants = S.VOICE_LABELS.get(names[r.index], names[r.index]) if r.index < len(names) else "—"
            voice = S.VOICE_LABELS.get(r.voice, r.voice) if r.voice else ""
            for c, text in enumerate([str(r.row), r.what, voice, wants]):
                self.table.setItem(i, c, QTableWidgetItem(text))
        self.table.resizeColumnsToContents()


def data_file(name: str) -> str:
    """Kept for the window's import; the app ships no kit data of its own since 1.26."""
    return os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", name)
