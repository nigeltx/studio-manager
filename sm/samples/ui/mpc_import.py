"""Get from the MPC… (1.32): the dialog that shows what is on the instrument before anything is copied.

The engine is `sm/samples/mpc/getmpc.py`; this is the window's side.

Three stages, and the first two never write anything. **Look** walks the places for audio and groups them by
their top-level folder, which is quick because no file is opened — so the sizes are on screen before any
decision is asked for. **Read** opens each file in the ticked sources to get its audio identity, which is the
slow part and the one that finds the duplicates; it runs on the shared job helper with a progress bar and can
be stopped. **Keep** copies what is left into the library and writes the record.

Nothing is written to a place. Most of Akai's content is on the MPC's internal drive, which the app must never
write to — so reading and writing are deliberately different lists: a place is read, and only the card with the
app's marker is ever written.
"""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QListWidget, QMessageBox, QProgressBar, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from sm.samples import APP_NAME
from sm.samples.mpc import card as mpc
from sm.samples.mpc import getmpc as G
from sm.ui import style
from sm.ui.jobs import Job, run_job

log = logging.getLogger("sm.samples.mpc")

COLS = ("Take", "From", "Folder", "Files", "Size", "Lands in")


def size_text(n: int) -> str:
    for unit, div in (("bytes", 1), ("KB", 1 << 10), ("MB", 1 << 20), ("GB", 1 << 30)):
        if n < div * 1024 or unit == "GB":
            return f"{n:,} bytes" if unit == "bytes" else f"{n / div:,.1f} {unit}"
    return f"{n:,} bytes"


