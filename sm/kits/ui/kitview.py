"""LIBRARY › Syntakt kits › a kit (1.3, Nigel 30 Nov 2026): the kit's guide, its twelve tracks, and the genre-kit
workflow in one place — select the kit's pattern, send its values, read the kit back from the Syntakt and keep it;
1.5: Send demo puts a drum pattern of the genre into the kit's pattern as trigs (library/demo.py).
The kits are folders in Studio\\Patches\\Syntakt\\Kits (library/kits.py)."""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from sm import genres
from sm.ui import style

from ..library import demo as D
from ..library import kits as K
from ..library import recipe as R

ONCE = ("<b>Once</b> — on the Syntakt, load the project <b>Kits</b>; SETTINGS › MIDI CONFIG › PORT CONFIG: RECEIVE "
        "CC/NRPN and RECEIVE PROG CH on, INPUT FROM including USB. Keep the Syntakt stopped.")


def pattern_name(kit) -> str:
    """What the kit's pattern is called on the Syntakt: its genre's short name (Settings › Genres), else its own name."""
    return genres.short_for(kit.genre) or kit.name.upper()[:15]


class PdfDialog(QDialog):
    """A kit's guide, shown in the app (Qt's own PDF view). Open in your reader hands the file to Windows."""

    def __init__(self, parent, path):
        super().__init__(parent)
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtPdfWidgets import QPdfView
        self.setWindowTitle(os.path.basename(path))
        self.resize(820, 1000)
        v = QVBoxLayout(self)
        self.doc = QPdfDocument(self)
        self.doc.load(path)
        self.view = QPdfView(self)
        self.view.setDocument(self.doc)
        self.view.setPageMode(QPdfView.PageMode.MultiPage)
        self.view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        v.addWidget(self.view, 1)
        row = QHBoxLayout()
        row.addWidget(style.muted(QLabel(f"{self.doc.pageCount()} pages · {path}")), 1)
        ext = QPushButton("Open in your PDF reader")
        ext.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(path)))
        row.addWidget(ext)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        v.addLayout(row)


def show_pdf(parent, path):
    try:
        PdfDialog(parent, path).exec()
    except Exception:  # noqa: BLE001 — no PDF view on this PC: Windows opens it
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))


