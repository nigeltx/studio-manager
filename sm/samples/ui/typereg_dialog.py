"""Settings › Sample types… (1.28): the list of sample types, which is Nigel's to manage.

Nigel, 4 Dec 2026: *It would be ideal if I could manage this list instead of constantly changing the app.*
So this is the one table in Samples that is meant to be typed into, the way Patterns' mapping card is.

The list is saved to Samples\\_Studio Manager\\sample-types.json and takes effect at once; because the type
version is a print of the list (typereg.version), the next scan works out every sample's type again.

Two things make it safe to edit for someone who doesn't code:

* **Preview** runs the edited list over the whole library and says what would land in each type, and what
  would move where. Nothing is saved until OK, so a word can be tried and thrown away.
* A **code that sample IDs have used is locked**. Numbers are never reused, so if HO0046 exists then HO
  belongs to that type for good — otherwise two different sounds would answer to one ID.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
                               QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from sm.samples.library import typereg
from sm.ui import style

COLS = ["Type", "Code", "Where", "Words that name it", "Short forms", "Words that mean it isn't one",
        "In the library"]
WORD_COLS = {3: "words", 4: "short", 5: "no"}
AMBER = QColor("#8a5a00")


class SampleTypesDialog(QDialog):
    """OK saves the list and applies it. `retype` is True afterwards when the list actually changed, which
    is the window's cue to offer a rescan."""

    def __init__(self, parent, db=None, library_root: str = ""):
        super().__init__(parent)
        self.db = db
        self.library_root = library_root
        self.retype = False
        self.before = [typereg.copy_of(t) for t in typereg.TYPES]
        self.in_use = {}
        self._paths = None
        try:
            self.in_use = db.codes_in_use() if db is not None else {}
        except Exception:
            self.in_use = {}
        self.setWindowTitle("Sample types")
        self.resize(1180, 760)
        v = QVBoxLayout(self)
        lb = QLabel(
            "The types a sample can be, and the words that put it in one. <b>The order matters:</b> a "
            "sample's name is checked against this list from the top, and the first type whose words match "
            "wins — so a narrow type has to sit <i>above</i> the broad one it came out of. That is why "
            "Rumble is above Kick (every sub kick is also a kick) and Double bass is above Bass. The left "
            "pane and Set type… show the list in this order too.<br><br>"
            "<b>Words</b> are plain — no patterns. “sub kick” matches subkick, Sub_Kick and sub-kicks. "
            "<b>Short forms</b> work the same but lose to a spelled-out word, so HHC_Synth_Stab is a stab "
            "while CHH_01 is still a closed hat. <b>Words that mean it isn't one</b> rule a type out: "
            "“bass drum” is in Bass's, which is why a bass drum is a kick.<br><br>"
            "Separate words with commas. <b>Press Preview</b> to see what the edited list would do to the "
            "library before you keep it.")
        lb.setWordWrap(True)
        v.addWidget(lb)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeaderItem(1).setToolTip(
            "Two capitals; it starts every sample ID of this type (HO0046 Fun Hat). Locked once IDs use it.")
        self.table.horizontalHeaderItem(6).setToolTip("Filled in by Preview.")
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                                   | QAbstractItemView.AnyKeyPressed)
        style.table(self.table, stretch_last=False)
        for t in self.before:
            self._add_row(t)
        for c, w in ((0, 130), (1, 60), (2, 90), (3, 330), (4, 180), (5, 190), (6, 100)):
            self.table.setColumnWidth(c, w)
        self.table.itemSelectionChanged.connect(self._sel)
        self.table.itemChanged.connect(self._changed)
        v.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.add_b = QPushButton("Add type")
        self.add_b.clicked.connect(self._add)
        self.up_b, self.down_b = QPushButton("Move up"), QPushButton("Move down")
        self.up_b.clicked.connect(lambda: self._move(-1))
        self.down_b.clicked.connect(lambda: self._move(1))
        self.rm_b = QPushButton("Remove")
        self.rm_b.clicked.connect(self._remove)
        self.prev_b = QPushButton("Preview")
        self.prev_b.setToolTip("Count what the edited list would put in each type, over the whole library")
        self.prev_b.clicked.connect(self._preview)
        self.reset_b = QPushButton("Back to the built-in list")
        self.reset_b.clicked.connect(self._reset)
        for b in (self.add_b, self.up_b, self.down_b, self.rm_b, self.prev_b):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(self.reset_b)
        v.addLayout(row)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setMaximumHeight(170)
        self.out.setPlaceholderText("Preview puts what would change here.")
        v.addWidget(self.out)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        if self.table.rowCount():
            self.table.setCurrentCell(0, 0)
        self._sel()
        self._warn()

    # -------------------------------------------------------------------------------------------- the table
    def _add_row(self, t: dict, at: int | None = None):
        r = self.table.rowCount() if at is None else at
        self.table.insertRow(r)
        locked = t.get("code") in self.in_use
        cells = [t.get("name", ""), t.get("code", ""), None,
                 ", ".join(t.get("words") or []), ", ".join(t.get("short") or []),
                 ", ".join(t.get("no") or []), ""]
        for j, text in enumerate(cells):
            if j == 2:
                continue
            it = QTableWidgetItem(text)
            if j in WORD_COLS and text:
                it.setToolTip(text.replace(", ", "\n"))     # the column is never wide enough for a long list
            if j == 6:
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if j == 1 and locked:
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setToolTip(f"Locked: {self.in_use[t['code']]} already have an ID starting {t['code']}, "
                              f"and a number is never given out twice.")
            if j == 0 and t.get("voice"):
                it.setToolTip(f"This is the {t['voice']} in the DRUMS-2 standard, so it can't be removed.")
            self.table.setItem(r, j, it)
        box = QComboBox()
        box.addItems(typereg.GROUPS)
        box.setCurrentText(t.get("group") or typereg.SOUNDS_GROUP)
        box.setToolTip("Which half of the left pane and of Set type… it sits in")
        box.currentIndexChanged.connect(self._warn)
        self.table.setCellWidget(r, 2, box)
        self.table.item(r, 0).setData(Qt.UserRole, t.get("voice") or "")
        self.table.item(r, 0).setData(Qt.UserRole + 1, t.get("label") or "")
        self.table.item(r, 0).setData(Qt.UserRole + 2, t.get("folder") or "")
        return r

    def _cell(self, r, j) -> str:
        it = self.table.item(r, j)
        return (it.text() if it else "").strip()

    def table_now(self) -> list[dict]:
        out = []
        for r in range(self.table.rowCount()):
            name = self._cell(r, 0)
            if not name and not self._cell(r, 1):
                continue
            box = self.table.cellWidget(r, 2)
            lists = {key: [w.strip() for w in self._cell(r, c).split(",") if w.strip()]
                     for c, key in WORD_COLS.items()}
            it = self.table.item(r, 0)
            out.append(typereg._t(name, self._cell(r, 1).upper(),
                                  box.currentText() if box else typereg.SOUNDS_GROUP,
                                  lists["words"], lists["short"], lists["no"],
                                  it.data(Qt.UserRole + 1) or "", it.data(Qt.UserRole) or "",
                                  it.data(Qt.UserRole + 2) or ""))
        return out

    def _row_locked(self, r) -> bool:
        it = self.table.item(r, 1)
        return bool(it) and not (it.flags() & Qt.ItemIsEditable)

    def _row_tied(self, r) -> bool:
        it = self.table.item(r, 0)
        return bool(it) and bool(it.data(Qt.UserRole))

    def _sel(self):
        r = self.table.currentRow()
        ok = r >= 0 and bool(self.table.selectedItems())
        self.rm_b.setEnabled(ok and not self._row_tied(r))
        self.up_b.setEnabled(ok and r > 0)
        self.down_b.setEnabled(ok and r < self.table.rowCount() - 1)

    def _changed(self, *_):
        self._warn()

    def _add(self):
        r = self._add_row(typereg._t("", "", typereg.SOUNDS_GROUP, []), at=max(0, self.table.currentRow() + 1))
        self.table.setCurrentCell(r, 0)
        self.table.editItem(self.table.item(r, 0))

    def _remove(self):
        r = self.table.currentRow()
        if r < 0 or self._row_tied(r):
            return
        name, code = self._cell(r, 0), self._cell(r, 1)
        if code in self.in_use:
            if QMessageBox.question(
                    self, "Sample types",
                    f"{self.in_use[code]} already have an ID starting {code}.\n\nRemoving {name} doesn't "
                    f"change those IDs, and {code} stays reserved so the numbers are never given out "
                    f"again — but every sample now filed as {name} will be worked out afresh and most "
                    f"will end up somewhere else.\n\nRemove it?") != QMessageBox.Yes:
                return
        self.table.removeRow(r)
        self._sel()
        self._warn()

    def _move(self, step):
        r = self.table.currentRow()
        t = r + step
        if r < 0 or not 0 <= t < self.table.rowCount():
            return
        row = self.table_now()[r] if r < len(self.table_now()) else None
        items = [self.table.takeItem(r, j) for j in range(self.table.columnCount())]
        group = self.table.cellWidget(r, 2)
        text = group.currentText() if group else typereg.SOUNDS_GROUP
        self.table.removeRow(r)
        self.table.insertRow(t)
        for j, it in enumerate(items):
            if it is not None:
                self.table.setItem(t, j, it)
        box = QComboBox()
        box.addItems(typereg.GROUPS)
        box.setCurrentText(text)
        box.currentIndexChanged.connect(self._warn)
        self.table.setCellWidget(t, 2, box)
        self.table.setCurrentCell(t, 0)
        _ = row
        self._warn()

    def _reset(self):
        if QMessageBox.question(self, "Sample types",
                                "Put the whole list back to the one the app ships with?\n\n"
                                "Anything you have added, reworded or reordered here is lost.") != QMessageBox.Yes:
            return
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for t in typereg.DEFAULT_TYPES:
            self._add_row(typereg.copy_of(t))
        self.table.blockSignals(False)
        self._sel()
        self._warn()

    # ------------------------------------------------------------------------------------- warnings, preview
    def _warn(self, *_):
        table = self.table_now()
        bad = typereg.check(table, self.in_use, self.before)
        soft = typereg.warnings(table)
        if bad:
            self.note.setText("<b>Has to be fixed before this can be kept:</b><br>• " + "<br>• ".join(bad))
            self.note.setStyleSheet("color:#8b1a1a")
        elif soft:
            self.note.setText("<b>Worth a look:</b><br>• " + "<br>• ".join(soft))
            self.note.setStyleSheet(f"color:{AMBER.name()}")
        else:
            self.note.setText(f"{len(table)} types. Preview says what this would do to the library.")
            self.note.setStyleSheet("")

    def _preview(self):
        table = self.table_now()
        bad = typereg.check(table, self.in_use, self.before)
        if bad:
            QMessageBox.warning(self, "Sample types", "\n".join(bad))
            return
        if self.db is None:
            self.out.setPlainText("No library is open, so there is nothing to count.")
            return
        if self._paths is None:
            try:
                self._paths = self.db.paths_for_preview()
            except Exception as e:                    # a half-built or locked database is not worth a crash
                self.out.setPlainText(f"Couldn't read the library: {e}")
                return
        if not self._paths:
            self.out.setPlainText("The library has no samples yet.")
            return
        from sm.samples.library import types as T
        import collections
        now = [typereg.copy_of(t) for t in typereg.TYPES]
        try:
            typereg.apply(now)
            was = {}
            for rel, secs in self._paths:
                was[rel] = (T.guess(rel, secs)[0] or [typereg.UNKNOWN])[0]
            typereg.apply(table)
            counts, moves = collections.Counter(), collections.Counter()
            for rel, secs in self._paths:
                n = (T.guess(rel, secs)[0] or [typereg.UNKNOWN])[0]
                counts[n] += 1
                if n != was[rel]:
                    moves[f"{was[rel]} → {n}"] += 1
        finally:
            typereg.apply(now)
        self.table.blockSignals(True)
        for r in range(self.table.rowCount()):
            name = self._cell(r, 0)
            it = self.table.item(r, 6)
            if it is not None:
                n = counts.get(name, 0)
                it.setText(f"{n:,}" if n else "—")
                it.setForeground(AMBER if not n else QColor())
                it.setToolTip("" if n else "Nothing in the library would land here on its own.")
        self.table.blockSignals(False)
        total = sum(moves.values())
        lines = [f"{total:,} of {len(self._paths):,} samples would change type." if total
                 else f"Nothing would change for any of the {len(self._paths):,} samples in the library."]
        for k, v in moves.most_common(25):
            lines.append(f"   {v:>7,}  {k}")
        if len(moves) > 25:
            lines.append(f"   … and {len(moves) - 25} more kinds of move")
        empty = [self._cell(r, 0) for r in range(self.table.rowCount())
                 if (self.table.item(r, 6) and self.table.item(r, 6).text() == "—")]
        if empty:
            lines += ["", "Nothing would land in: " + ", ".join(x for x in empty if x)
                      + ".  That is fine for a type you are going to fill by hand with Set type…."]
        self.out.setPlainText("\n".join(lines))

    # ------------------------------------------------------------------------------------------------- keep
    def _ok(self):
        table = self.table_now()
        bad = typereg.check(table, self.in_use, self.before)
        if bad:
            QMessageBox.warning(self, "Sample types", "\n".join(bad))
            return
        soft = typereg.warnings(table)
        if soft and QMessageBox.question(
                self, "Sample types", "\n".join(soft) + "\n\nKeep the list anyway?") != QMessageBox.Yes:
            return
        same = ([(t["name"], t["code"], t["group"], t["words"], t["short"], t["no"]) for t in table]
                == [(t["name"], t["code"], t["group"], t["words"], t["short"], t["no"]) for t in self.before])
        typereg.apply(table)
        if self.library_root:
            try:
                typereg.save(typereg.path_in(self.library_root), typereg.TYPES)
            except OSError as e:
                QMessageBox.warning(self, "Sample types",
                                    f"The list is in use, but it couldn't be saved to the library:\n{e}\n\n"
                                    f"It will go back to the old one when the app restarts.")
        self.retype = not same
        self.accept()
