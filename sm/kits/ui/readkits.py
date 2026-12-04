"""Read kits from the Deluge (1.25).

Nigel programs kits on the Deluge and saves them with its own Save kit, naming each after the song it belongs
to. This reads the card's KITS folder, says what it found and what it would do with each file, and files the
ones named after a song. Nothing is written to the Deluge, and nothing is filed until the plan has been shown —
the same shape as every other write in this app.

The DRUMS-2 verdict is shown for whichever kit is selected, in full, because that is the point of reading them
back: Nigel said he would align his kits to DRUMS-2, and this is what tells him whether one is.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton,
                               QSplitter, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)

from sm.ui import style

from ..library import delugeread as dr

log = logging.getLogger("sm.kits")
COLUMNS = ("Kit", "Rows", "Song", "What happens")


class ReadKitsDialog(QDialog):
    """What was found on the Deluge, and what will happen to each of it."""

    def __init__(self, parent, found: list, how: str, songs=()):
        super().__init__(parent)
        self.found = dr.plan(found, songs=[s[0] if isinstance(s, (tuple, list)) else s for s in songs]
                             if songs else None)
        self.kept: list = []
        self.failed: list = []
        self.setWindowTitle("Read kits from the Deluge")
        self.setMinimumSize(760, 520)

        ready = [f for f in self.found if f.state == "ready"]
        skipped = [f for f in self.found if f.state == "skipped"]
        bad = [f for f in self.found if f.state == "problem"]
        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel(f"{len(self.found)} saved kit{'' if len(self.found) == 1 else 's'} "
                                       f"read {how}")))
        parts = [f"{len(ready)} named after a song"]
        if skipped:
            parts.append(f"{len(skipped)} left where they are")
        if bad:
            parts.append(f"{len(bad)} couldn't be read")
        v.addWidget(style.muted(QLabel(" · ".join(parts))))

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        style.table(self.table)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._chosen)

        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setMinimumHeight(160)
        # A splitter rather than fixed proportions: his card holds forty-odd factory kits as well as his own,
        # so how much of the window the list deserves is his to decide, not the dialog's.
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.table)
        split.addWidget(self.detail)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        v.addWidget(split, 1)

        row = QHBoxLayout()
        self.keep_btn = QPushButton(f"Keep the {len(ready)} song kit{'' if len(ready) == 1 else 's'}")
        self.keep_btn.setEnabled(bool(ready))
        self.keep_btn.setToolTip("Write each kit into Kits › Deluge › Songs, with the file it was read from "
                                 "kept beside it. Nothing on the Deluge is changed.")
        self.keep_btn.clicked.connect(self.accept)
        row.addWidget(self.keep_btn)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)
        row.addWidget(box)
        v.addLayout(row)

        self._fill()
        if self.table.rowCount():
            self.table.selectRow(0)

    def _fill(self):
        order = {"ready": 0, "problem": 1, "skipped": 2}
        self.rows = sorted(self.found, key=lambda f: (order.get(f.state, 3), f.name.lower()))
        self.table.setRowCount(len(self.rows))
        for i, f in enumerate(self.rows):
            cells = [f.name, str(f.kit_rows) if f.rows else "", f.song or "", f.why]
            for c, text in enumerate(cells):
                # No colour: the What happens column says in words what state each file is in, which is the
                # rule the rest of the app follows and the only thing that survives a screenshot.
                self.table.setItem(i, c, QTableWidgetItem(text))
        self.table.resizeColumnsToContents()

    def _chosen(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            self.detail.clear()
            return
        self.detail.setHtml(detail_html(self.rows[rows[0].row()]))

    def file_them(self, root: str):
        """Called after the dialog is accepted. -> (kept, failed)."""
        self.kept, self.failed = dr.keep_all(self.found, root, genre_for=dr.genre_from_song)
        return self.kept, self.failed


def detail_html(f) -> str:
    """One kit, in full: where it came from, its rows, and what the standard makes of it."""
    out = [f"<b>{f.name}</b> &mdash; {f.path}"]
    if f.problem:
        out.append(f"<p>This file couldn't be read: {f.problem}</p>")
        return "".join(out)
    v = f.verdict
    if v is not None:
        sounds = [r for r in f.rows if r.kind != "midi"]
        if sounds:
            how = (f"{v.placed} of {len(sounds)} sound row{'' if len(sounds) == 1 else 's'} "
                   f"{'is' if len(sounds) == 1 else 'are'} where {v.standard} wants them")
        else:
            # Saying "0 of 8" about a kit of MIDI rows reads as a failure. It isn't: a MIDI row's sound is on
            # the other machine, so there is nothing here to place.
            how = "every row is a MIDI row, so what each one plays is set on the machine it is aimed at"
        out.append(f"<p><b>{v.summary}</b> &mdash; {how}.</p>")
        for line in v.good:
            out.append(f"<div>&#10003; {line}</div>")
        if v.extra:
            out.append("<ul>" + "".join(f"<li>{x}</li>" for x in v.extra) + "</ul>")
        if v.notes:
            out.append("<ul>" + "".join(f"<li>{x}</li>" for x in v.notes) + "</ul>")
    out.append("<p><b>Rows</b>, bottom first:</p><ol>")
    for r in f.rows:
        out.append(f"<li>{r.what}" + (f" &mdash; looks like a {r.voice}" if r.voice else "") + "</li>")
    out.append("</ol>")
    return "".join(out)
