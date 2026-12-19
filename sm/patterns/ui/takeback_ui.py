"""Offering the Deluge's changes back into the pattern (1.56) — the window side of `takeback.py`.

A mixin of the Patterns MainWindow, like `send_ui` and `tosongs_ui`. Songs calls `offer_takeback()` when a
Read Deluge finishes, which is the moment Nigel asked for: the read has just worked out that a clip is 93%
of its own pattern, and until now the app said so and did nothing about it.

**It says nothing when there is nothing to say.** A read where every clip is exactly its pattern is the
ordinary case once the library is in sync, and a dialog that appears after every read to report no work is
a dialog he would learn to dismiss without looking.
"""
from __future__ import annotations

from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QHeaderView, QLabel,
                               QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

from sm import APP_NAME
from sm.patterns import takeback as T
from sm.ui import style


class TakeBackDialog(QDialog):
    def __init__(self, parent, items: list):
        super().__init__(parent)
        self.items = items
        self.setWindowTitle("Changed on the Deluge")
        self.resize(820, 460)
        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel("Changed on the Deluge")))
        v.addWidget(style.muted(QLabel(
            "These songs play a changed version of their own pattern. Taking one in keeps its ID and gives "
            "it a new revision; what it plays now goes to the song folder's Archive.")))
        self.table = QTableWidget(len(items), 4)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.boxes = []
        for r, i in enumerate(items):
            box = QCheckBox()
            box.setChecked(i.tick)
            box.stateChanged.connect(self._count)
            self.boxes.append(box)
            self.table.setCellWidget(r, 0, box)
            self.table.setItem(r, 1, QTableWidgetItem(i.pattern.label))
            self.table.setItem(r, 2, QTableWidgetItem(i.pattern.song or ""))
            self.table.setItem(r, 3, QTableWidgetItem(i.why))
        self.table.setHorizontalHeaderLabels(["", "Pattern", "Song", "What the Deluge has"])
        style.table(self.table)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 28)
        h.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        v.addWidget(self.table, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.bb.button(QDialogButtonBox.Ok).setText("Take them in")
        self.bb.button(QDialogButtonBox.Cancel).setText("Leave them")
        self.bb.accepted.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        v.addWidget(self.bb)
        self._count()

    def _count(self, *_):
        for i, box in zip(self.items, self.boxes):
            i.tick = box.isChecked()
        n = sum(1 for i in self.items if i.tick)
        self.note.setText(f"{n} of {len(self.items)} will be taken in." if n != 1
                          else f"1 of {len(self.items)} will be taken in.")
        self.bb.button(QDialogButtonBox.Ok).setEnabled(bool(n))


class TakeBackMixin:
    def find_drift(self, song: str = "") -> list:
        """Every song pattern the Deluge is playing a changed version of. Reads the song files the last
        Read Deluge kept, so it needs no device and can be asked at any time."""
        if not self.lib:
            return []
        cards = self.hooks.song_cards() if self.hooks and hasattr(self.hooks, "song_cards") else []
        out = []
        for card in cards:
            if song and card.sid != song:
                continue
            mine = self.lib.copies_of(card.sid)
            if not mine:
                continue
            clips = T.clips_of(T.song_xml(card.folder or ""))
            if clips:
                out += T.drift(clips, mine)
        return out

    def offer_takeback(self, quiet: bool = True, song: str = ""):
        """Ask whether to take the Deluge's changes in. `quiet` says nothing when there is nothing to take,
        which is what makes this safe to run after every read."""
        items = self.find_drift(song) if song else self.find_drift()
        if not items:
            if not quiet:
                QMessageBox.information(self, APP_NAME,
                                        "Every pattern these songs play is the one in the library.")
            return
        if not TakeBackDialog(self, items).exec():
            return
        done, problems = T.run(items)
        if problems:
            QMessageBox.warning(self, APP_NAME, "Some could not be taken in:\n\n• " + "\n• ".join(problems[:8]))
        if done:
            # 1.56.1: the card's pattern lines were worked out by the last read, against the patterns as
            # they were a moment ago. Now that they ARE what the clips play, the card has to be told, or it
            # goes on reporting a drift that is gone (Nigel: *when i take them in, nothing changes on the
            # song card*). Songs re-reads the patterns and re-matches; this section only names the songs.
            self.scan()
            songs = sorted({i.pattern.song for i in done if i.pattern.song})
            said = ""
            if songs and self.hooks and hasattr(self.hooks, "rematch_songs"):
                moved = self.hooks.rematch_songs(songs) or []
                if moved:
                    said = (f" {len(moved)} song card{'s' if len(moved) != 1 else ''} now "
                            f"point{'' if len(moved) != 1 else 's'} straight at {'them' if len(moved) != 1 else 'it'}.")
            self.statusBar().showMessage(
                f"{len(done)} pattern{'s' if len(done) != 1 else ''} took the Deluge's version — "
                "the old one is in the song folder's Archive." + said)
