"""Kits › Deluge drum kits… (1.64): the Deluge kit for whichever drum machine is playing the patterns.

Pick the machine, see the seventeen rows and the note each one sends, and write the kit to the Deluge. Every
write is planned against the card first and confirmed; a kit already there goes to SM_TRASH and Undo puts it
back. The work runs on the shared job helper with a progress dialog, because over USB the read and the write
are round trips and a window that stops answering looks like a crash.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QProgressDialog, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from sm.kits.library import drumkits as D
from sm.patterns import standards as S
from sm.ui import style

APP = "Deluge drum kits"


def _standards() -> dict:
    from sm.patterns import model
    return model.STANDARDS


class DelugeKitsDialog(QDialog):
    def __init__(self, parent, kits_root: str = "", hooks=None, stds: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle(APP)
        self.root = kits_root
        self.hooks = hooks
        self.stds = stds if stds is not None else _standards()
        self.resize(640, 620)
        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel(APP), big=True))
        v.addWidget(style.muted(QLabel(
            "Drum patterns are sent in DRUMS-3 whatever plays them. The kit loaded on the Deluge decides the "
            "sound: each of its seventeen rows sends one note to the drum machine. Load the other machine's kit "
            "to swap.")))
        v.itemAt(v.count() - 1).widget().setWordWrap(True)

        top = QHBoxLayout()
        top.addWidget(QLabel("Drum machine"))
        self.pick = QComboBox()
        for name in D.KITS:
            self.pick.addItem(name, name)
        want = style.ui_get("drumkit_last")
        if want in D.KITS:
            self.pick.setCurrentIndex(list(D.KITS).index(want))
        self.pick.currentIndexChanged.connect(self._fill)
        top.addWidget(self.pick)
        top.addSpacing(16)
        top.addWidget(QLabel("MIDI channel"))
        self.channel = QSpinBox()
        self.channel.setRange(1, 16)
        self.channel.setMinimumWidth(80)
        self.second = style.muted(QLabel(""))              # the Tonverk's second track (1.74)
        self.channel.valueChanged.connect(self._channel_changed)
        top.addWidget(self.channel)
        top.addWidget(self.second)
        top.addStretch(1)
        v.addLayout(top)

        self.about = style.muted(QLabel(""))
        self.about.setWordWrap(True)
        v.addWidget(self.about)

        self.table = QTableWidget()
        style.table(self.table, stretch_last=True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        v.addWidget(self.table, 1)

        self.where = style.muted(QLabel(""))
        self.where.setWordWrap(True)
        v.addWidget(self.where)

        bb = QDialogButtonBox()
        self.write_btn = QPushButton("Write to the Deluge…")
        self.write_btn.clicked.connect(self.write)
        self.undo_btn = QPushButton("Undo last write…")
        self.undo_btn.clicked.connect(self.undo)
        bb.addButton(self.write_btn, QDialogButtonBox.ActionRole)
        bb.addButton(self.undo_btn, QDialogButtonBox.ActionRole)
        bb.addButton(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._fill()

    # ------------------------------------------------------------------ what the kit holds
    def name(self) -> str:
        return self.pick.currentData()

    def _channel_changed(self, *_):
        style.ui_set(f"drumkit_channel_{self.name()}", self.channel.value())
        self._fill()

    def _fill(self, *_):
        name = self.name()
        style.ui_set("drumkit_last", name)
        saved = style.ui_get(f"drumkit_channel_{name}")
        std = self.stds.get(D.KITS[name]["standard"]) or {}
        more = S.tracks(std) - 1                  # a second track needs the next channel, so 16 is out of reach
        self.channel.blockSignals(True)
        self.channel.setMaximum(16 - more)
        self.channel.setValue(int(saved) if isinstance(saved, int) and 1 <= saved <= 16
                              else D.channel_of(name, self.stds))
        self.channel.blockSignals(False)
        self.second.setText(f"and {self.channel.value() + 1}" if more else "")
        tracks = bool(std.get("track_notes"))
        self.about.setText(D.KITS[name]["about"])
        heads = ["Row", "Voice"] + (["Track"] if tracks else ["Track", "Sound", "Channel"] if more else []) \
            + ["Note sent"]
        self.table.clear()
        self.table.setColumnCount(len(heads))
        self.table.setHorizontalHeaderLabels(heads)
        try:
            rows = D.rows(name, self.stds)
            where = D.row_channels(name, self.stds, self.channel.value())
            self.write_btn.setEnabled(True)
        except D.KitError as e:
            rows = []
            self.write_btn.setEnabled(False)
            self.about.setText(f"{D.KITS[name]['about']}<br><b>Can't build this kit:</b> {e}")
        # The Deluge shows row 1 at the bottom; a list reads top down, so the kit is listed the way it is
        # numbered and the caption says which end is the bottom.
        self.table.setRowCount(len(rows))
        for r, (row, v, label, at) in enumerate(rows):
            ch, note = where[r]
            cells = [str(row), S.VOICE_LABELS.get(v, label)]
            if tracks:
                cells.append(str(note + 1))
            elif more:
                track, sound, _note = S.sends(std, at)
                cells += [str(track + 1), str(sound), str(ch)]
            cells.append(f"{S.note_name(note)}  ({note})")
            for c, text in enumerate(cells):
                it = QTableWidgetItem(text)
                if c == 0:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(r, c, it)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self._say_where()

    def _say_where(self):
        name = self.name()
        rec = D.last_write(self.root) if self.root else None
        self.undo_btn.setEnabled(bool(rec))
        ch = self.channel.value()
        two = S.tracks(self.stds.get(D.KITS[name]["standard"]) or {}) > 1
        on = (f"with track 1 on MIDI channel {ch} and track 2 on {ch + 1}" if two
              else f"every row on MIDI channel {ch}")
        text = (f"Writes <b>{D.KITS[name]['file']}</b> on the Deluge, {on}. Row 1 is the bottom row. Note names are the Deluge's (middle C = C3).")
        if name == "Syntakt":
            text += (" On the Syntakt, set the Auto Channel (or a track channel) to the same channel; notes 0–11 "
                     "trigger tracks 1–12.")
        if name == "Tonverk":
            text += (f" On the Tonverk, go to SETTINGS › MIDI CONFIG › CHANNELS and set the kit's two tracks to {ch} "
                     f"and {ch + 1}. Keep AUTO CHANNEL off both, or that track hears nothing.")
        self.where.setText(text)

    # ------------------------------------------------------------------ the Deluge
    def _source(self) -> str:
        if self.hooks and hasattr(self.hooks, "deluge_source"):
            return self.hooks.deluge_source() or "usb"
        return "usb"

    def _take(self) -> bool | None:
        """True if this dialog took the Deluge, False if nobody needed to, None if another section has it."""
        if self.hooks and hasattr(self.hooks, "deluge_busy") and self.hooks.deluge_busy("Kits"):
            QMessageBox.information(self, APP, "Another section is using the Deluge. Finish there first.")
            return None
        return bool(self.hooks and hasattr(self.hooks, "take_deluge") and self.hooks.take_deluge("Kits"))

    def _give(self, took: bool):
        if took and self.hooks and hasattr(self.hooks, "give_deluge"):
            self.hooks.give_deluge("Kits")

    def _open(self):
        """Over USB, and if the Deluge doesn't answer, a card in a reader - the fallback Read kits has."""
        from sm.patterns import send
        src = self._source()
        try:
            return send.open_target(src)
        except Exception as e:  # noqa: BLE001 - the cable, the port, the drive
            if src != "usb":
                raise
            from sm.patterns import deluge as dl
            cards = dl.find_cards()
            if not cards:
                raise RuntimeError(f"The Deluge didn't answer, and there is no card in a reader either.\n\n{e}") from e
            return send.open_target(cards[0])

    def _job(self, label: str, work, done):
        from sm.ui.jobs import Job, run_job
        took = self._take()
        if took is None:
            return
        prog = QProgressDialog(label, None, 0, 0, self)       # busy bar: a USB round trip has no count to show
        prog.setWindowTitle(APP)
        prog.setMinimumDuration(200)
        prog.setWindowModality(Qt.WindowModal)

        def finish():
            prog.close()
            self._give(took)

        def failed(msg):
            finish()
            QMessageBox.warning(self, APP, f"That didn't work.\n\n{msg}")

        def ok(res):
            finish()
            done(res)

        run_job(Job(work), done=ok, failed=failed)

    def write(self):
        name, ch = self.name(), self.channel.value()
        try:
            data = D.kit_xml(name, self.stds, ch).encode("utf-8")
        except (D.KitError, OSError) as e:
            QMessageBox.warning(self, APP, str(e))
            return

        def look():
            t = self._open()
            try:
                return D.plan(name, data, t)
            finally:
                t.close()

        self._job("Looking at the Deluge's kits…", look, self._planned)

    def _planned(self, plan):
        ln = plan.lines[0]
        if ln.kind == "uptodate":
            QMessageBox.information(self, APP, f"The Deluge already has this {ln.label} at {ln.path}. "
                                              "Nothing to write.")
            return
        what = (f"Write the {ln.label} to {ln.path} on the Deluge ({plan.how})?" if ln.kind == "new" else
                f"Replace {ln.path} on the Deluge ({plan.how}) with the {ln.label}?\n\nThe kit there now goes to "
                "SM_TRASH, and Undo last write puts it back.")
        if QMessageBox.question(self, APP, what) != QMessageBox.Yes:
            return

        def go():
            t = self._open()
            try:
                return D.write(plan, t, self.root)
            finally:
                t.close()

        self._job("Writing the kit to the Deluge…", go, self._written)

    def _written(self, plan):
        ln = plan.lines[0]
        self._say_where()
        if ln.result == "done":
            QMessageBox.information(self, APP, f"Written: {ln.path}.\n\nLoad it on the Deluge (KIT › "
                                              f"{ln.path.rsplit('/', 1)[-1][:-4]}) to play the drums on the "
                                              f"{self.name()}.")
        else:
            QMessageBox.warning(self, APP, f"{ln.path}: {ln.result or 'not written'}")

    def undo(self):
        rec = D.last_write(self.root)
        if not rec:
            return
        ln = rec["lines"][0]
        what = ("Take it off the Deluge (to SM_TRASH)?" if ln["kind"] == "new"
                else "Put back the kit it replaced?")
        if QMessageBox.question(self, APP, f"The last write was the {ln['label']} to {ln['path']}. {what}") \
                != QMessageBox.Yes:
            return

        def go():
            t = self._open()
            try:
                return D.undo(self.root, t)
            finally:
                t.close()

        def done(steps):
            self._say_where()
            said = "\n".join(f"{s['label']}: {s.get('result', '')}" for s in steps) or "Nothing to undo."
            QMessageBox.information(self, APP, said)

        self._job("Undoing on the Deluge…", go, done)
