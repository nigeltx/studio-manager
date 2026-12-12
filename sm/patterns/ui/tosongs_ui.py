"""Move the library into songs — the plan, the confirmation and the run (1.55).

The window side of `sm/patterns/tosongs.py`, as a mixin of the Patterns MainWindow, like `send_ui`.

The dialog's whole job is to show **which evidence each move rests on** before he agrees to it. Not one of
his songs plays a library pattern exactly, so the strongest thing available is a line he typed on a card
himself, and the next is the matcher's guess at a clip. Those are not the same claim and a plan that showed
only "moves to IB01" would hide the difference.
"""
from __future__ import annotations

import os

from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QHeaderView,
                               QLabel, QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

from sm import APP_NAME
from sm.patterns import tosongs as T
from sm.ui import style


class ToSongsDialog(QDialog):
    def __init__(self, parent, plan: T.Plan, stale: list):
        super().__init__(parent)
        self.plan = plan
        self.setWindowTitle("Move the library into songs")
        self.resize(820, 560)
        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel("Move the library into songs")))
        v.addWidget(style.muted(QLabel(
            "A pattern a song names becomes that song's own copy — renamed PT02 DR, with “from” keeping its "
            "library ID. Everything else goes to the library's trash, which History can undo.")))
        self.table = QTableWidget(len(plan.items), 4)
        self.table.setHorizontalHeaderLabels(["Pattern", "What happens", "Why", ""])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.boxes = []
        for r, i in enumerate(plan.items):
            box = QCheckBox()
            box.setChecked(True)
            box.stateChanged.connect(self._count)
            self.boxes.append(box)
            self.table.setCellWidget(r, 0, box)
            self.table.setItem(r, 1, QTableWidgetItem(i.pattern.label if hasattr(i.pattern, "label")
                                                      else i.pid))
            self.table.setItem(r, 2, QTableWidgetItem(
                f"→ {i.label or i.song}" if i.moves else "→ the library's trash"))
            self.table.setItem(r, 3, QTableWidgetItem(i.why))
        self.table.setHorizontalHeaderLabels(["", "Pattern", "What happens", "Why"])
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
        if stale:
            n = len(stale)
            v.addWidget(style.muted(QLabel(
                f"{n} file{'s' if n != 1 else ''} on the Deluge {'are' if n != 1 else 'is'} named after "
                f"{'these patterns' if n != 1 else 'this pattern'} and {'are' if n != 1 else 'is'} left "
                "where they are. Send the moved ones again to put them in their song's folder.")))
        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.bb.button(QDialogButtonBox.Ok).setText("Do it")
        self.bb.accepted.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        v.addWidget(self.bb)
        self._count()

    def _count(self, *_):
        for i, box in zip(self.plan.items, self.boxes):
            i.tick = box.isChecked()
        self.note.setText(self.plan.summary())
        self.bb.button(QDialogButtonBox.Ok).setEnabled(bool(self.plan.to_move or self.plan.to_trash))


class ToSongsMixin:
    def move_library_into_songs(self):
        """Patterns › LIBRARY › right-click › Move the library into songs… (1.55)."""
        if not self.lib:
            return
        if not self.lib.claude:
            QMessageBox.information(self, APP_NAME, "The library has no patterns of its own to move.")
            return
        songs = self.hooks.song_cards() if self.hooks and hasattr(self.hooks, "song_cards") else []
        if not songs:
            QMessageBox.information(self, APP_NAME,
                                    "No song cards could be read, so nothing can be matched to a song.\n\n"
                                    "Open Songs once and run Read Deluge, then try again.")
            return
        plan = T.plan(self.lib, songs)
        stale = T.stale_on_card(plan, self.dfiles)
        if not ToSongsDialog(self, plan, stale).exec():
            return

        # The dialog above IS the confirmation — it names every pattern, where it goes and why, and says
        # the trash is undoable. `sm/deletion.py` still does the removing and still writes the record, so
        # Undo is the one way back; what is skipped is `delete_dialog`'s second confirmation, which would
        # have come AFTER the copies were already made and had no answer for being refused there.
        from sm.ui import delete_dialog as DD
        sroot = DD.studio_root(self)
        if not sroot:
            QMessageBox.warning(self, APP_NAME, "The Studio folder couldn't be found, so nothing was moved.")
            return
        rec = {}

        def delete(paths):
            dp = DD.D.plan_files(sroot, "Patterns", list(paths), what="Patterns")
            dp.title = f"{len(list(paths)):,} library patterns"
            rec["r"] = DD.D.run(dp)
        try:
            T.run(self.lib, plan, delete)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"It stopped part-way: {e}\n\n"
                                                "History › Deleted shows what went to the trash.")
            self.scan()
            return
        bad = (rec.get("r").problems if rec.get("r") else []) or []
        if bad:
            QMessageBox.warning(self, APP_NAME, "Some of it could not be moved:\n\n• "
                                + "\n• ".join(bad[:10]))
        moved, binned = len(plan.to_move), len(plan.to_trash)
        win = DD.main_window(self)
        if win is not None:
            win.mark_stale("patterns", why="the library moved into songs")
        self.statusBar().showMessage(
            f"{moved} pattern{'s' if moved != 1 else ''} moved into song folders; "
            f"{binned} in the library's trash — History › Deleted puts them back.")
        self.scan()
        if stale:
            QMessageBox.information(self, APP_NAME,
                                    f"Done. {len(stale)} file{'s' if len(stale) != 1 else ''} on the Deluge "
                                    f"{'are' if len(stale) != 1 else 'is'} still under the old name"
                                    f"{'s' if len(stale) != 1 else ''}:\n\n"
                                    + "\n".join("• " + os.path.basename(x) for x in stale[:10])
                                    + ("\n…" if len(stale) > 10 else "")
                                    + "\n\nSend the moved patterns again to put them in their song's folder.")
