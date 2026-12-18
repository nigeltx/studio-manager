"""Request a patch, and the page for one Claude wrote (1.10, spec 20.4 and 20.6).

The page is where a recipe becomes a sound on the synth. Everything on it is shaped by one fact: a stored-preset
message goes into whichever preset is SELECTED on the Sub 37, and nothing the synth sends says which one that is.
So the slot is asked for, the sound that is in it is read and named back to you before anything is written, and
what was there is kept so Put it back is one press.
"""
from __future__ import annotations

import json
import logging
import os
import time

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from sm.ui import style

from ..library import patchrequest as request
from ..library import sub37 as S
from ..library import sub37send as W
from ..library.formats import SYNTH_LABEL, FormatError

log = logging.getLogger("sm.patches.sub37")

SLOTS = [W.slot_label(n) for n in range(256)]


class RequestPatchDialog(QDialog):
    """Spec Table 20.4. Copy puts the request on the clipboard to paste into the Music Studio chat."""

    def __init__(self, parent, next_id=None, songs=(), ptype="Bass", revise="", patches=()):
        super().__init__(parent)
        self.next_id = next_id                 # type -> the next free patch ID, from the registry
        self.setWindowTitle("Request a preset")
        self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        intro = QLabel("Fill in what matters; leave the rest and Claude chooses. <b>Copy</b> puts the request on "
                       "the clipboard — paste it into the Music Studio chat.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        form = QFormLayout()
        self.kind = QComboBox()
        self.kind.addItem("A new preset", "")
        for p in patches:
            self.kind.addItem(f"Revise {p}", p)
        form.addRow("Request", self.kind)
        self.synth = QComboBox()
        for key in request.SYNTHS:                      # 1.18: the Take 5 joins the Sub 37
            self.synth.addItem(SYNTH_LABEL.get(key, key), key)
        form.addRow("Synth", self.synth)
        self.type = QComboBox()
        self.type.addItems(request.TYPES)
        if isinstance(ptype, str) and ptype in request.TYPES:
            self.type.setCurrentText(ptype)             # anything else (a bool from a signal) keeps the first
        form.addRow("Type", self.type)
        self.character = QLineEdit()
        self.character.setPlaceholderText("dark, rubbery, short decay, a little drive")
        form.addRow("Character", self.character)
        self.must = QLineEdit()
        self.must.setPlaceholderText("sits under a 145 BPM goa kick; no sub below 40 Hz")
        form.addRow("It has to", self.must)
        self.playing = QLineEdit()
        self.playing.setPlaceholderText("mono, held notes, mod wheel opens the filter")
        form.addRow("Playing", self.playing)
        self.song = QComboBox()
        self.song.addItem("Not for one song — a library preset", "")
        for sid, label in songs:
            self.song.addItem(label, sid)
        form.addRow("For a song", self.song)
        self.slot = QComboBox()
        self.slot.addItem("I'll choose at the synth", None)
        self.slot.addItems(SLOTS)
        form.addRow("Slot I'll select", self.slot)
        self.revise = QLineEdit()
        self.revise.setPlaceholderText("e.g. less resonance, slower attack")
        form.addRow("What to change", self.revise)
        self.id_lbl = QLabel()
        form.addRow("ID to use", self.id_lbl)
        v.addLayout(form)
        v.addWidget(QLabel("Anything else"))
        self.extra = QPlainTextEdit()
        self.extra.setMaximumHeight(60)
        v.addWidget(self.extra)
        v.addWidget(QLabel("The request"))
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setMinimumHeight(140)
        v.addWidget(self.out)
        self.said = style.muted(QLabel(""))
        v.addWidget(self.said)
        bb = QDialogButtonBox()
        copy = bb.addButton("Copy", QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Close)
        copy.clicked.connect(self.copy)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        for w in (self.character, self.must, self.playing, self.revise):
            w.textChanged.connect(self._update)
        for w in (self.kind, self.synth, self.type, self.song, self.slot):
            w.currentIndexChanged.connect(self._update)
        self.extra.textChanged.connect(self._update)
        if revise:
            self.kind.setCurrentIndex(max(0, self.kind.findData(revise)))
        self._update()

    def fields(self) -> dict:
        new = not self.kind.currentData()
        pid = self.next_id(self.type.currentText()) if (new and self.next_id) else ""
        slot = None if self.slot.currentIndex() == 0 else self.slot.currentIndex() - 1
        if self.synth.currentData() == "take5":
            # The Take 5 is addressed by slot number, so there is nothing to have selected on the synth and the
            # slot is picked on the patch's page instead (spec 23.5). The request says so and asks for no slot.
            slot = None
        return {"synth": self.synth.currentData(), "type": self.type.currentText(),
                "character": self.character.text(), "must_do": self.must.text(),
                "playing": self.playing.text(), "song": self.song.currentData(), "slot": slot,
                "pid": pid, "revise": self.kind.currentData(), "revise_what": self.revise.text(),
                "extra": self.extra.toPlainText()}

    def _update(self):
        f = self.fields()
        is_sub = f["synth"] == "sub37"
        self.slot.setEnabled(is_sub)
        self.slot.setToolTip("" if is_sub else "The Take 5 is written to a slot you pick on the preset's page, so "
                                               "nothing has to be selected on the synth.")
        self.id_lbl.setText(f["pid"] or ("kept — a revision keeps its ID" if f["revise"] else "—"))
        self.revise.setEnabled(bool(f["revise"]))      # only a revision has anything to change
        self.out.setPlainText(request.build(f))
        self.said.setText("")

    def copy(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.out.toPlainText())
        self.said.setText("Copied — paste it into the Music Studio chat.")


def value_text(name: str, given) -> str:
    """A value in words a person can use: a stepped one by its own name ("3 · 24 dB/Oct"), a full-range one as
    a percentage beside the number, because 0 to 16383 means nothing to anybody."""
    choices = S.CHOICES.get(name)
    try:
        n = int(given)
    except (TypeError, ValueError):
        return str(given)
    if choices:
        return f"{n} \u00b7 {choices[n]}" if 0 <= n < len(choices) else str(n)
    if isinstance(given, str):
        return given
    kind, _where, top = S.PARAMS.get(name, ("", None, 0))
    if kind == "group" and top:
        return f"{n:,} \u00b7 {round(100 * n / top)}%"
    return str(n)


class Sub37Page(QWidget):
    """One Sub 37 patch Claude wrote: what the recipe says, and the four things you can do with it."""

    changed = Signal()

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.recipe: S.Recipe | None = None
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
        self.slot.setCurrentIndex(255)
        row.addWidget(QLabel("The preset I have selected:"))
        row.addWidget(self.slot)
        self.read_btn = QPushButton("What's in it?")
        self.build_btn = QPushButton("Build from the recipe")
        self.hear_btn = QPushButton("Audition")
        self.back_btn = QPushButton("Put it back")
        self.check_btn = QPushButton("Check it stored")
        for b in (self.read_btn, self.hear_btn, self.build_btn, self.check_btn, self.back_btn):
            row.addWidget(b)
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
        self.read_btn.clicked.connect(self.read_slot)
        self.build_btn.clicked.connect(self.build)
        self.hear_btn.clicked.connect(self.audition)
        self.back_btn.clicked.connect(self.put_back)
        self.check_btn.clicked.connect(self.check)
        self.back_btn.setEnabled(False)
        self.check_btn.setEnabled(False)

    # ------------------------------------------------------------------ showing one
    def show_recipe(self, path: str):
        self.path = path
        self.last = None
        self.back_btn.setEnabled(False)
        self.check_btn.setEnabled(False)
        try:
            self.recipe = S.read_recipe(path)
        except (OSError, ValueError, json.JSONDecodeError) as e:
            self.recipe = None
            self.title.setText(os.path.basename(path))
            self.sub.setText("")
            self.feel.setText(f"This recipe can't be read: {e}")
            self.table.setRowCount(0)
            return
        r = self.recipe
        self.title.setText(r.label or os.path.basename(path))
        self.sub.setText(f"Sub 37 · {r.type or 'type not set'} · revision {r.revision} · "
                         f"{style.plural(len(r.values), 'parameter')} set"
                         + (f" · made {r.made}" if r.made else ""))
        self.feel.setText(r.for_)
        bad = r.check()
        self.note.setText("" if not bad else "This recipe won't build yet: " + "; ".join(bad))
        self.build_btn.setEnabled(not bad)
        self.hear_btn.setEnabled(not bad)
        self.table.setRowCount(len(r.values))
        for i, (k, val) in enumerate(sorted(r.values.items())):
            self.table.setItem(i, 0, QTableWidgetItem(k))
            it = QTableWidgetItem(value_text(k, val))
            if k not in S.PARAMS:
                it.setToolTip("Not one of the Sub 37's saved parameters, so it will be left rather than guessed at")
            self.table.setItem(i, 1, it)
        self.table.resizeColumnToContents(0)

    # ------------------------------------------------------------------ the synth
    def _dev(self):
        dev = self.session.device("sub37") if hasattr(self.session, "device") else None
        if dev is None:
            QMessageBox.information(self, "Sub 37", "The Sub 37 isn't connected. Check it is on and plugged in "
                                                    "over USB, then try again.")
        return dev

    def _slot(self) -> int:
        return self.slot.currentIndex()

    def read_slot(self):
        dev = self._dev()
        if dev is None:
            return
        try:
            got = W.read_slot(dev)
        except W.Sub37Error as e:
            self.note.setText(str(e))
            return
        self.note.setText(f"Preset {W.slot_label(self._slot())} is playing “{got['name']}”. If that isn't what "
                          "you expect, the wrong preset is selected — stop here.")

    def audition(self):
        dev, r = self._dev(), self.recipe
        if dev is None or r is None:
            return
        try:
            msg, left = r.preset()
        except FormatError as e:
            self.note.setText(str(e))
            return
        W.audition(dev, msg)
        self.note.setText(f"“{r.name}” is in the edit buffer — play it. Nothing has been stored."
                          + (f" Left: {', '.join(left)}." if left else ""))

    def build(self):
        dev, r = self._dev(), self.recipe
        if dev is None or r is None:
            return
        slot = self._slot()
        try:
            there = W.read_slot(dev)
        except W.Sub37Error as e:
            self.note.setText(str(e))
            return
        ok = QMessageBox.question(
            self, "Build from the recipe",
            f"<b>{r.label}</b> will be stored into preset <b>{W.slot_label(slot)}</b>.<br><br>"
            f"That preset is playing <b>{there['name']}</b> — if that isn't what you expect, the wrong preset is "
            "selected on the synth.<br><br>What is there now is kept, and <b>Put it back</b> restores it.",
            QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Cancel)
        if ok != QMessageBox.Ok:
            return
        try:
            msg, left = r.preset()
            res = W.send_preset(dev, slot, msg)
        except (FormatError, W.Sub37Error) as e:
            self.note.setText(str(e))
            return
        res["slot"] = slot
        res["msg"] = msg
        self.last = res
        self.back_btn.setEnabled(True)
        self.check_btn.setEnabled(res["ok"])
        note = res["note"]
        if left:
            note += f" Left, because the map doesn't have them: {', '.join(left)}."
        if res["ok"]:
            note += " Change preset on the synth and come back, then press Check it stored."
        self.note.setText(note)
        log.info("Sub 37 build %s into %s: %s", r.label, W.slot_label(slot), res["note"])
        self.changed.emit()

    def check(self):
        dev = self._dev()
        if dev is None or not self.last:
            return
        try:
            got = W.check_stored(dev, self.last["msg"])
        except W.Sub37Error as e:
            self.note.setText(str(e))
            return
        self.note.setText(f"{got['note']} It is playing “{got['name']}”.")

    def put_back(self):
        dev = self._dev()
        if dev is None or not self.last:
            return
        try:
            res = W.put_back(dev, self.last["slot"], self.last["backup"])
        except W.Sub37Error as e:
            self.note.setText(str(e))
            return
        name = S.name_get(S.data_of(self.last["backup"]))
        self.note.setText(f"“{name}” is back in preset {W.slot_label(self.last['slot'])}. {res['note']}")
        self.back_btn.setEnabled(False)
        self.check_btn.setEnabled(False)
        log.info("Sub 37 put back %s into %s", name, W.slot_label(self.last["slot"]))
        self.changed.emit()




class RandomDialog(QDialog):
    """Randomize (1.11, Nigel 1 Dec 2026). Press it until something is interesting; keep the one that is.

    Everything here goes to the edit buffer, which stores nothing, so there is no cost to pressing again and
    nothing on the synth to put back."""

    def __init__(self, parent, session, root="", next_id=None, db=None):
        super().__init__(parent)
        from ..library import sub37random as RND
        self.RND = RND
        self.session = session
        self.root = root
        self.next_id = next_id
        self.db = db
        self.recipe: S.Recipe | None = None
        self.setWindowTitle("Randomize a Sub 37 preset")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        intro = QLabel("A preset made on the spot, straight into the Sub 37's edit buffer. Nothing is stored, so "
                       "press it as often as you like — <b>Keep this one</b> is what saves a good roll.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        form = QFormLayout()
        self.kind = QComboBox()
        for k in RND.KINDS:
            self.kind.addItem("Anything" if k == "any" else k.title(), k)
        form.addRow("Kind of sound", self.kind)
        wild = QHBoxLayout()
        self.wild = QComboBox()
        for n, what in ((1, "1 — a nudge"), (2, "2"), (3, "3 — a fair roll"), (4, "4"), (5, "5 — anything goes")):
            self.wild.addItem(what, n)
        self.wild.setCurrentIndex(RND.WILD_DEFAULT - 1)
        wild.addWidget(self.wild)
        wild.addStretch(1)
        w = QWidget()
        w.setLayout(wild)
        form.addRow("How wild", w)
        v.addLayout(form)
        row = QHBoxLayout()
        self.go = QPushButton("Randomize")
        self.again = QPushButton("Again")
        self.keep = QPushButton("Keep this one")
        for b in (self.go, self.again, self.keep):
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.note = QLabel("Nothing rolled yet.")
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
        self.go.clicked.connect(self.roll)
        self.again.clicked.connect(self.roll)
        self.keep.clicked.connect(self.keep_it)
        self.keep.setEnabled(False)
        self.again.setEnabled(False)

    def _dev(self):
        dev = self.session.device("sub37") if hasattr(self.session, "device") else None
        if dev is None:
            QMessageBox.information(self, "Sub 37", "The Sub 37 isn't connected. Check it is on and plugged in "
                                                    "over USB, then try again.")
        return dev

    def roll(self):
        dev = self._dev()
        if dev is None:
            return
        self.recipe = self.RND.recipe(self.kind.currentData(), self.wild.currentData())
        try:
            msg, left = self.recipe.preset()
        except FormatError as e:
            self.note.setText(str(e))
            return
        W.audition(dev, msg)
        r = self.recipe
        self.note.setText(f"“{r.name}” — {r.type}, wild {self.wild.currentData()}. It is in the edit buffer; play "
                          "it. Nothing has been stored, and the preset you had selected is untouched.")
        self.table.setRowCount(len(r.values))
        for i, (k, val) in enumerate(sorted(r.values.items())):
            self.table.setItem(i, 0, QTableWidgetItem(k))
            self.table.setItem(i, 1, QTableWidgetItem(value_text(k, val)))
        self.table.resizeColumnToContents(0)
        self.keep.setEnabled(bool(self.root))
        self.again.setEnabled(True)
        log.info("Randomize: %s (%s, wild %s, seed %s)", r.name, r.type,
                 r.raw.get("random", {}).get("wild"), r.raw.get("random", {}).get("seed"))

    def keep_it(self):
        """Into the AI source, as a recipe and the preset built from it — a patch like any other (spec 19.1)."""
        from ..library import layout as L
        if not self.recipe or not self.root:
            return
        r = self.recipe
        rid = self.next_id(r.type) if self.next_id else ""
        folder = L.ai_dir(self.root, "sub37")
        try:
            os.makedirs(folder, exist_ok=True)
            r.id = rid
            d = dict(r.raw)
            d["id"] = rid
            d["made"] = time.strftime("%Y-%m-%d")
            stem = f"{rid} {r.name}".strip()
            with open(os.path.join(folder, stem + ".patch.json"), "w", encoding="utf-8") as fh:
                json.dump(d, fh, indent=1)
            msg, _ = S.Recipe(d).preset()
            with open(os.path.join(folder, stem + ".syx"), "wb") as fh:
                fh.write(msg)
        except (OSError, FormatError) as e:
            self.note.setText(f"Couldn't keep it: {e}")
            return
        self.note.setText(f"Kept as {stem} in Sources › AI › Claude. It joins the library at the next scan, with "
                          "its own ID, and Build from the recipe can put it on a preset.")
        self.keep.setEnabled(False)
        log.info("Randomize kept %s", stem)


__all__ = ["RandomDialog", "RequestPatchDialog", "SLOTS", "Sub37Page", "value_text"]
