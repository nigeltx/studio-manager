"""The page for a Take 5 patch Claude wrote, and Randomize (1.18, spec 23.4 to 23.6).

Shaped like the Sub 37's page, with one difference that runs through all of it: a Take 5 Program Data Dump
carries its own bank and program, so the app writes to the slot picked HERE. The Sub 37's page has to ask which
preset is selected on the synth and name back what it read, because nothing the Sub 37 sends says which slot it
is sitting on. Here the read-back is addressed by number, so "Check it stored" is not a separate act of faith.

U16-16 holds Basic Program and is never offered: it is the base every built program starts from.
"""
from __future__ import annotations

import json
import logging
import os

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from sm.ui import style

from ..library import take5 as T
from ..library import take5random as R
from ..library import take5send as W
from ..library.formats import FormatError
from ..library.take5_params import EXCLUDED, GROUPS, PARAMS

log = logging.getLogger("sm.patches.take5")

# Every user slot except the one holding Basic Program.
SLOTS = [T.slot_label(b, s) for b in range(1, T.BANKS + 1) for s in range(1, T.PER_BANK + 1)
         if (b, s) != W.INIT_SLOT]
DEFAULT_SLOT = T.slot_label(*W.SONG_FROM)


def value_text(name: str, given) -> str:
    """A value in words: the number, and what fraction of its own stored range that is, because 0 to 254 means
    nothing to anybody until you know the top."""
    k = PARAMS.get(name)
    try:
        n = int(given)
    except (TypeError, ValueError):
        return str(given)
    if k is None:
        return f"{n} — not written"
    kind, _where, lo, hi = k
    if kind == "bit":
        return "on" if n else "off"
    if hi <= 16:
        return str(n)
    pct = 0 if hi == lo else round((n - lo) * 100 / (hi - lo))
    return f"{n}  ({pct}%)"