class KitView(QWidget):
    changed = Signal()                     # something was kept: refresh the tree

    def __init__(self, session, parent=None, patterns_fn=None, kits_fn=None, root_fn=None):
        super().__init__(parent)
        self.session = session
        self.patterns_fn = patterns_fn             # genre -> [(pid, name, path)], drum patterns, newest ID first
        self.kits_fn = kits_fn                     # 1.16: every kit, for "is this slot or genre already taken?"
        self.root_fn = root_fn                     # 1.16: the Kits library folder, to write a kit back
        self.kit = None
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 6, 8, 6)
        self.title = style.title(QLabel("Syntakt kits"), big=True)
        v.addWidget(self.title)
        self.sub = style.muted(QLabel())
        self.sub.setWordWrap(True)
        v.addWidget(self.sub)
        self.feel = QLabel()
        self.feel.setWordWrap(True)
        v.addWidget(self.feel)
        row = QHBoxLayout()
        self.b_pdf = QPushButton("View guide")
        self.b_pdf.setToolTip("The kit's PDF, in the app")
        self.b_pdf.clicked.connect(self.view_pdf)
        self.b_folder = QPushButton("Open folder")
        self.b_folder.clicked.connect(self.open_folder)
        row.addWidget(self.b_pdf)
        row.addWidget(self.b_folder)
        row.addStretch(1)
        v.addLayout(row)

        # 1.16 (Nigel, 1 Dec 2026: "how do i indicate to the app which syntakt slots are assigned to which
        # genre"): which slot this kit lives in, and which genre it is for. Both are in its kit.json, and the
        # slot is its folder name too, so setting them here writes the file and renames the folder together.
        v.addWidget(style.heading("Name, slot and genre"))
        self.where_lbl = style.muted(QLabel())
        self.where_lbl.setWordWrap(True)
        v.addWidget(self.where_lbl)
        row = QHBoxLayout()
        row.addWidget(QLabel("Name"))
        self.name_box = QLineEdit()                   # 1.17.1 (Nigel: "how do i rename a kit")
        self.name_box.setToolTip("What the kit is called here, and the name of its folder on Drive")
        self.name_box.setMinimumWidth(160)
        self.name_box.returnPressed.connect(self.assign)
        row.addWidget(self.name_box, 1)
        row.addSpacing(12)
        row.addWidget(QLabel("Slot"))
        self.slot_box = QComboBox()
        self.slot_box.setToolTip("The pattern slot this kit lives in, in the Syntakt's Kits project")
        for letter in "ABCDEFGH":
            for n in range(1, 17):
                self.slot_box.addItem(f"{letter}{n:02d}")
        row.addWidget(self.slot_box)
        row.addSpacing(12)
        row.addWidget(QLabel("Genre"))
        self.fam_box = QComboBox()
        self.fam_box.currentIndexChanged.connect(self._fill_subs)
        row.addWidget(self.fam_box)
        self.sub_box = QComboBox()
        self.sub_box.setToolTip("Songs and patterns of this genre are told to load this kit")
        row.addWidget(self.sub_box)
        self.b_assign = QPushButton("Set")
        self.b_assign.clicked.connect(self.assign)
        row.addWidget(self.b_assign)
        row.addStretch(1)
        v.addLayout(row)

        v.addWidget(style.heading("Send to the Syntakt"))
        self.send_lbl = QLabel()
        self.send_lbl.setWordWrap(True)
        self.send_lbl.setTextFormat(Qt.RichText)
        v.addWidget(self.send_lbl)
        row = QHBoxLayout()
        self.b_put = QPushButton("Send kit to the Syntakt")
        self.b_put.clicked.connect(self.put)
        self.how = QComboBox()
        self.how.addItem("The kit only — the slot keeps its trigs", False)
        self.how.addItem("The whole pattern — its trigs too", True)
        self.how.setToolTip("The kit is the twelve machines and their values. The whole pattern also carries the "
                            "sequence that was captured with it.")
        row.addWidget(self.b_put)
        row.addWidget(self.how)
        self.b_recipe = QPushButton("Build from the recipe")
        self.b_recipe.setToolTip("Write this kit's machines and values from kit.json straight into its pattern. "
                                 "Needs no earlier read.")
        self.b_recipe.clicked.connect(self.from_recipe)
        row.addWidget(self.b_recipe)
        row.addStretch(1)
        v.addLayout(row)
        self.b_hand = QPushButton("Set the kit up by hand instead")
        self.b_hand.setCheckable(True)
        self.b_hand.setFlat(True)
        self.b_hand.setToolTip("The four steps on the Syntakt — only needed for a kit the app has never read")
        self.b_hand.toggled.connect(self._show_hand)
        row = QHBoxLayout()
        row.addWidget(self.b_hand)
        row.addStretch(1)
        v.addLayout(row)
        self.byhand = QWidget()
        hv = QVBoxLayout(self.byhand)
        hv.setContentsMargins(0, 0, 0, 0)
        self.steps = QLabel()
        self.steps.setWordWrap(True)
        self.steps.setTextFormat(Qt.RichText)
        hv.addWidget(self.steps)
        row = QHBoxLayout()
        self.b_select = QPushButton("1  Select pattern")
        self.b_select.clicked.connect(self.select)
        self.only = QComboBox()
        self.only.setToolTip("Track 1 only is a quick first test: send it, then look at track 1's SYN page")
        self.b_send = QPushButton("3  Send values")
        self.b_send.clicked.connect(self.send)
        row.addWidget(self.b_select)
        row.addWidget(self.b_send)
        row.addWidget(self.only)
        row.addStretch(1)
        hv.addLayout(row)
        v.addWidget(self.byhand)
        v.addWidget(style.heading("Demo beat"))
        self.demo_lbl = QLabel()
        self.demo_lbl.setWordWrap(True)
        self.demo_lbl.setTextFormat(Qt.RichText)
        v.addWidget(self.demo_lbl)
        row = QHBoxLayout()
        self.demo_pick = QComboBox()
        self.demo_pick.setMinimumWidth(280)
        self.demo_pick.setToolTip("A drum pattern of this kit's genre, from Studio › Patterns")
        self.b_demo = QPushButton("Send demo to the Syntakt")
        self.b_demo.setToolTip("The pattern's notes become the trigs of this kit's pattern. The kit isn't changed.")
        self.b_demo.clicked.connect(self.demo)
        row.addWidget(self.demo_pick)
        row.addWidget(self.b_demo)
        row.addStretch(1)
        v.addLayout(row)
        v.addWidget(style.heading("Tracks"))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Trk", "Voice", "Machine", "Values", "You also", "On the Syntakt"])
        style.table(self.table)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setWordWrap(True)
        for c, w in enumerate([36, 110, 120, 380, 170]):
            self.table.setColumnWidth(c, w)
        v.addWidget(self.table, 1)
        self.fx = QLabel()
        self.fx.setWordWrap(True)
        v.addWidget(self.fx)
        v.addWidget(style.heading("Get from the Syntakt"))
        self.read_lbl = QLabel()
        self.read_lbl.setWordWrap(True)
        v.addWidget(self.read_lbl)
        row = QHBoxLayout()
        self.b_get = QPushButton("Get from Syntakt")
        self.b_get.setToolTip("Select this kit's pattern and keep its twelve track sounds, as they are now, in the "
                              "kit's Read folder. Nothing on the Syntakt is changed.")
        self.b_get.clicked.connect(self.get)
        row.addWidget(self.b_get)
        row.addStretch(1)
        v.addLayout(row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        v.addWidget(self.status)

    # ---------------------------------------------------------------- show
    def _fill_fams(self):
        self.fam_box.blockSignals(True)
        self.fam_box.clear()
        for letter, fam in genres.families_in_use():
            self.fam_box.addItem(fam, letter)
        self.fam_box.blockSignals(False)

    def _fill_subs(self):
        letter = self.fam_box.currentData() or ""
        self.sub_box.blockSignals(True)
        self.sub_box.clear()
        for c in genres.codes_in(letter):
            self.sub_box.addItem(f"{genres.sub_of(c)}  ({c})", c)
        self.sub_box.blockSignals(False)

    def _show_where(self, kit):
        """The slot and genre boxes set to what this kit says, and a line about who else wants this genre."""
        self._fill_fams()
        self.name_box.setText(kit.name or "")
        self.slot_box.setCurrentText(kit.slot or "A01")
        self.fam_box.setCurrentIndex(max(0, self.fam_box.findData((kit.code or "")[:1])))
        self._fill_subs()
        if kit.code:
            self.sub_box.setCurrentIndex(max(0, self.sub_box.findData(kit.code)))
        ok = bool(self.kits_fn) and not kit.problem
        for w in (self.name_box, self.slot_box, self.fam_box, self.sub_box, self.b_assign):
            w.setEnabled(ok)
        others = [k for k in (self.kits_fn() if self.kits_fn else []) if k is not kit]
        taken = K.genre_clash(kit, kit.code, others)
        if not kit.code:
            self.where_lbl.setText("This kit has no genre yet, so nothing asks for it by genre.")
        elif taken:
            self.where_lbl.setText(f"{genres.label(kit.code)} already goes to <b>{taken}</b> — the lowest slot "
                                   f"wins, so that is the one songs and patterns load.")
        else:
            self.where_lbl.setText(f"Songs and patterns of {genres.label(kit.code)} load this kit.")

    def assign(self):
        """Write the name, slot and genre into the kit, and rename its folder to match."""
        if self.kit is None:
            return
        others = self.kits_fn() if self.kits_fn else []
        try:
            said = K.retune(self.kit, self.root_fn() if self.root_fn else "",
                            slot=self.slot_box.currentText(), code=self.sub_box.currentData(),
                            name=self.name_box.text(), others=others)
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, "Name, slot and genre", str(e))
            self.name_box.setText(self.kit.name or "")       # put back what it really is
            return
        self.status.setText(f"{self.kit.label}: {'; '.join(said)}." if said else "Nothing to change.")
        self.changed.emit()

    def show_kit(self, kit):
        self.kit = kit
        self.status.setText("")
        self.title.setText(kit.label)
        name = pattern_name(kit)
        bits = [f"{K.bank_name(kit.slot)} bank", f"pattern {kit.slot} (program {kit.pgm})", f"named {name} on the Syntakt"]
        bits += [b for b in (kit.bpm, f"swing {kit.swing}" if kit.swing else "",
                             f"genre {genres.genre_for(genres.code_for(kit.genre)) or kit.genre}" if kit.genre else "") if b]
        self.sub.setText(" · ".join(bits))
        self.feel.setText(kit.problem and f"<b>This kit's kit.json can't be read:</b> {kit.problem}" or kit.feel)
        self._show_where(kit)
        self.b_pdf.setEnabled(bool(kit.pdf))
        self.b_pdf.setToolTip("The kit's PDF, in the app" if kit.pdf else "No PDF in the kit's folder yet")
        machines = " · ".join(f"{t['track']} {t['machine']}" for t in kit.tracks)
        trig = int(kit.slot[1:]) if kit.slot else 0
        have = K.sendable(kit)
        self.b_hand.setChecked(False)                        # 1.6: the recipe is the route, by hand is the fallback
        self._show_hand(False)
        self.b_put.setEnabled(bool(have) and bool(kit.slot))
        self.how.setEnabled(bool(have))
        self.how.model().item(1).setEnabled(bool(have.get("whole")))
        if have:
            self.send_lbl.setText(
                f"The app has this kit as it was read on {have['when']}, and can put it back on the Syntakt in one "
                f"message — all twelve machines, every value, the track relations and the FX track, and the pattern "
                f"named <b>{name}</b>. None of the steps below are needed.<br>"
                f"The pattern now in {kit.slot} is read and kept in the kit's Read folder first, and what lands is "
                f"read back and compared.")
        else:
            self.send_lbl.setText(
                "Nothing has been read for this kit yet, so there is nothing to send back. <b>Build from the "
                "recipe</b> writes its machines and values from kit.json instead, which needs no earlier read; "
                "then <b>Get from Syntakt</b> keeps the result. The steps below are the hand route if you'd "
                "rather.")
        self.steps.setText(
            ONCE + f"<br><b>1</b> Select pattern — the Syntakt switches to {kit.slot} (or [PTN] + [TRIG {trig}] in bank "
            f"{kit.slot[:1]}). For a new kit, clear it first: SETTINGS › PATTERN › CLEAR › KIT DATA.<br>"
            f"<b>2</b> On the Syntakt, pick each track's machine by hand ([TRK] + [TRIG n], [FUNC] + [SYN], choose, "
            f"[YES]): {machines}.<br>"
            "<b>3</b> Send values — every value in the table, all twelve tracks, in about a second.<br>"
            f"<b>4</b> On the Syntakt: the rows marked <i>You also</i> and the FX track; name the pattern <b>{name}</b> "
            "(SETTINGS › PATTERN › RENAME); then SETTINGS › PATTERN › SAVE TO PROJ.")
        self._fill_demo(kit)
        self.only.clear()
        self.only.addItem("All 12 tracks", None)
        for t in kit.tracks:
            # 1.14: a kit.json written by hand need not name the voice or the machine, so neither is assumed
            what = " · ".join(x for x in (t.get("voice", ""), t.get("machine", "")) if x)
            self.only.addItem(f"Track {t['track']} only" + (f" — {what}" if what else ""), t["track"])
        can = bool(kit.tracks) and not kit.problem
        for b in (self.b_select, self.b_get):
            b.setEnabled(bool(kit.slot))
        self.b_send.setEnabled(can)
        self.only.setEnabled(can)
        last = (K.reads(kit) or [None])[-1]
        names = (last or {}).get("sounds") or []
        self.table.setRowCount(0)
        rows = kit.tracks or [{"track": i + 1, "voice": "", "machine": "", "values": {}, "you": ""} for i in range(12)]
        for i, t in enumerate(rows):
            self.table.insertRow(i)
            on = names[t["track"] - 1] if len(names) >= t["track"] else ""
            for j, val in enumerate([str(t["track"]), t.get("voice", ""), t.get("machine", ""),
                                     K.values_text(t.get("values") or {}), t.get("you", "") or "—", on or "—"]):
                self.table.setItem(i, j, QTableWidgetItem(val))
        self.table.resizeRowsToContents()
        self.table.setHorizontalHeaderLabels(
            ["Trk", "Voice", "Machine", "Values", "You also", "On the Syntakt"] if have else
            ["Trk", "Voice", "Machine (by hand)", "Values the app sends", "You also", "On the Syntakt"])
        self.fx.setText(f"<b>FX track{'' if have else ' (by hand)'}:</b> {kit.fx}" if kit.fx else "")
        n = len(K.reads(kit))
        if last:
            named = "" if last.get("named") is None else (
                f" The pattern is named {name}." if last["named"] else f" The pattern isn't named {name} yet.")
            self.read_lbl.setText(f"Last read {last['when']}: the track sounds are in the table's last column."
                                  f"{named} {style.plural(n, 'read')} kept in the kit's Read folder.")
        else:
            self.read_lbl.setText("Not read yet. Get from Syntakt keeps the kit as it is on the Syntakt now — the "
                                  "twelve track sounds and the pattern — as a record in the kit's Read folder.")

    def _fill_demo(self, kit):
        pats = self.patterns_fn(kit.genre) if (self.patterns_fn and kit.genre) else []
        self.demo_pick.clear()
        for pid, name, path in pats:
            self.demo_pick.addItem(f"{pid}  {name}", path)
        self.demo_pick.setEnabled(bool(pats))
        self.b_demo.setEnabled(bool(pats) and bool(kit.slot))
        genre = genres.genre_for(genres.code_for(kit.genre)) or kit.genre or "this kit's genre"
        self.demo_lbl.setText(
            (f"Puts one of the {genre} drum patterns into {kit.slot} as trigs, so you can select {kit.slot} on the Syntakt, "
             "press [PLAY] and hear it on this kit. The kit itself isn't changed; any demo already there is "
             "replaced. The pattern now in the slot is kept in the kit's Read folder first.<br>"
             "<b>Once</b>, on the Syntakt: SETTINGS › MIDI CONFIG › SYNC › TRANSPORT RECEIVE off, so the Deluge "
             "never starts the demo while it plays the kit.")
            if pats else (f"No {genre} drum patterns in Studio › Patterns yet, so there is no demo to send."
                          if kit.genre else
                          "Give this kit a genre above, and the drum patterns of that genre can be sent as a "
                          "demo to hear it with."))

    def _show_hand(self, on):
        self.byhand.setVisible(on)
        self.b_hand.setText("Hide the by-hand kit steps" if on else "Set the kit up by hand instead")

    # ---------------------------------------------------------------- actions
    def view_pdf(self):
        if self.kit and self.kit.pdf:
            show_pdf(self, self.kit.pdf)

    def open_folder(self):
        if self.kit and self.kit.folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.kit.folder))

    def _driver(self):
        drv = self.session.drivers.get("syntakt")
        if not drv or not self.session.ready("syntakt") or drv.dev is None:
            QMessageBox.information(self, "Syntakt kits", "The Syntakt isn't connected over USB.")
            return None
        return drv

    def select(self):
        drv = self._driver()
        if drv and self.kit:
            drv.dev.send([0xC0 | (drv.channel - 1), self.kit.pgm])
            self.session.log(f"KITS program change {self.kit.pgm} on channel {drv.channel} ({self.kit.slot})")
            self.status.setText(f"Sent program change {self.kit.pgm} on channel {drv.channel}: the Syntakt should now "
                                f"show pattern {self.kit.slot}.")

    def send(self):
        drv = self._driver()
        if not drv or not self.kit:
            return
        only = self.only.currentData()
        try:
            msgs = K.messages(self.kit, only)
        except (KeyError, ValueError) as e:
            QMessageBox.warning(self, "Syntakt kits", str(e).strip("'\""))
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            for ch, cc, v in msgs:
                drv.dev.send([0xB0 | (ch - 1), cc, v])
                time.sleep(0.004)
        finally:
            QApplication.restoreOverrideCursor()
        what = f"track {only}" if only else "all 12 tracks"
        self.session.log(f"KITS sent {len(msgs)} control changes for {self.kit.slot} ({what})")
        self.status.setText(f"Sent {len(msgs)} settings to {what} of {self.kit.slot}. Check them on the Syntakt, then "
                            "finish step 4 and save.")

    def put(self):
        drv = self._driver()
        if not drv or not self.kit:
            return
        have = K.sendable(self.kit)
        if not have:
            return
        whole = bool(self.how.currentData())
        name = pattern_name(self.kit)
        what = ("the whole pattern — its kit and its trigs" if whole else
                "the kit — the twelve machines and their values; the slot's trigs stay as they are")
        if QMessageBox.question(
                self, "Send kit to the Syntakt",
                f"Send {self.kit.label} to pattern {self.kit.slot} on the Syntakt?\n\n"
                f"What goes: {what}, and the pattern is named {name}.\n"
                f"Read from the Syntakt on {have['when']}.\n\n"
                f"The pattern now in {self.kit.slot} is read and kept in the kit's Read folder first, so it can be put "
                f"back. Nothing else on the Syntakt is touched.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
            return
        try:
            with open(have["path"], "rb") as f:
                source = f.read()
        except OSError as e:
            QMessageBox.warning(self, "Send kit to the Syntakt", f"The kept dump can't be read: {e}")
            return
        r = err = None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            r = K.send_to_syntakt(drv.dev, drv.channel, self.kit, source, whole=whole, name=name)
        except K.KitReadError as e:
            err = str(e)
        finally:
            QApplication.restoreOverrideCursor()                 # once, whichever way we leave the try
        if err:
            QMessageBox.warning(self, "Send kit to the Syntakt", err)
            return
        kept = K.keep_backup(self.kit, r["backup"])
        self.session.log(f"KITS sent {self.kit.slot} ({'pattern' if whole else 'kit'}): "
                         f"{'ok' if r['ok'] else 'NOT ok'} - {r['note']}; replaced pattern kept as {kept}")
        self.show_kit(self.kit)
        if r["ok"] and r.get("named") is False:
            self.status.setText(f"{self.kit.label} is on the Syntakt in {self.kit.slot}, read back and checked — but "
                                f"the pattern is still called {r.get('now_named') or '(no name)'}. The Syntakt keeps "
                                f"the slot's own name, so rename it there: SETTINGS › PATTERN › RENAME to {name}. "
                                "Then SETTINGS › PATTERN › SAVE TO PROJ.")
        elif r["ok"]:
            self.status.setText(f"{self.kit.label} is on the Syntakt in {self.kit.slot}, read back and checked. "
                                "Save it there: SETTINGS › PATTERN › SAVE TO PROJ.")
        else:
            QMessageBox.warning(self, "Send kit to the Syntakt", r["note"])
            self.status.setText(r["note"])
        self.changed.emit()

    def from_recipe(self):
        drv = self._driver()
        if not drv or not self.kit:
            return
        name = pattern_name(self.kit)
        if QMessageBox.question(
                self, "Build from the recipe",
                f"Write {self.kit.label}'s twelve machines and their values into pattern {self.kit.slot}?\n\n"
                f"They come from the kit's own kit.json, so nothing needs to have been read from the Syntakt first. "
                f"The pattern is named {name}; its trigs stay as they are.\n\n"
                f"The pattern now in {self.kit.slot} is read and kept in the kit's Read folder first.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
            return
        r = err = None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            r = R.send_recipe(drv.dev, drv.channel, self.kit, name=name)
        except K.KitReadError as e:
            err = str(e)
        finally:
            QApplication.restoreOverrideCursor()
        if err:
            QMessageBox.warning(self, "Build from the recipe", err)
            return
        kept = K.keep_backup(self.kit, r["backup"])
        self.session.log(f"KITS recipe {self.kit.slot}: {'ok' if r['ok'] else 'NOT ok'} - {r['note']}; "
                         f"{'; '.join(r['notes']) or 'every value placed'}; replaced pattern kept as {kept}")
        left = (" Not written, because those values aren't mapped yet: " + "; ".join(r["notes"]) + "."
                if r["notes"] else " Every value in the recipe was written.")
        self.show_kit(self.kit)
        if r["ok"]:
            self.status.setText(f"{self.kit.label} is on the Syntakt in {self.kit.slot}, built from its recipe and "
                                f"checked byte for byte.{left} Save it there: SETTINGS › PATTERN › SAVE TO PROJ.")
        else:
            QMessageBox.warning(self, "Build from the recipe", r["note"])
            self.status.setText(r["note"] + left)
        self.changed.emit()

    def demo(self):
        drv = self._driver()
        path = self.demo_pick.currentData()
        if not drv or not self.kit or not path:
            return
        from sm.patterns import model as M
        try:
            pat = M.load_pattern(path)
        except M.SetError as e:
            QMessageBox.warning(self, "Send demo", f"That pattern can't be read: {e}")
            return
        if pat.kind not in ("kit", "drum"):
            QMessageBox.warning(self, "Send demo", f"{pat.pid} isn't a drum pattern.")
            return
        if QMessageBox.question(
                self, "Send demo to the Syntakt",
                f"Put {pat.pid} {pat.name} into pattern {self.kit.slot} as trigs?\n\n"
                f"The kit stays as it is; the trigs now in {self.kit.slot} are replaced, and the pattern is kept in "
                f"the kit's Read folder first. The tempo is set to {D.tempo_for(pat) or 'the slot’s own'}.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
            return
        r = err = None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            r = D.send_demo(drv.dev, drv.channel, self.kit, pat)
        except K.KitReadError as e:
            err = str(e)
        finally:
            QApplication.restoreOverrideCursor()                 # once, whichever way we leave the try
        if err:
            QMessageBox.warning(self, "Send demo", err)
            return
        kept = K.keep_backup(self.kit, r["backup"])
        self.session.log(f"KITS demo {pat.pid} into {self.kit.slot}: {'ok' if r['ok'] else 'NOT ok'} - {r['note']}; "
                         f"{'; '.join(r['notes'])}; replaced pattern kept as {kept}")
        extra = (" Approximations: " + "; ".join(r["notes"]) + ".") if r["notes"] else ""
        if r["ok"]:
            self.status.setText(f"{pat.pid} {pat.name} is in {self.kit.slot}, read back and checked. Press [PLAY] on "
                                f"the Syntakt to hear it, and save it there: SETTINGS › PATTERN › SAVE TO PROJ.{extra}")
        else:
            QMessageBox.warning(self, "Send demo", r["note"])
            self.status.setText(r["note"] + extra)
        self.changed.emit()

    def get(self):
        drv = self._driver()
        if not drv or not self.kit:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            read = K.read_from_syntakt(drv.dev, drv.channel, self.kit)
        except K.KitReadError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Get from Syntakt", str(e))
            return
        finally:
            QApplication.restoreOverrideCursor()
        read["named"] = K.has_name(read, pattern_name(self.kit))
        K.keep_read(self.kit, read)
        self.session.log(f"KITS read {self.kit.slot}: {', '.join(read['sounds'])}")
        self.show_kit(self.kit)
        self.status.setText(f"Read {self.kit.slot} from the Syntakt and kept it. Check the last column against the "
                            "Syntakt's tracks.")
        self.changed.emit()
        self._offer_update(read)

    def _offer_update(self, read):
        """1.17 (Nigel: refresh an existing kit too). What was just read is the kit as it is on the Syntakt now,
        so if it no longer matches the kit.json, say what changed and offer to take it."""
        try:
            tracks, notes = R.read_tracks(K.kit_payload_of(read))
        except K.KitReadError as e:
            self.session.log(f"KITS couldn't decode what {self.kit.slot} sent back: {e}")
            return
        changed = R.differences(self.kit.tracks, tracks)
        if not changed:
            self.status.setText(self.status.text() + " Its machines and values match the kit.")
            return
        m = QMessageBox(self)
        m.setWindowTitle("Get from Syntakt")
        m.setText(f"{self.kit.label} on the Syntakt is not what the kit says.")
        m.setInformativeText("Take what the Syntakt has as the kit? The dump just read is kept either way.")
        m.setDetailedText("\n".join(changed + ([""] + notes if notes else [])))
        take = m.addButton("Update the kit", QMessageBox.AcceptRole)
        m.addButton("Leave it", QMessageBox.RejectRole)
        m.exec()
        if m.clickedButton() is not take:
            return
        self.kit.tracks = tracks
        try:
            K.save(self.kit, self.root_fn() if self.root_fn else "")
        except OSError as e:
            QMessageBox.warning(self, "Get from Syntakt", f"The kit couldn't be written: {e}")
            return
        self.show_kit(self.kit)
        self.status.setText(f"{self.kit.label} updated from the Syntakt: {len(changed)} change"
                            f"{'s' if len(changed) != 1 else ''}.")
        self.changed.emit()