class ImportDialog(QDialog):
    def __init__(self, parent, library_root: str, card=None, kits_root: str = ""):
        super().__init__(parent)
        self.library_root = library_root
        self.card = card
        # Where Kits records how each pack was acquired (1.43). Passed in rather than worked out from the
        # library root, because that root is a setting and need not sit beside Kits; "" simply means the word
        # list decides, as it did before.
        self.kits_root = kits_root or ""
        self.db = getattr(parent, "libdb", None)
        self.sources = []
        self.found = []
        self.rec = G.load_record(library_root)
        self.stop = False
        self.setWindowTitle("Get from the MPC")
        self.resize(760, 520)

        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel("Get from the MPC"), big=True))
        lead = QLabel("Reads the MPC's own samples into the library, so they can be typed, searched and sent to "
                      "the Deluge and the Syntakt like anything else. <b>Nothing on the MPC is changed</b> — "
                      "these places are only read, and the internal drive is never written to.")
        lead.setWordWrap(True)
        v.addWidget(style.muted(lead))

        row = QHBoxLayout()
        row.addWidget(QLabel("Read from:"))
        self.places = QListWidget()
        self.places.setMaximumHeight(62)
        row.addWidget(self.places, 1)
        col = QVBoxLayout()
        add = QPushButton("Add a drive or folder…")
        add.clicked.connect(self._add_place)
        col.addWidget(add)
        self.drop = QPushButton("Remove")
        self.drop.clicked.connect(self._drop_place)
        col.addWidget(self.drop)
        row.addLayout(col)
        v.addLayout(row)

        self.look = QPushButton("Look at what is there")
        self.look.clicked.connect(self._survey)
        v.addWidget(self.look)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setAlternatingRowColors(True)
        v.addWidget(self.table, 1)

        self.bar = QProgressBar()
        self.bar.setVisible(False)
        v.addWidget(self.bar)
        self.note = QLabel("Add the MPC's drives, then look at what is there.")
        self.note.setWordWrap(True)
        v.addWidget(style.muted(self.note))

        foot = QHBoxLayout()
        self.go = QPushButton("Read and keep…")
        self.go.setEnabled(False)
        self.go.clicked.connect(self._read)
        foot.addWidget(self.go)
        self.cancel_btn = QPushButton("Stop")
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self._stop)
        foot.addWidget(self.cancel_btn)
        foot.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        foot.addWidget(close)
        v.addLayout(foot)

        for p in self._suggest():
            self.places.addItem(p)

    # ------------------------------------------------------------------ places
    def _suggest(self) -> list:
        out = []
        if self.card is not None:
            out.append(self.card.root)
        for root in mpc.candidates():
            if root not in out and mpc.looks_like_mpc(root):
                out.append(root)
        return out

    def _add_place(self):
        d = QFileDialog.getExistingDirectory(self, "Which drive or folder holds the MPC's samples?")
        if d and d not in [self.places.item(i).text() for i in range(self.places.count())]:
            self.places.addItem(d)

    def _drop_place(self):
        for it in self.places.selectedItems():
            self.places.takeItem(self.places.row(it))

    def _place_list(self) -> list:
        return [self.places.item(i).text() for i in range(self.places.count())]

    # ------------------------------------------------------------------ stage one: look
    def _survey(self):
        places = [p for p in self._place_list() if os.path.isdir(p)]
        if not places:
            QMessageBox.information(self, APP_NAME, "Add at least one drive or folder to read from.")
            return
        # The app's own folder on the card holds samples that came from the library, so reading them back in
        # would be a round trip. Skipped by name, on every place.
        skip = [mpc.HOME]
        self._busy(True, "Looking at what is there…")

        def work(progress=None):
            return G.survey(places, skip_under=skip, progress=progress, kits_root=self.kits_root)

        run_job(Job(work, wants_progress=True), done=self._surveyed, failed=self._failed,
                progress=lambda i, n, s: self.note.setText(s))

    def _surveyed(self, sources):
        self._busy(False)
        self.sources = sources
        self._fill()
        files = sum(s.files for s in sources)
        total = sum(s.bytes for s in sources)
        self.note.setText(f"{files:,} audio files, {size_text(total)} in all. Untick anything you don't want, "
                          "set where each lands, then read. Duplicates are kept once.")
        self.go.setEnabled(bool(sources))

    def _fill(self):
        self.table.setRowCount(len(self.sources))
        for r, s in enumerate(self.sources):
            tick = QTableWidgetItem()
            tick.setFlags(tick.flags() | Qt.ItemIsUserCheckable)
            tick.setCheckState(Qt.Checked if s.take else Qt.Unchecked)
            self.table.setItem(r, 0, tick)
            self.table.setItem(r, 1, QTableWidgetItem(os.path.basename(s.place.rstrip("\\/")) or s.place))
            self.table.setItem(r, 2, QTableWidgetItem(s.name or "(loose files)"))
            self.table.setItem(r, 3, QTableWidgetItem(f"{s.files:,}"))
            self.table.setItem(r, 4, QTableWidgetItem(size_text(s.bytes)))
            box = QComboBox()
            box.addItems(G.TYPES)
            box.setCurrentText(s.kind)
            box.currentTextChanged.connect(lambda t, src=s: setattr(src, "kind", t))
            self.table.setCellWidget(r, 5, box)
        self.table.resizeColumnsToContents()

    def _read_ticks(self):
        for r, s in enumerate(self.sources):
            it = self.table.item(r, 0)
            s.take = bool(it) and it.checkState() == Qt.Checked

    # ------------------------------------------------------------------ stage two: read
    def _read(self):
        self._read_ticks()
        if not any(s.take for s in self.sources):
            QMessageBox.information(self, APP_NAME, "Nothing is ticked.")
            return
        if self.db is None:
            QMessageBox.warning(self, APP_NAME, "The library isn't open, so there is nothing to compare against.")
            return
        self.stop = False
        self._busy(True, "Reading…")
        sources, db, rec = list(self.sources), self.db, self.rec

        def work(progress=None):
            return G.find_new(sources, db, rec, progress=progress, cancelled=lambda: self.stop)

        run_job(Job(work, wants_progress=True), done=self._read_done, failed=self._failed, progress=self._bar)

    def _read_done(self, result):
        self.found, dupes = result
        self._busy(False)
        if not self.found:
            QMessageBox.information(self, APP_NAME,
                                    f"Nothing new — all {dupes:,} of those are already in the library.")
            return
        total = sum(f.size for f in self.found)
        extra = f"\n\n{dupes:,} were duplicates or already in the library and are not copied." if dupes else ""
        if QMessageBox.question(self, APP_NAME,
                                f"Keep {len(self.found):,} samples — {size_text(total)}?\n\n"
                                "They go into the library, and the record maps each one back to the file on "
                                f"the MPC so it is never sent back as a copy.{extra}",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
            return
        self._keep()

    # ------------------------------------------------------------------ stage three: keep
    def _keep(self):
        self._busy(True, "Keeping…")
        found, root, rec = self.found, self.library_root, self.rec
        card_root = self.card.root if self.card is not None else ""

        def work(progress=None):
            return G.keep(found, root, rec, card_root=card_root, progress=progress,
                          cancelled=lambda: self.stop)

        run_job(Job(work, wants_progress=True), done=self._kept, failed=self._failed, progress=self._bar)

    def _kept(self, out):
        self._busy(False)
        msg = f"{out['kept']:,} kept — {size_text(out['bytes'])}."
        if out["problems"]:
            msg += "\n\nThese didn't come in:\n• " + "\n• ".join(out["problems"][:10])
        msg += "\n\nRescan the library to see them."
        QMessageBox.information(self, APP_NAME, msg)
        self.accept()

    # ------------------------------------------------------------------ plumbing
    def _bar(self, i, n, s=""):
        self.bar.setMaximum(max(n, 1))
        self.bar.setValue(i)
        if s:
            self.note.setText(s)

    def _busy(self, on: bool, what: str = ""):
        self.bar.setVisible(on)
        self.cancel_btn.setVisible(on)
        for w in (self.look, self.go, self.places):
            w.setEnabled(not on)
        if what:
            self.note.setText(what)

    def _stop(self):
        self.stop = True
        self.note.setText("Stopping…")

    def _failed(self, msg):
        self._busy(False)
        QMessageBox.warning(self, APP_NAME, f"That didn't work: {msg}")