class Take5Page(QWidget):
    """One Take 5 patch Claude wrote: what the recipe says, and the things you can do with it."""

    changed = Signal()

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.recipe: T.Recipe | None = None
        self.path = ""
        self.last = None                      # the result of the last write, for Put it back and Check
        v = QVBoxLayout(self)
        self.title = style.title(QLabel())
        v.addWidget(self.title)
        self.sub = style.muted(QLabel())
        v.addWidget(self.sub)
        self.feel = QLabel()
        self.feel.setWordWrap(True)
        v.addWidget(self.feel)
        row = QHBoxLayout()
        self.slot = QComboBox()
        self.slot.addItems(SLOTS)
        self.slot.setCurrentText(DEFAULT_SLOT)
        row.addWidget(QLabel("Write it to:"))
        row.addWidget(self.slot)
        self.read_btn = QPushButton("What's in it?")
        self.hear_btn = QPushButton("Audition")
        self.build_btn = QPushButton("Build from the recipe")
        self.check_btn = QPushButton("Check it stored")
        self.back_btn = QPushButton("Put it back")
        for b in (self.read_btn, self.hear_btn, self.build_btn, self.check_btn, self.back_btn):
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.note = QLabel()
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        self.table = QTableWidget(0, 3)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)   # a report, not a grid
        self.table.setHorizontalHeaderLabels(["Group", "Parameter", "Value"])
        style.table(self.table)
        v.addWidget(self.table, 1)
        self.read_btn.clicked.connect(self.read_slot)
        self.hear_btn.clicked.connect(self.audition)
        self.build_btn.clicked.connect(self.build)
        self.check_btn.clicked.connect(self.check)
        self.back_btn.clicked.connect(self.put_back)
        self.back_btn.setEnabled(False)
        self.check_btn.setEnabled(False)

    # ------------------------------------------------------------------ showing one
    def show_recipe(self, path: str):
        self.path = path
        self.last = None
        self.back_btn.setEnabled(False)
        self.check_btn.setEnabled(False)
        try:
            self.recipe = T.read_recipe(path)
        except (OSError, ValueError, json.JSONDecodeError) as e:
            self.recipe = None
            self.title.setText(os.path.basename(path))
            self.sub.setText("")
            self.feel.setText(f"This recipe can't be read: {e}")
            self.table.setRowCount(0)
            return
        self.show_values(self.recipe)

    def show_values(self, r: T.Recipe):
        self.recipe = r
        self.title.setText(r.label or "Take 5 preset")
        self.sub.setText(f"Take 5 · {r.type or 'type not set'} · revision {r.revision} · "
                         f"{style.plural(len(r.values), 'parameter')} set"
                         + (f" · made {r.made}" if r.made else ""))
        self.feel.setText(r.for_)
        bad = r.check()
        left = r.excluded()
        notes = []
        if bad:
            notes.append("This recipe won't build yet: " + "; ".join(bad))
        if left:
            notes.append("Not written, because the bench test could not establish their bytes: "
                         + ", ".join(sorted(left)) + ".")
        self.note.setText(" ".join(notes))
        self.build_btn.setEnabled(not bad)
        self.hear_btn.setEnabled(not bad)
        # grouped the way the synth's own panel is, and in that order — GROUPS runs oscillators, mixer, filter,
        # envelopes, LFOs and so on, which is how the panel reads. Sorting by the group's NAME would put
        # Effects first and Oscillator 1 seventh, which is no order at all.
        where = {n: (i, g) for i, (g, names) in enumerate(GROUPS) for n in names}
        rows = sorted(r.values.items(), key=lambda kv: (where.get(kv[0], (len(GROUPS), "—"))[0], kv[0]))
        self.table.setRowCount(len(rows))
        for i, (k, val) in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(where.get(k, (0, "—"))[1]))
            self.table.setItem(i, 1, QTableWidgetItem(k))
            it = QTableWidgetItem(value_text(k, val))
            if k in EXCLUDED:
                it.setToolTip("The bench test could not establish this one's byte, so it is left rather than "
                              "guessed at: " + EXCLUDED[k])
            elif k not in PARAMS:
                it.setToolTip("Not one of the Take 5's parameters, so it will be left rather than guessed at")
            self.table.setItem(i, 2, it)
        self.table.resizeColumnToContents(0)
        self.table.resizeColumnToContents(1)

    # ------------------------------------------------------------------ the synth
    def _dev(self):
        dev = self.session.device("take5") if hasattr(self.session, "device") else None
        if dev is None:
            QMessageBox.information(self, "Take 5", "The Take 5 isn't connected. Check it is on and plugged in "
                                                    "over USB, then try again.")
        return dev

    def _slot(self) -> tuple[int, int]:
        return T.slot_number(self.slot.currentText())

    def read_slot(self):
        dev = self._dev()
        if dev is None:
            return
        b, s = self._slot()
        try:
            got = W.read_slot(dev, b, s)
        except W.Take5Error as e:
            self.note.setText(str(e))
            return
        self.note.setText(f"{T.slot_label(b, s)} holds “{got['name']}”. Building will keep it, and Put it back "
                          "restores it.")

    def audition(self):
        dev, r = self._dev(), self.recipe
        if dev is None or r is None:
            return
        try:
            msg, left = r.program()
        except FormatError as e:
            self.note.setText(str(e))
            return
        W.audition(dev, msg)
        self.note.setText(f"“{r.name}” is in the edit buffer — play it. No slot has been touched."
                          + (f" Left: {', '.join(left)}." if left else ""))

    def build(self):
        dev, r = self._dev(), self.recipe
        if dev is None or r is None:
            return
        b, s = self._slot()
        try:
            there = W.read_slot(dev, b, s)
        except W.Take5Error as e:
            self.note.setText(str(e))
            return
        ok = QMessageBox.question(
            self, "Build from the recipe",
            f"<b>{r.label}</b> will be written to <b>{T.slot_label(b, s)}</b>, which holds "
            f"<b>{there['name']}</b>.<br><br>What is there now is kept, and <b>Put it back</b> restores it.",
            QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Cancel)
        if ok != QMessageBox.Ok:
            return
        try:
            res = W.build_and_send(dev, r, b, s)
        except (FormatError, W.Take5Error) as e:
            self.note.setText(str(e))
            return
        res["slot"] = (b, s)
        self.last = res
        self.back_btn.setEnabled(True)
        self.check_btn.setEnabled(res["ok"])
        note = res["note"]
        if res.get("left"):
            note += f" Left, because the map doesn't have them: {', '.join(res['left'])}."
        self.note.setText(note)
        log.info("Take 5 build %s into %s: %s", r.label, T.slot_label(b, s), res["note"])
        self.changed.emit()

    def check(self):
        dev = self._dev()
        if dev is None or not self.last:
            return
        b, s = self.last["slot"]
        try:
            got = W.check_stored(dev, b, s, self.last["sent"])
        except W.Take5Error as e:
            self.note.setText(str(e))
            return
        self.note.setText(f"{got['note']} It reads “{got['name']}”.")

    def put_back(self):
        dev = self._dev()
        if dev is None or not self.last:
            return
        b, s = self.last["slot"]
        try:
            res = W.put_back(dev, b, s, self.last["backup"])
        except W.Take5Error as e:
            self.note.setText(str(e))
            return
        name = T.name_get(T.data_of(self.last["backup"]))
        self.note.setText(f"“{name}” is back in {T.slot_label(b, s)}. {res['note']}")
        self.back_btn.setEnabled(False)
        self.check_btn.setEnabled(False)
        log.info("Take 5 put back %s into %s", name, T.slot_label(b, s))
        self.changed.emit()


