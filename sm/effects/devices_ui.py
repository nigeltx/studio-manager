"""Settings › Effects — devices… (1.62, spec 30.8). The device list is Nigel's: a new pedal, or a correction to one
of the four built in, is a definition saved to Effects\\_Studio Manager\\Devices\\<code>.json, which wins over the
built-in for its code. No release needed.

Adding a control to a device adds it, not noted, to every setting of that device (a missing value IS not noted).
Removing one hides it; its values stay in the setting files, so putting it back loses nothing."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from sm.effects import devices as DV
from sm.effects import library as L
from sm.ui import style

COLS = ["Name", "Kind", "Positions", "Unit", "Group", "How to reach it", "MIDI CC"]
HELP = (f"Kind is one of {', '.join(DV.KINDS)}. A switch lists its positions separated by commas. Group is one of "
        f"{', '.join(g for g in DV.GROUPS if not g.startswith('fx') and g not in ('channels', 'outputs', 'scene'))}"
        ". The MIDI CC is kept for later — nothing is sent.")


class DevicesDialog(QDialog):
    def __init__(self, parent, studio_root: str):
        super().__init__(parent)
        self.setWindowTitle("Effects — devices")
        self.resize(1100, 680)
        self.root = L.effects_root(studio_root)
        self.devices, problems = DV.load(self.root, with_retired=True)
        self.dev = None
        self.retired_changed = False
        v = QVBoxLayout(self)
        if problems:
            v.addWidget(QLabel("⚠ " + "; ".join(problems)))
        h = QHBoxLayout()
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._show)
        left.addWidget(self.list)
        nb = QPushButton("New device…")
        nb.clicked.connect(self._new)
        left.addWidget(nb)
        self.retire = QPushButton("Retire")          # 1.69 (spec 33.5): out of use, every setting kept
        self.retire.clicked.connect(self._retire)
        left.addWidget(self.retire)
        h.addLayout(left, 1)
        right = QVBoxLayout()
        form = QFormLayout()
        self.name, self.code, self.role, self.patched, self.note = (QLineEdit() for _ in range(5))
        self.code.setMaxLength(2)
        self.code.setToolTip("Two capital letters. It starts every ID: MR004. It can't change once settings use it")
        for lab, w in (("Name", self.name), ("Code", self.code), ("Role", self.role), ("Patched", self.patched),
                       ("Note", self.note)):
            form.addRow(lab, w)
        right.addLayout(form)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        style.table(self.table)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed |
                                   QAbstractItemView.AnyKeyPressed)
        right.addWidget(self.table, 1)
        row = QHBoxLayout()
        for text, fn in (("Add control", self._add), ("Add left and right…", self._add_lr),
                         ("Remove control", self._remove), ("Move up", lambda: self._move(-1)),
                         ("Move down", lambda: self._move(1))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        right.addLayout(row)
        hl = style.muted(QLabel(HELP))
        hl.setWordWrap(True)
        right.addWidget(hl)
        w = QWidget()
        w.setLayout(right)
        h.addWidget(w, 4)
        v.addLayout(h, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Save).setText("Save device")
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._fill_list()

    def _fill_list(self, code=None):
        self.list.blockSignals(True)
        self.list.clear()
        pick = 0
        for i, d in enumerate(self.devices):
            it = QListWidgetItem(f"{d.name} ({d.code})" + ("" if d.builtin else " · yours")
                                 + (" · retired" if d.code in DV.retired(self.root) else ""))
            it.setData(Qt.UserRole, d.code)
            self.list.addItem(it)
            if d.code == code:
                pick = i
        self.list.blockSignals(False)
        if self.devices:
            self.list.setCurrentRow(pick)
            self._show(pick)

    def _show(self, i):
        if i < 0 or i >= len(self.devices):
            return
        d = self.dev = self.devices[i]
        self.retire.setText("Bring back" if d.code in DV.retired(self.root) else "Retire")
        self.name.setText(d.name)
        self.code.setText(d.code)
        self.code.setReadOnly(d.builtin)
        self.role.setText(d.role)
        self.patched.setText(d.patched)
        self.note.setText(d.note)
        self.table.setRowCount(0)
        for c in d.controls:
            self._row(c)

    def _row(self, c, at=None):
        r = self.table.rowCount() if at is None else at
        self.table.insertRow(r)
        vals = [c.get("name", ""), c.get("kind", "knob"), ", ".join(c.get("positions") or []), c.get("unit", ""),
                c.get("group", "panel"), c.get("reach", ""), "" if c.get("cc") is None else json.dumps(c["cc"])]
        for j, val in enumerate(vals):
            it = QTableWidgetItem(str(val))
            if j == 0:
                it.setData(Qt.UserRole, c)            # keeps what isn't shown: key, `when`, `grid`
            self.table.setItem(r, j, it)

    def _add(self):
        self._row({"name": "", "kind": "knob", "group": "panel"}, self.table.currentRow() + 1
                  if self.table.currentRow() >= 0 else None)

    def _add_lr(self):
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "Left and right", "The control's name (it gets an L and an R):")
        if ok and name.strip():
            for side in ("L", "R"):
                self._row({"name": f"{name.strip()} {side}", "kind": "knob", "group": "panel"})

    def _remove(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)

    def _move(self, by):
        r = self.table.currentRow()
        to = r + by
        if r < 0 or to < 0 or to >= self.table.rowCount():
            return
        rows = [self._read_row(i) for i in range(self.table.rowCount())]
        rows[r], rows[to] = rows[to], rows[r]
        self.table.setRowCount(0)
        for c in rows:
            self._row(c)
        self.table.setCurrentCell(to, 0)

    def _read_row(self, r) -> dict:
        def t(j):
            it = self.table.item(r, j)
            return (it.text() if it else "").strip()
        old = dict((self.table.item(r, 0).data(Qt.UserRole) or {}) if self.table.item(r, 0) else {})
        name = t(0)
        if old.get("key") == old.get("name") or not old.get("key"):
            old.pop("key", None)                 # a renamed control takes its new name as its key
        c = {**old, "name": name, "kind": t(1) or "knob", "group": t(4) or "panel"}
        pos = [p.strip() for p in t(2).split(",") if p.strip()]
        if pos:
            c["positions"] = pos
        else:
            c.pop("positions", None)
        for k, j in (("unit", 3), ("reach", 5)):
            if t(j):
                c[k] = t(j)
            else:
                c.pop(k, None)
        cc = t(6)
        if cc:
            try:
                c["cc"] = json.loads(cc)
            except ValueError:
                c["cc"] = cc
        else:
            c.pop("cc", None)
        return c

    def _new(self):
        d = DV.Device({"device": "New pedal", "code": "", "role": "other", "controls": []})
        self.devices.append(d)
        self._fill_list(d.code)
        self.list.setCurrentRow(len(self.devices) - 1)
        self.code.setReadOnly(False)

    def _save(self):
        if self.dev is None:
            return
        controls = [self._read_row(r) for r in range(self.table.rowCount()) if self._read_row(r)["name"]]
        data = dict(self.dev.d)
        data.update({"device": self.name.text().strip(), "code": self.code.text().strip().upper(),
                     "role": self.role.text().strip() or "other", "patched": self.patched.text().strip(),
                     "note": self.note.text().strip(), "controls": controls})
        dev = DV.Device(data)
        why = DV.check(dev)
        if why:
            QMessageBox.warning(self, "Effects — devices", f"Not saved: {why}.")
            return
        taken = [d for d in self.devices if d.code == dev.code and d is not self.dev]
        if taken:
            QMessageBox.warning(self, "Effects — devices", f"{dev.code} is already {taken[0].name}'s code.")
            return
        try:
            DV.save_user(self.root, dev)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Effects — devices", f"Not saved: {e}")
            return
        self.devices, _ = DV.load(self.root, with_retired=True)
        self._fill_list(dev.code)

    def _retire(self):
        d = self.dev
        if d is None:
            return
        back = d.code in DV.retired(self.root)
        if not back and QMessageBox.question(
                self, "Effects — devices",
                f"Retire the {d.name}? It leaves the song cards, the Effects list and the song sheet. Its studio "
                "default, your settings and every song's copy stay on Drive, and Bring back puts them all back."
        ) != QMessageBox.Yes:
            return
        DV.set_retired(self.root, d.code, not back)
        self.retired_changed = True
        self._fill_list(d.code)
