"""MPC kit IDs — the window side of minting (1.36).

A mixin of the Kits MainWindow, like `mpcnorm_ui` and `mpcgenres_ui`. One dialog that shows the whole plan —
every kit, its genre, the ID it would take and the name it would carry after the rename — and mints only when
pressed.

**Minting writes two things and touches nothing on the card**: the ID onto each entry of the normalization
record, and the number into `ids.json` so it is never handed out twice. The file keeps the name Akai gave it
until the rename pass, which is a separate step with its own plan, journal and undo — the riskiest operation
in the feature, and not something to fold into this one.

Running it twice changes nothing: a kit that already carries an ID keeps it, and its number is reserved
before any new one is handed out.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from sm import genres
from sm.ui import style
from sm.ui.jobs import Job, run_job
from sm.kits.library import ids as kitids, mpcgenres as G, mpcids as I, mpcrecord as R

COLUMNS = ("Pack", "Kit", "Genre", "ID", "Name after the rename")


class MpcIdsDialog(QDialog):
    """The plan, and one button that writes it."""

    def __init__(self, parent, rows: list, left: int):
        super().__init__(parent)
        self.setWindowTitle("MPC kit IDs")
        self.rows, self.left = rows, left
        self.minted = False
        self.resize(900, 600)

        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel("The IDs these kits would take"), big=True))
        fresh = [r for r in rows if r.fresh]
        said = (f"{style.plural(len(rows), 'kit')} across "
                f"{style.plural(len(I.by_code(rows)), 'genre')}; {len(fresh):,} would get a new ID")
        if len(rows) != len(fresh):
            said += f", {len(rows) - len(fresh):,} already have one"
        if left:
            said += f". {left:,} with no genre take no ID and are never renamed"
        v.addWidget(style.muted(QLabel(said + ".")))

        table = QTableWidget(0, len(COLUMNS), self)
        table.setHorizontalHeaderLabels(COLUMNS)
        style.table(table)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for col, width in ((0, 190), (1, 230), (2, 150), (3, 90)):
            table.setColumnWidth(col, width)
        for row in rows:
            r = table.rowCount()
            table.insertRow(r)
            table.setItem(r, 0, QTableWidgetItem(row.pack))
            table.setItem(r, 1, QTableWidgetItem(row.name))
            table.setItem(r, 2, QTableWidgetItem(genres.name_of(row.code)))
            it = QTableWidgetItem(row.kid)
            if not row.fresh:
                it.setToolTip("Already has this ID — it keeps it, and its number stays reserved.")
            table.setItem(r, 3, it)
            table.setItem(r, 4, QTableWidgetItem(I.card_name(row.kid, row.name)))
        style.remember_columns(table, "kits.mpcids")
        v.addWidget(table, 1)

        v.addWidget(style.muted(QLabel(
            "A number is never handed out twice and never reused, so these lock. Nothing on the MPC is "
            "touched: the files keep Akai's names until the rename pass.")))

        row = QHBoxLayout()
        row.addStretch(1)
        self.mint_btn = QPushButton(f"Mint {style.plural(len(fresh), 'ID')}")
        self.mint_btn.setDefault(True)
        self.mint_btn.setEnabled(bool(fresh))
        self.mint_btn.clicked.connect(self.accept)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        row.addWidget(self.mint_btn)
        row.addWidget(close)
        v.addLayout(row)


class MpcIdsMixin:
    """`MainWindow.mpc_ids()` — the toolbar action."""

    def mpc_ids(self):
        from sm.kits.ui.mpcgenres_ui import seps_for
        from sm.kits.ui.mpcnorm_ui import places
        found = places()
        record = R.Record(self.root)
        if not record.entries:
            QMessageBox.information(self, "MPC kit IDs",
                                    "The IDs come from the kits in the normalization record, and it is "
                                    "empty.\n\nNormalize some kits in MPC kits… first.")
            return
        words = G.table_for(self.root, genres.SUBS)
        packs = G.packs_table_for(self.root, genres.SUBS)
        self.statusBar().showMessage("Working out the IDs…")

        def work(progress=None):
            # Reading the separators needs the card; without it every pack reads as "-", which is what all
            # twenty of Nigel's declare anyway. So a missing card costs nothing here and is not an error.
            return I.plan(record.entries, words, packs, kitids.Registry(self.root),
                          seps_for(found) if found else {})

        def failed(msg):
            self.statusBar().clearMessage()
            QMessageBox.warning(self, "MPC kit IDs", f"Could not work out the IDs.\n\n{msg}")

        def done(rows):
            self.statusBar().clearMessage()
            if not rows:
                QMessageBox.information(self, "MPC kit IDs",
                                        "No kit has a genre yet, so there is nothing to mint.\n\nSet the "
                                        "genres in MPC genres… first.")
                return
            left = len(record.entries) - len(rows)
            d = MpcIdsDialog(self, rows, left)
            if d.exec() != QDialog.Accepted:
                return
            given = I.mint(record, rows, kitids.Registry(self.root))
            QMessageBox.information(self, "MPC kit IDs",
                                    f"{given:,} minted.\n\nNothing on the MPC was renamed — the files keep "
                                    "Akai's names until the rename pass.")

        run_job(Job(work), done=done, failed=failed)
