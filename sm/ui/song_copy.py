"""Make a song copy… (spec 15.1): the one song picker every section uses."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QVBoxLayout)


def pick_song(parent, songs: list, current: str = "", what: str = "") -> str:
    """-> the chosen song ID, or '' when cancelled."""
    d = SongPickDialog(parent, songs, current, what)
    return d.result_value if d.exec() else ""


class SongPickDialog(QDialog):
    """Make a song copy…: pick the song (spec 15.1). songs: [(song ID, label)]; current: the song to start on."""

    def __init__(self, parent, songs: list, current: str = "", what: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Make a song copy")
        self.resize(460, 420)
        self.result_value = ""
        v = QVBoxLayout(self)
        if what:
            lb = QLabel(f"A copy of <b>{what}</b>, named after the song, that you can change without touching the "
                        "original.")
            lb.setWordWrap(True)
            v.addWidget(lb)
        self.flt = QLineEdit(); self.flt.setPlaceholderText("Find a song"); self.flt.textChanged.connect(self._filter)
        v.addWidget(self.flt)
        self.lst = QListWidget()
        for sid, label in songs:
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, sid)
            self.lst.addItem(it)
            if sid == current:
                self.lst.setCurrentItem(it)
        if self.lst.currentItem() is None and self.lst.count():
            self.lst.setCurrentRow(0)
        self.lst.itemDoubleClicked.connect(lambda *_: self._ok())
        v.addWidget(self.lst, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _filter(self, text):
        t = text.lower()
        for i in range(self.lst.count()):
            it = self.lst.item(i)
            it.setHidden(t not in it.text().lower())

    def _ok(self):
        it = self.lst.currentItem()
        if it is None:
            return
        self.result_value = it.data(Qt.UserRole)
        self.accept()
