"""Settings (also the first-run window, spec 11.1), New song, and the sound line editor with its patch picker (4.2)."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)

from sm import genres
from sm import song as S
from sm.deluge import find_cards
from sm.updater import MODES


class SettingsDialog(QDialog):
    def __init__(self, parent, settings, first_run=False):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Welcome to Studio Manager" if first_run else "Settings")
        self.setMinimumWidth(600)
        v = QVBoxLayout(self)
        if first_run:
            intro = QLabel("<b>Three things to set once.</b> You can change them later in Settings.<br><br>"
                           "The Studio folder is the one on Google Drive that holds Songs, Patterns, Patches and "
                           "Samples. Studio Manager keeps its song cards in <i>Songs</i> and reads the other three; "
                           "it moves and renames nothing that is already there.")
            intro.setWordWrap(True)
            v.addWidget(intro)
        form = QFormLayout()
        row = QHBoxLayout()
        self.root = QLineEdit(settings["studio_root"])
        b = QPushButton("Browse…")
        b.clicked.connect(self._browse)
        row.addWidget(self.root, 1)
        row.addWidget(b)
        w = QWidget(); w.setLayout(row)
        form.addRow("Studio folder", w)
        self.deluge = QComboBox()
        self.deluge.addItem("USB — the Deluge's own cable to this PC", "usb")
        for r in find_cards():
            self.deluge.addItem(f"Card in the reader — {r}", r)
        cur = settings.get("deluge", "usb")
        if self.deluge.findData(cur) < 0:
            self.deluge.addItem(f"Card in the reader — {cur}", cur)
        self.deluge.addItem("Card in the reader — choose the drive…", "__pick__")
        self.deluge.setCurrentIndex(max(0, self.deluge.findData(cur)))
        self.deluge.activated.connect(self._deluge_pick)
        form.addRow("Read the Deluge from", self.deluge)
        self.upd = QComboBox()
        for k, text in MODES.items():
            self.upd.addItem(text, k)
        mode = settings.get("update_check") or "start_and_every"
        self.upd.setCurrentIndex(max(0, list(MODES).index(mode) if mode in MODES else 0))
        form.addRow("Check for updates", self.upd)
        v.addLayout(form)
        note = QLabel("Version 0.1 only <b>reads</b> the Deluge and the other apps' libraries. It writes only to "
                      "Studio › Songs.")
        note.setWordWrap(True)
        v.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Studio folder", self.root.text())
        if d:
            self.root.setText(os.path.normpath(d))

    def _deluge_pick(self, i):
        if self.deluge.itemData(i) != "__pick__":
            return
        d = QFileDialog.getExistingDirectory(self, "The Deluge's card (its drive)", "")
        if d:
            d = os.path.normpath(d)
            self.deluge.insertItem(i, f"Card in the reader — {d}", d)
            self.deluge.setCurrentIndex(i)
        else:
            self.deluge.setCurrentIndex(0)

    def _ok(self):
        root = self.root.text().strip()
        if not root:
            QMessageBox.warning(self, "Settings", "Choose the Studio folder.")
            return
        self.settings["studio_root"] = root
        self.settings["deluge"] = self.deluge.currentData() or "usb"
        self.settings["update_check"] = self.upd.currentData()
        self.settings["first_run_done"] = True
        self.settings.save()
        self.accept()


class NewSongDialog(QDialog):
    """New song (spec 11.2): genre and name; the ID is the next free one in the genre."""

    def __init__(self, parent, studio, name="", genre_code="PG", title="New song"):
        super().__init__(parent)
        self.studio = studio
        self.setWindowTitle(title)
        self.setMinimumWidth(440)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.genre = QComboBox()
        for c, g in genres.GENRES.items():
            self.genre.addItem(f"{g} ({c})", c)
        self.genre.setCurrentIndex(max(0, self.genre.findData(genre_code)))
        self.genre.currentIndexChanged.connect(self._update)
        form.addRow("Genre", self.genre)
        self.name = QLineEdit(name)
        self.name.setPlaceholderText("Ember Gate")
        form.addRow("Name", self.name)
        self.idl = QLabel()
        form.addRow("Song ID", self.idl)
        v.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._update()

    def _update(self):
        self.idl.setText(f"<b>{self.studio.next_id(self.genre.currentData())}</b> — the next free number")

    @property
    def code(self):
        return self.genre.currentData()


class SoundDialog(QDialog):
    """One sound line (spec Table 4.2): the synth, the library patch it is a copy of, role, the sections it plays in
    and — for the Sub 37 and Take 5 — the slot its song copy goes to and the program the Deluge clip sends."""

    def __init__(self, parent, studio, card, line: dict | None = None):
        super().__init__(parent)
        self.studio, self.card = studio, card
        self.line = dict(line or {"synth": "take5", "origin": "", "role": "", "plays_in": []})
        self.setWindowTitle("Sound" if line else "Add sound")
        self.setMinimumSize(640, 600)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.synth = QComboBox()
        for k in ("sub37", "take5", "deluge"):
            self.synth.addItem(genres.synth_label(k), k)
        self.synth.setCurrentIndex(max(0, self.synth.findData(self.line.get("synth"))))
        self.synth.currentIndexChanged.connect(self._fill)
        form.addRow("Synth", self.synth)
        v.addLayout(form)
        v.addWidget(QLabel("Library patch (from the Patch Manager):"))
        self.find = QLineEdit()
        self.find.setPlaceholderText("Search ID, name or type — e.g. bs014, pad, choir")
        self.find.textChanged.connect(self._fill)
        v.addWidget(self.find)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(lambda *_: self._slot_note())
        v.addWidget(self.list, 1)
        form2 = QFormLayout()
        self.role = QComboBox()
        self.role.setEditable(True)
        self.role.addItems([""] + S.ROLES)
        self.role.setCurrentText(self.line.get("role", ""))
        form2.addRow("Role", self.role)
        self.name = QLineEdit(self.line.get("name", ""))
        self.name.setPlaceholderText("For a Deluge sound: its clip or preset name")
        form2.addRow("Name on the Deluge", self.name)
        secs = QWidget()
        grid = QGridLayout(secs)
        grid.setContentsMargins(0, 0, 0, 0)
        self.secs = {}
        for i, (sec, _bars) in enumerate(card.arrangement()):
            cb = QCheckBox(card.section_label(sec))
            cb.setChecked(sec in self.line.get("plays_in", []))
            self.secs[sec] = cb
            grid.addWidget(cb, i // 4, i % 4)
        if not self.secs:
            grid.addWidget(QLabel("The card has no arrangement yet."), 0, 0)
        form2.addRow("Plays in", secs)
        self.slot = QLineEdit(S.slot_text(self.line.get("synth"), self.line.get("slot")))
        self.slot.setPlaceholderText("planned for you — or type one, e.g. U16-14 or 16-16")
        self.slot.textChanged.connect(self._slot_note)
        form2.addRow("Song slot", self.slot)
        self.note = QLabel()
        self.note.setWordWrap(True)
        form2.addRow("", self.note)
        v.addLayout(form2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._fill()

    def _fill(self):
        synth = self.synth.currentData()
        q = self.find.text().strip().lower()
        self.list.clear()
        none = QListWidgetItem("— none (the song's own sound)" if synth == "deluge" else "— choose a patch")
        none.setData(Qt.UserRole, "")
        self.list.addItem(none)
        pick = none
        for p in self.studio.patches:
            if p.get("synth") != synth:
                continue
            text = f"{p['id']}  {p.get('name', '')}  ·  {p.get('type', '')}" + ("  · factory" if p.get("factory") else "")
            if q and q not in text.lower():
                continue
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, p["id"])
            self.list.addItem(it)
            if p["id"] == self.line.get("origin"):
                pick = it
        self.list.setCurrentItem(pick)
        copies = genres.SYNTHS[synth]["copies"]
        self.slot.setEnabled(copies)
        self.name.setEnabled(not copies)
        if not self.studio.patches:
            self.note.setText("No patches: the Patch Manager's index is missing. Install Patch Manager 0.13 or later "
                              "and let it scan once.")
        self._slot_note()

    def _slot_note(self):
        synth = self.synth.currentData()
        if not genres.SYNTHS[synth]["copies"]:
            self.note.setText("The Deluge keeps its synths inside the song file: no copy, no slot.")
            return
        t = self.slot.text().strip()
        if not t:
            self.note.setText("A free song slot is planned for you, from the top of the user banks down.")
            return
        sl = S.parse_slot(synth, t)
        if not sl:
            self.note.setText("<span style='color:#9a3412'>Not a user slot: Take 5 U1-01 … U16-15, Sub 37 10-01 … "
                              "16-16.</span>")
            return
        if synth == "take5" and sl == [16, 16]:
            self.note.setText("<span style='color:#9a3412'>U16-16 is the Take 5's init program.</span>")
            return
        warn = self.studio.slot_warning(self.card, {**self.line, "synth": synth, "slot": sl})
        prog = S.program_text(synth, sl)
        self.note.setText(f"The Deluge clip sends <b>{prog}</b>." + (f"<br><span style='color:#9a3412'>{warn}</span>"
                                                                     if warn else ""))

    def _ok(self):
        synth = self.synth.currentData()
        it = self.list.currentItem()
        origin = it.data(Qt.UserRole) if it else ""
        if genres.SYNTHS[synth]["copies"] and not origin:
            QMessageBox.warning(self, "Sound", "Choose the library patch this sound is a copy of.")
            return
        slot = None
        if genres.SYNTHS[synth]["copies"] and self.slot.text().strip():
            slot = S.parse_slot(synth, self.slot.text())
            if not slot or (synth == "take5" and slot == [16, 16]):
                QMessageBox.warning(self, "Sound", "That isn't a song slot. Leave it empty to have one planned.")
                return
        self.line.update({"synth": synth, "origin": origin, "role": self.role.currentText().strip(),
                          "plays_in": [k for k, cb in self.secs.items() if cb.isChecked()]})
        if synth == "deluge":
            self.line["name"] = self.name.text().strip() or (self.studio.patch(origin) or {}).get("name", "")
            self.line.pop("slot", None)
        else:
            if slot:
                self.line["slot"] = slot
            elif self.line.get("synth") != synth or not self.slot.text().strip():
                self.line.pop("slot", None)
        self.accept()