class Take5RandomDialog(QDialog):
    """Randomize (1.18). Press it until something is interesting; keep the one that is.

    Everything here goes to the edit buffer, which stores nothing, so there is no cost to pressing again and
    nothing to undo. Keeping one is a separate, deliberate step."""

    def __init__(self, parent, session, root="", next_id=None, db=None):
        super().__init__(parent)
        self.setWindowTitle("Randomize — Take 5")
        self.session, self.root, self.next_id, self.db = session, root, next_id, db
        self.recipe: T.Recipe | None = None
        v = QVBoxLayout(self)
        v.addWidget(QLabel("A program made at random, in the edit buffer only. Nothing is stored on the synth "
                           "until you keep it."))
        f = QFormLayout()
        self.kind = QComboBox()
        self.kind.addItems([k.title() for k in R.KINDS])
        f.addRow("Aim at", self.kind)
        self.wild = QSpinBox()
        self.wild.setRange(R.WILD_MIN, R.WILD_MAX)
        self.wild.setValue(R.WILD_DEFAULT)
        self.wild.setToolTip("1 nudges a playable program; 5 takes anything the synth stores.")
        f.addRow("How wild", self.wild)
        v.addLayout(f)
        v.addWidget(style.muted(QLabel("Hold still (left exactly as Basic Program has them):")))
        hold = QHBoxLayout()
        self.keep = {}
        for part in R.PARTS:
            cb = QCheckBox(part)
            self.keep[part] = cb
            hold.addWidget(cb)
        hold.addStretch(1)
        v.addLayout(hold)
        row = QHBoxLayout()
        self.roll_btn = QPushButton("Roll")
        self.keep_btn = QPushButton("Keep…")
        self.keep_btn.setEnabled(False)
        row.addWidget(self.roll_btn)
        row.addWidget(self.keep_btn)
        row.addStretch(1)
        v.addLayout(row)
        self.note = QLabel()
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        self.table = QTableWidget(0, 2)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)   # a report, not a grid
        self.table.setHorizontalHeaderLabels(["Parameter", "Value"])
        style.table(self.table)
        v.addWidget(self.table, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.roll_btn.clicked.connect(self.roll)
        self.keep_btn.clicked.connect(self.keep_it)
        self.resize(640, 560)

    def _dev(self):
        dev = self.session.device("take5") if hasattr(self.session, "device") else None
        if dev is None:
            QMessageBox.information(self, "Take 5", "The Take 5 isn't connected.")
        return dev

    def roll(self):
        kind = self.kind.currentText().lower()
        held = tuple(p for p, cb in self.keep.items() if cb.isChecked())
        self.recipe = R.recipe(kind, self.wild.value(), rid=self.next_id or "", keep=held)
        r = self.recipe
        rows = sorted(r.values.items())
        self.table.setRowCount(len(rows))
        for i, (k, val) in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(k))
            self.table.setItem(i, 1, QTableWidgetItem(value_text(k, val)))
        self.table.resizeColumnToContents(0)
        dev = self.session.device("take5") if hasattr(self.session, "device") else None
        if dev is None:
            self.note.setText(f"“{r.name}” — {style.plural(len(r.values), 'parameter')} set. The Take 5 isn't "
                              "connected, so there is nothing to hear yet.")
        else:
            try:
                msg, _ = r.program()
                W.audition(dev, msg)
                self.note.setText(f"“{r.name}” is in the edit buffer — play it. Roll again, or keep it.")
            except FormatError as e:
                self.note.setText(str(e))
                return
        self.keep_btn.setEnabled(True)

    def keep_it(self):
        if self.recipe is None:
            return
        self.accept()


__all__ = ["DEFAULT_SLOT", "SLOTS", "Take5Page", "Take5RandomDialog", "value_text"]
