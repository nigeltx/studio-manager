"""Grab a pattern off the Syntakt as a kit (1.17, Nigel 1 Dec 2026: "I need the ability to make a pattern on
the Syntakt and grab it as a kit").

You build a pattern on the Syntakt by hand; this reads whatever is selected on it — nothing is sent first, so
nothing on the Syntakt changes — decodes the twelve tracks' machines and values (library/recipe.read_tracks),
and offers to keep it as a kit. The raw dumps are kept in the kit's Read folder as well, so what the synth
actually said is never lost behind the app's reading of it.

The dialog asks the three things only you know: what to call it, which genre it is for, and whether it is one
of yours or one song's. Everything else — the slot, the machines, the values — comes from the Syntakt.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QTextEdit,
                               QVBoxLayout)

from sm import genres
from sm.ui import style

from ..library import kits as K
from ..library import layout as L
from ..library import recipe as R

log = logging.getLogger("sm.kits")


class GrabDialog(QDialog):
    """What was read, and the three things the Syntakt can't tell us."""

    def __init__(self, parent, read: dict, tracks: list, notes: list, songs=(), taken=()):
        super().__init__(parent)
        self.read, self.tracks, self.notes = read, tracks, notes
        self.setWindowTitle("Grab the kit from the Syntakt")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        slot = read.get("slot", "")
        machines = ", ".join(sorted({t["machine"] for t in tracks if t["machine"]}))
        head = QLabel(f"<b>Read {slot}</b> — “{read.get('kit_name') or 'unnamed'}”, twelve tracks.")
        head.setWordWrap(True)
        v.addWidget(head)
        sub = style.muted(QLabel(machines))
        sub.setWordWrap(True)
        v.addWidget(sub)

        form = QFormLayout()
        self.name = QLineEdit(read.get("kit_name", "").strip().title() or slot)
        self.name.setPlaceholderText("Warehouse Kick")
        form.addRow("Name", self.name)
        self.slot = QLabel(slot + (f"  — already {taken[0]}" if taken else ""))
        form.addRow("Slot", self.slot)
        self.family = QComboBox()
        for letter, fam in genres.families_in_use():
            self.family.addItem(fam, letter)
        self.genre = QComboBox()
        self.family.currentIndexChanged.connect(self._fill_subs)
        self._fill_subs()
        form.addRow("Genre", self.family)
        form.addRow("Sub-genre", self.genre)
        self.where = QComboBox()
        self.where.addItem("Mine — keep it in User", ("user", ""))
        for sid, label in songs:
            self.where.addItem(f"{label} — the song's own kit", ("songs", sid))
        form.addRow("Keep it as", self.where)
        v.addLayout(form)

        if notes:
            warn = QTextEdit()
            warn.setReadOnly(True)
            warn.setMaximumHeight(90)
            warn.setPlainText("The app couldn't read every track:\n" + "\n".join(notes)
                              + "\nThose tracks keep their machine; set their values by hand.")
            v.addWidget(warn)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Keep it")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _fill_subs(self):
        letter = self.family.currentData() or ""
        self.genre.blockSignals(True)
        self.genre.clear()
        self.genre.addItem("No genre yet", "")
        for c in genres.codes_in(letter):
            self.genre.addItem(f"{genres.sub_of(c)}  ({c})", c)
        self.genre.blockSignals(False)

    def chosen(self) -> dict:
        kind, who = self.where.currentData()
        return {"name": self.name.text().strip() or self.read.get("slot", "Kit"),
                "code": self.genre.currentData() or "", "kind": kind, "who": who}


def grab(dev, root: str, parent=None, songs=()) -> K.Kit | None:
    """Read what is selected on the Syntakt and, if you keep it, write it into the library. -> the kit, or None.

    Raises K.KitReadError when the Syntakt doesn't answer; the caller says so."""
    read = K.read_selected(dev)
    tracks, notes = R.read_tracks(K.kit_payload_of(read))
    here = K.scan(root)
    taken = [k.label for k in here if k.slot == read.get("slot") and k.synth == "syntakt"]
    d = GrabDialog(parent, read, tracks, notes, songs=songs, taken=taken)
    if d.exec() != QDialog.Accepted:
        return None
    c = d.chosen()
    kit = K.Kit(read.get("slot", ""), c["name"],
                (genres.GENRES.get(c["code"], "") or "").lower(), tracks=tracks, synth="syntakt")
    if taken:                                  # two kits can't share a slot: the new one goes in the first free
        kit.slot = K.first_free_slot(here) or kit.slot
    K.save(kit, root, kind=c["kind"], who=c["who"])
    K.keep_read(kit, read)
    log.info("Grabbed %s from the Syntakt as %s (%s)", read.get("slot"), kit.label, kit.kid)
    return kit
