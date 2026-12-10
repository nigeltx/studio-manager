"""MPC kit renames — the window side (1.36, step 4).

A mixin of the Kits MainWindow. One dialog: every kit, what it is called now and what it would be called,
with anything blocked shown **with its reason** rather than dropped quietly. Nothing moves until Rename is
pressed, and Undo puts the newest run back.

1.42 folded in the name INSIDE the program, which the MPC's track list shows. A kit can need the file
renamed, the name inside set, or both — the last column says which — and every kit renamed before 1.42
needs only the name inside, so this dialog opens on a library that 1.36 had finished with.

This is the one MPC operation that touches the card's own layout, so it carries the same discipline as the
Deluge path rewrites: plan, confirm, journal, undo.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from sm.ui import style
from sm.ui.jobs import Job, run_job
from sm.kits.library import mpcnorm as N, mpcrecord as R, mpcrename as RN

COLUMNS = ("Pack", "Now", "After", "What it changes")

RENAME, UNDO = 2, 3


class MpcRenameDialog(QDialog):
    """The plan, with Rename and Undo."""

    def __init__(self, parent, rows: list, runs: list):
        super().__init__(parent)
        self.setWindowTitle("Rename MPC kits")
        self.rows = rows
        self.resize(940, 620)

        ok = [r for r in rows if r.ok]
        stuck = [r for r in rows if not r.ok]
        folders = sum(1 for r in ok if r.dir_from)
        files = sum(1 for r in ok if r.renaming)
        inside = sum(1 for r in ok if r.name_to)

        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel("Renaming these kits to their IDs"), big=True))
        said = f"{style.plural(len(ok), 'kit')} would be renamed: "
        said += f"{files:,} file{'' if files == 1 else 's'}"
        if folders:
            said += f" ({folders:,} with {'its' if folders == 1 else 'their'} _[TrackData] folder)"
        said += f", {inside:,} name{'' if inside == 1 else 's'} inside"
        if stuck:
            said += f"; {len(stuck):,} can't be and say why"
        v.addWidget(style.muted(QLabel(said + ".")))

        table = QTableWidget(0, len(COLUMNS), self)
        table.setHorizontalHeaderLabels(COLUMNS)
        style.table(table)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for col, width in ((0, 180), (1, 230), (2, 230), (3, 220)):
            table.setColumnWidth(col, width)
        for row in sorted(rows, key=lambda r: (r.ok, r.pack, r.name)):
            r = table.rowCount()
            table.insertRow(r)
            table.setItem(r, 0, QTableWidgetItem(row.pack))
            table.setItem(r, 1, QTableWidgetItem(row.name))
            table.setItem(r, 2, QTableWidgetItem(row.new_name if row.ok else "—"))
            table.setItem(r, 3, QTableWidgetItem(row.does))
        style.remember_columns(table, "kits.mpcrename")
        v.addWidget(table, 1)

        v.addWidget(style.muted(QLabel(
            "The name inside goes first, then the folder, then the file — and all of them come back if any "
            "one fails, so a kit is either fully renamed or untouched. The MPC's track list shows the name "
            "inside, which is why it is set as well as the file name. Akai's own cache goes stale and the "
            "MPC rebuilds it; projects hold their programs inside themselves, so nothing needs re-pointing, "
            "and Akai's kept originals are untouched either way.")))

        row = QHBoxLayout()
        self.undo_btn = QPushButton("Undo the last rename")
        self.undo_btn.setEnabled(bool(runs))
        if runs:
            self.undo_btn.setToolTip(f"{runs[0].get('when', '')}: "
                                     f"{style.plural(len(runs[0].get('steps') or []), 'kit')}")
        self.undo_btn.clicked.connect(lambda: self.done(UNDO))
        row.addWidget(self.undo_btn)
        row.addStretch(1)
        self.go = QPushButton(f"Rename {style.plural(len(ok), 'kit')}")
        self.go.setDefault(True)
        self.go.setEnabled(bool(ok))
        self.go.clicked.connect(lambda: self.done(RENAME))
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        row.addWidget(self.go)
        row.addWidget(close)
        v.addLayout(row)


class MpcRenameMixin:
    """`MainWindow.mpc_rename()` — the toolbar action."""

    def mpc_rename(self):
        from sm.kits.ui.mpcgenres_ui import seps_for
        from sm.kits.ui.mpcnorm_ui import places
        found = places()
        if not found:
            QMessageBox.information(self, "Rename MPC kits",
                                    "No MPC found.\n\nPlug the card in, or set it up in MPC kits… first.")
            return
        record = R.Record(self.root)
        if not any(e.get("id") for e in record.entries.values()):
            QMessageBox.information(self, "Rename MPC kits",
                                    "No kit has an ID yet.\n\nMint them in MPC kit IDs… first.")
            return
        self.statusBar().showMessage("Reading the MPC…")

        def work(progress=None):
            on_card = {}
            for _label, root in found:
                on_card.update(N.program_keys(root))
            # plan() opens every program on the card to read the name inside it, so it reports as it goes.
            return RN.plan(record.entries, on_card, seps_for(found), progress=progress)

        def failed(msg):
            self.statusBar().clearMessage()
            QMessageBox.warning(self, "Rename MPC kits", f"Could not read the MPC.\n\n{msg}")

        def done(rows):
            self.statusBar().clearMessage()
            runs = RN.runs(self.root)
            if not rows and not runs:
                QMessageBox.information(self, "Rename MPC kits",
                                        "Every kit already carries its ID, inside and out. Nothing to do.")
                return
            d = MpcRenameDialog(self, rows, runs)
            out = d.exec()
            if out == RENAME:
                self._do_mpc_rename(rows, record)
            elif out == UNDO:
                self._undo_mpc_rename(record)

        run_job(Job(work), done=done, failed=failed)

    def _do_mpc_rename(self, rows: list, record):
        ok = [r for r in rows if r.ok]
        if not ok:
            return
        ask = QMessageBox.question(
            self, "Rename MPC kits",
            f"Rename {style.plural(len(ok), 'kit')} on the MPC?\n\n"
            "Undo puts them back. Akai's kept originals are untouched either way — this changes what the "
            "files are called and the name the MPC shows in its track list, not the pads or the samples.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if ask != QMessageBox.Yes:
            return
        self.statusBar().showMessage("Renaming…")

        def work(progress=None):
            return RN.run(ok, record, self.root)

        def failed(msg):
            self.statusBar().clearMessage()
            QMessageBox.warning(self, "Rename MPC kits", f"Renaming stopped.\n\n{msg}")

        def done(out):
            self.statusBar().clearMessage()
            said = f"{out['done']:,} renamed."
            if out["failed"]:
                said += "\n\nNot renamed:\n" + "\n".join(f"{n}: {why}" for n, why in out["failed"][:8])
            QMessageBox.information(self, "Rename MPC kits", said)

        run_job(Job(work), done=done, failed=failed)

    def _undo_mpc_rename(self, record):
        ask = QMessageBox.question(self, "Undo", "Put the last rename back?",
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if ask != QMessageBox.Yes:
            return
        out = RN.undo(self.root, record)
        said = f"{out['done']:,} put back."
        if out["failed"]:
            said += "\n\nLeft alone:\n" + "\n".join(f"{n}: {why}" for n, why in out["failed"][:8])
        QMessageBox.information(self, "Undo", said)
