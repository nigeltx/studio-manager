"""Request a set (spec 4.1)."""
from __future__ import annotations

from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QSpinBox, QVBoxLayout, QWidget)

from sm.patterns import request
from sm.patterns.model import NAMES, SCALES


class RequestDialog(QDialog):
    """The form in spec 4.1. Copy puts the request on the clipboard to paste into the Music Studio chat."""

    def __init__(self, parent, sets: list, next_id=None):
        super().__init__(parent)
        self.next_id = next_id                # Studio Manager 0.5: genre name -> the next free set ID
        self.setWindowTitle("Request a set")
        self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        intro = QLabel("Fill in what matters; leave the rest and Claude chooses. <b>Copy</b> puts the request on "
                       "the clipboard — paste it into the Music Studio chat.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        form = QFormLayout()
        self.kind = QComboBox()
        self.kind.addItem("A new set", "")
        for s in sets:
            self.kind.addItem(f"Revise {s.label}", s.sid)
        self.kind.currentIndexChanged.connect(self._update)
        form.addRow("Request", self.kind)
        self.genre = QComboBox()
        self.genre.addItems(request.genre_names())
        self.genre.setCurrentText("Psychill")
        form.addRow("Genre", self.genre)
        self.mood = QLineEdit(); self.mood.setPlaceholderText("dark, hypnotic, sunrise, tense …")
        form.addRow("Mood", self.mood)
        tk = QHBoxLayout()
        self.bpm = QSpinBox(); self.bpm.setRange(0, 200); self.bpm.setSpecialValueText("Claude's choice")
        self.key = QComboBox(); self.key.addItem("Claude's choice", ""); self.key.addItems(NAMES)
        self.scale = QComboBox(); self.scale.addItem("Claude's choice of scale", "")
        for sc in SCALES:
            if sc != "chromatic":
                self.scale.addItem(sc, sc)
        tk.addWidget(QLabel("BPM")); tk.addWidget(self.bpm); tk.addWidget(QLabel("Key")); tk.addWidget(self.key)
        tk.addWidget(self.scale)
        w = QWidget(); w.setLayout(tk)
        form.addRow("Tempo and key", w)
        pg = QGridLayout()
        self.parts = []
        for i, p in enumerate(request.PARTS):
            c = QCheckBox(p); c.setChecked(i < 4)
            pg.addWidget(c, 0, i)
            self.parts.append(c)
        w = QWidget(); w.setLayout(pg)
        form.addRow("Parts", w)
        self.sections = QLineEdit(request.DEFAULT_SECTIONS)
        form.addRow("Sections", self.sections)
        self.bars = QSpinBox(); self.bars.setRange(1, 8); self.bars.setValue(4); self.bars.setSuffix(" bars")
        form.addRow("Pattern length", self.bars)
        self.plays = QLineEdit(); self.plays.setPlaceholderText("e.g. drums on the Syntakt; bass on the Deluge so it can duck")
        form.addRow("Where it plays", self.plays)
        self.build_on = QLineEdit(); self.build_on.setPlaceholderText("e.g. like PC01's Groove B but busier")
        form.addRow("Build on", self.build_on)
        self.revise = QLineEdit(); self.revise.setPlaceholderText("e.g. Drop: more kick variation, fewer ghost hats")
        form.addRow("What to change", self.revise)
        v.addLayout(form)
        v.addWidget(QLabel("Anything else"))
        self.extra = QPlainTextEdit(); self.extra.setMaximumHeight(70)
        v.addWidget(self.extra)
        v.addWidget(QLabel("The request"))
        self.out = QPlainTextEdit(); self.out.setReadOnly(True); self.out.setMinimumHeight(130)
        v.addWidget(self.out)
        bb = QDialogButtonBox()
        copy = bb.addButton("Copy", QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Close)
        copy.clicked.connect(self.copy)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        for wdg in (self.mood, self.sections, self.plays, self.build_on, self.revise):
            wdg.textChanged.connect(self._update)
        for wdg in (self.genre, self.key, self.scale):
            wdg.currentIndexChanged.connect(self._update)
        self.bpm.valueChanged.connect(self._update)
        self.bars.valueChanged.connect(self._update)
        self.extra.textChanged.connect(self._update)
        for c in self.parts:
            c.toggled.connect(self._update)
        self._update()

    def fields(self) -> dict:
        nid = self.next_id(self.genre.currentText()) if self.next_id and not self.kind.currentData() else ""
        return {"id": nid, "revise": self.kind.currentData(), "revise_what": self.revise.text(), "genre": self.genre.currentText(),
                "mood": self.mood.text(), "bpm": self.bpm.value() or None, "key": self.key.currentData() if
                self.key.currentIndex() == 0 else self.key.currentText(), "scale": self.scale.currentData(),
                "parts": [c.text() for c in self.parts if c.isChecked()], "sections": self.sections.text(),
                "bars": self.bars.value(), "plays": self.plays.text(), "build_on": self.build_on.text(),
                "extra": self.extra.toPlainText()}

    def _update(self, *_):
        new = not self.kind.currentData()
        for wdg in (self.genre, self.mood, self.bpm, self.key, self.scale, self.sections, self.bars, self.plays,
                    self.build_on, *self.parts):
            wdg.setEnabled(new)
        self.revise.setEnabled(not new)
        self.out.setPlainText(request.build(self.fields()))

    def copy(self):
        QApplication.clipboard().setText(self.out.toPlainText())
        QMessageBox.information(self, "Request a set", "The request is on the clipboard. Paste it into the Music "
                                                       "Studio chat.")
