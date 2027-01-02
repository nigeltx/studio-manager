"""The Effects section (1.62, spec 30.2): DEVICES on the left, a device's settings in the middle, the editor on the
right. Every edit is saved at once, like the card. Records only, with one exception since 1.72: a device whose
definition says `reads` has Read from pedal, which brings its presets in over USB. Nothing is ever written to one."""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox, QProgressDialog,
                               QPushButton, QScrollArea, QSplitter, QTableWidget, QTableWidgetItem, QToolButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from sm.effects import devices as DV
from sm.effects import library as L
from sm.ui import look, style

log = logging.getLogger("sm.effects.ui")


def _item(text, data=None, bold=False, tip=None):
    it = QTableWidgetItem(str(text))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if data is not None:
        it.setData(Qt.UserRole, data)
    if bold:
        f = it.font(); f.setBold(True); it.setFont(f)
    if tip:
        it.setToolTip(tip)
    return it


def describe(lib: L.Library, s: L.Setting) -> str:
    """'3 from STUDIO', '⚠ 3 from STUDIO, which has changed since', 'the studio default'."""
    if s.kind == "default":
        return "the studio default"
    n = len(lib.differs(s))
    text = f"{n} from {L.STUDIO}" if n else f"same as {L.STUDIO}"
    if lib.default_moved(s):
        text = "⚠ " + text + ", which has changed since"
    return text


class Editor(QWidget):
    """Every control of one setting, grouped Panel / Hold Bypass / Power-up / Inside (or the mixer's channel table,
    outputs and FX units). A value that differs from the studio default is bold, with the default after it."""
    saved = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lib = None
        self.s = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 14, 0, 0)
        v.setSpacing(4)
        self.head = style.title(QLabel("Choose a setting"))
        self.head.setContentsMargins(22, 0, 22, 0)
        self.sub = style.muted(QLabel())
        self.sub.setWordWrap(True)
        self.sub.setContentsMargins(22, 0, 22, 8)
        v.addWidget(self.head)
        v.addWidget(self.sub)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        v.addWidget(self.scroll, 1)
        self.body = QWidget()
        self.scroll.setWidget(self.body)
        self._loading = False

    def show_setting(self, lib, s):
        self.lib, self.s = lib, s
        self._build()

    def _build(self):
        keep = self.scroll.verticalScrollBar().value()
        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(22, 6, 22, 22)
        v.setSpacing(14)
        s, lib = self.s, self.lib
        if s is None:
            self.head.setText("Choose a setting")
            self.sub.setText("")
            self.scroll.setWidget(body)
            return
        self.head.setText(f"{s.label} · {s.device.name}")
        bits = [s.what]
        if s.d.get("from"):
            bits.append(f"copied from {s.d['from']}")
        bits.append(describe(lib, s))
        nn = len(lib.not_noted(s))
        if nn:
            bits.append(f"{nn} not noted")
        self.sub.setText(" · ".join(bits) + (f"\n{s.device.note}" if s.device.note else ""))
        base = lib.defaults[s.device.code]
        differs, moved = set(lib.differs(s)), set(lib.default_moved(s))
        shown = DV.shown(s.device, s.values)
        self._loading = True
        for g in DV.GROUP_ORDER:
            cs = [c for c in shown if c["group"] == g]
            if not cs:
                continue
            box = style.Panel(DV.GROUPS[g])
            v.addWidget(box)
            if g == "channels":
                box.body.addWidget(self._grid(cs, base, differs))
                continue
            form, changed = QFormLayout(), []
            for c in cs:
                lab = QLabel(c["name"] + (f"  ({c['unit']})" if c.get("unit") else ""))
                if c.get("reach"):
                    lab.setToolTip(c["reach"])
                if s.kind == "factory":                     # the maker's: readable, and not to be typed into
                    cb = QLineEdit(s.get(c["key"]))
                    cb.setReadOnly(True)
                    cb.setPlaceholderText("not noted")
                else:
                    cb = QComboBox()
                    cb.setEditable(True)
                    cb.addItems([""] + DV.choices(c))
                    cb.setCurrentText(s.get(c["key"]))
                    cb.lineEdit().setPlaceholderText("not noted")
                    cb.currentTextChanged.connect(lambda t, k=c["key"]: self._changed(k, t))
                tip = c.get("reach", "")
                if c.get("cc") is not None:
                    tip = (tip + "\n" if tip else "") + f"MIDI CC {c['cc']} (nothing is sent)"
                cb.setToolTip(tip)
                row = QHBoxLayout()
                row.addWidget(cb, 1)
                if c["key"] in differs:
                    changed.append(lab)
                    was = style.muted(QLabel(f"({L.STUDIO}: {base.get(c['key']) or 'not noted'})"))
                    row.addWidget(was)
                if c["key"] in moved:
                    m = look.mark(QLabel(), tone="warn")
                    m.setText("⚠ the default is now " + (base.get(c["key"]) or "not noted"))
                    row.addWidget(m)
                w = QWidget(); w.setLayout(row); row.setContentsMargins(0, 0, 0, 0)
                form.addRow(lab, w)
            box.body.addLayout(style.form(form))
            for lab in changed:                             # differs from the default: its name in full ink and bold
                f = lab.font(); f.setBold(True); lab.setFont(f)
                look.mark(lab, tone="")
        v.addStretch(1)
        self._loading = False
        self.scroll.setWidget(body)
        self.scroll.verticalScrollBar().setValue(keep)

    def _grid(self, cs, base, differs):
        rows = [r for r in DV.CQ_CHANNELS if any(c.get("grid", [None])[0] == r for c in cs)]
        cols = DV.CQ_COLUMNS
        t = QTableWidget(len(rows), len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.setVerticalHeaderLabels(rows)
        t.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed |
                          QAbstractItemView.AnyKeyPressed)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        for i, r in enumerate(rows):
            for j, col in enumerate(cols):
                k = DV.cq_key(r, col)
                it = QTableWidgetItem(self.s.get(k))
                it.setData(Qt.UserRole, k)
                if k in differs:
                    f = it.font(); f.setBold(True); it.setFont(f)
                    it.setToolTip(f"{L.STUDIO}: {base.get(k) or 'not noted'}")
                t.setItem(i, j, it)
        t.setToolTip("Double-click a cell to type its value: dB (0, −6, −∞), a pan (L 20, C, R 20), On or Off")
        t.itemChanged.connect(lambda it: self._changed(it.data(Qt.UserRole), it.text()))
        h = t.horizontalHeader().height() + 4 + sum(t.rowHeight(i) for i in range(len(rows)))
        t.setFixedHeight(h + 4)
        return t

    def _changed(self, key, text):
        if self._loading or self.s is None or key is None or self.s.kind == "factory":
            return
        text = text.strip()
        if text == self.s.get(key):
            return
        if text:
            self.s.values[key] = text
        else:
            self.s.values.pop(key, None)
        try:
            self.s.save()
        except OSError as e:
            QMessageBox.warning(self, "Effects", f"Couldn't save {self.s.label}: {e}")
            return
        c = self.s.device.control(key)
        rebuild = c is not None and (c.get("kind") == "switch" and any(key in (x.get("when") or {})
                                                                         for x in self.s.device.controls))
        self.saved.emit()
        if rebuild or self.s.kind == "default":
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self._build)


def _tool(text):
    b = QToolButton()
    b.setText(text)
    return b


class EffectsWindow(QWidget):
    """The section. `hooks`: songs() -> [(sid, label)], song_of(sid) -> card or None, card_changed(sid),
    delete(paths, labels), print_song(sid)."""

    def __init__(self, studio_root: str, hooks=None, parent=None):
        super().__init__(parent)
        self.studio_root = studio_root
        self.hooks = hooks
        self.lib = L.Library(studio_root)
        try:
            self.lib.make_folders()
        except OSError as e:
            log.warning("Couldn't make the Effects folders: %s", e)
        self.code = self.lib.devices[0].code if self.lib.devices else ""
        self.view = ("device", self.code)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        bar = QWidget()                                     # drawn as the other sections' toolbars are
        bar.setObjectName("bar")
        bar.setAttribute(Qt.WA_StyledBackground)
        tb = QHBoxLayout(bar)
        tb.setContentsMargins(10, 10, 18, 10)
        tb.setSpacing(5)
        self.b_new = _tool("New from default…")
        self.b_new.setToolTip("One of your own, starting from the studio default")
        self.b_copy = _tool("Make song copy…")
        self.b_copy.setToolTip("A song's own copy of the selected setting")
        self.b_saveas = _tool("Save as…")
        self.b_saveas.setToolTip("One of your own, copied from the selected setting")
        self.b_compare = _tool("Compare…")
        self.b_compare.setToolTip("Every control beside the studio default, with Use the default's value")
        self.b_delete = _tool("Delete…")
        self.b_rescan = _tool("Reload library")
        self.b_read = _tool("Read from pedal…")
        self.b_read.setToolTip("Brings in every preset on the pedal over USB. Nothing on the pedal is changed")
        for b, fn in ((self.b_read, self.read_pedal), (self.b_new, self.new_from_default), (self.b_copy, self.make_song_copy),
                      (self.b_saveas, self.save_as), (self.b_compare, self.compare), (self.b_delete, self.delete),
                      (self.b_rescan, self.scan)):
            b.clicked.connect(fn)
            tb.addWidget(b)
        tb.addStretch(1)
        self.status = style.muted(QLabel())
        tb.addWidget(self.status)
        v.addWidget(bar)
        split = QSplitter()
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemSelectionChanged.connect(self._tree_clicked)
        split.addWidget(self.tree)
        mid = QWidget()
        mv = QVBoxLayout(mid)
        style.pane(mid, mv)
        mv.setContentsMargins(0, 14, 0, 12)
        self.list_title = style.title(QLabel())
        self.list_title.setContentsMargins(9, 0, 18, 2)
        mv.addWidget(self.list_title)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ID", "Name", "Kind", "Differs"])
        style.table(self.table, name=1)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._picked)
        mv.addWidget(self.table)
        self.help = style.muted(QLabel(
            "Values are written as the box shows them: a knob as a clock position (9:00), a fader 0–10, a switch "
            "by its position. Leave one empty if nobody has noted it yet; the song sheet prints a box for it."))
        self.help.setWordWrap(True)
        self.help.setContentsMargins(9, 6, 18, 0)
        mv.addWidget(self.help)
        split.addWidget(mid)
        self.editor = Editor()
        self.editor.saved.connect(self._edited)
        split.addWidget(self.editor)
        split.setSizes([230, 430, 640])
        split.setStretchFactor(2, 1)
        self.tree.setMinimumWidth(200)
        v.addWidget(split, 1)
        self.scan()

    # ------------------------------------------------------------------------------ reading
    def scan(self):
        keep = self.selected()
        self.lib.scan()
        self._fill_tree()
        self._fill_list(keep.path if keep else None)
        if self.lib.problems:
            self.status.setText("⚠ " + "; ".join(self.lib.problems[:3]))
        else:
            self.status.setText("Records only — nothing is changed on the pedals or the mixer")

    def _fill_tree(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        head = style.tree_head(self.tree, "DEVICES")
        pick = None
        for dev in self.lib.devices:
            it = QTreeWidgetItem([style.counted(dev.label, len(self.lib.every(dev.code)))])
            it.setData(0, Qt.UserRole, ("device", dev.code))
            head.addChild(it)
            if self.view == ("device", dev.code):
                pick = it
            n = len(self.lib.factory.get(dev.code, []))
            if n:
                sub = QTreeWidgetItem([style.counted("Factory presets", n)])
                sub.setData(0, Qt.UserRole, ("factory", dev.code))
                it.addChild(sub)
                it.setExpanded(True)
                if self.view == ("factory", dev.code):
                    pick = sub
        smart = style.tree_head(self.tree, "SMART LISTS")
        moved = sum(1 for d in self.lib.devices for s in self.lib.every(d.code) if self.lib.default_moved(s))
        noted = sum(1 for d in self.lib.devices for s in self.lib.every(d.code) if self.lib.not_noted(s))
        for key, text, n in (("moved", "Default changed since copied", moved), ("notnoted", "Values not noted", noted)):
            it = QTreeWidgetItem([style.counted(text, n)])
            it.setData(0, Qt.UserRole, ("smart", key))
            smart.addChild(it)
            if self.view == ("smart", key):
                pick = it
        self.tree.blockSignals(False)
        if pick is not None:
            self.tree.setCurrentItem(pick)

    def _tree_clicked(self):
        it = self.tree.currentItem()
        data = it.data(0, Qt.UserRole) if it else None
        if not data:
            return
        self.view = tuple(data)
        if data[0] in ("device", "factory"):
            self.code = data[1]
        self._fill_list()

    def _rows(self) -> list[L.Setting]:
        kind, key = self.view
        if kind == "device":
            return self.lib.every(key) if self.lib.device(key) else []
        if kind == "factory":
            return self.lib.factory.get(key, [])
        every = [s for d in self.lib.devices for s in self.lib.every(d.code)]
        if key == "moved":
            return [s for s in every if self.lib.default_moved(s)]
        return [s for s in every if self.lib.not_noted(s)]

    def _fill_list(self, select_path=None):
        rows = self._rows()
        kind, key = self.view
        dev = self.lib.device(key) if kind in ("device", "factory") else None
        self.list_title.setText((f"{dev.name} factory presets" if kind == "factory" else f"{dev.name} settings")
                                if dev else
                                {"moved": "Default changed since copied", "notnoted": "Values not noted"}[key])
        self.table.blockSignals(True)
        self.table.setRowCount(len(rows))
        sel = 0
        for i, s in enumerate(rows):
            name = s.name if s.kind != "song" else (s.name or "")
            dev_bit = "" if dev else f"{s.device.name} · "
            self.table.setItem(i, 0, _item(s.sid, s.path, bold=s.kind == "default"))
            self.table.setItem(i, 1, _item(name))
            self.table.setItem(i, 2, _item(dev_bit + s.what))
            self.table.setItem(i, 3, _item(describe(self.lib, s)))
            if select_path and s.path == select_path:
                sel = i
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setStretchLastSection(False)      # off and on, or it keeps the width just fitted
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.blockSignals(False)
        if rows:
            self.table.selectRow(sel)
            self._picked()
        else:
            self.editor.show_setting(self.lib, None)
        self._buttons()

    def selected(self) -> L.Setting | None:
        r = self.table.currentRow()
        if r < 0 or self.table.item(r, 0) is None:
            return None
        path = self.table.item(r, 0).data(Qt.UserRole)
        return next((s for d in self.lib.devices for s in [*self.lib.every(d.code), *self.lib.factory[d.code]]
                     if s.path == path), None)

    def _picked(self):
        s = self.selected()
        self.editor.show_setting(self.lib, s)
        self._buttons()

    def _buttons(self):
        s = self.selected()
        self.b_copy.setEnabled(s is not None)
        self.b_saveas.setEnabled(s is not None)
        self.b_compare.setEnabled(s is not None and s.kind != "default")
        self.b_delete.setEnabled(s is not None and s.kind not in ("default", "factory"))
        dev = self.lib.device(self.code)
        self.b_read.setVisible(bool(dev and dev.reads))
        self.b_new.setEnabled(self.lib.device(self.code) is not None)

    def _edited(self):
        s = self.selected()
        r = self.table.currentRow()
        if s is not None and r >= 0:
            self.table.item(r, 3).setText(describe(self.lib, s))
        if s is not None and s.kind == "song" and self.hooks is not None:
            self.hooks.card_changed(s.sid)

    # ------------------------------------------------------------------------------ show from elsewhere
    def show_setting(self, code: str, sid: str | None = None, song: str | None = None):
        """Open on a device and, if given, one setting: a song's copy (`song`) or an ID."""
        self.view, self.code = ("device", code), code
        self.lib.scan()
        self._fill_tree()
        target = self.lib.song_copy(code, song) if song else (self.lib.by_id(code, sid) if sid else None)
        self._fill_list(target.path if target else None)

    # ------------------------------------------------------------------------------ reading a pedal (1.72)
    def read_pedal(self):
        dev = self.lib.device(self.code)
        if dev is None or not dev.reads:
            return
        from sm.effects import mercuryx as M
        from sm.ui.jobs import Job, run_job
        if QMessageBox.question(self, "Read from pedal",
                                f"This reads all {M.PRESETS} presets from the {dev.name} over USB. It takes about a "
                                "minute, and you will hear it step through them.\n\nNothing on the pedal is changed, "
                                "but a sound you have edited and not saved is lost: save it on the pedal first "
                                "(slots 94 to 99 are free). Close Meris prEDITOR if it is open.\n\nRead it now?"
                                ) != QMessageBox.Yes:
            return
        stop = []
        bar = QProgressDialog("Connecting to the pedal…", "Stop", 0, M.PRESETS, self)
        bar.setWindowTitle(f"Read from {dev.name}")
        bar.setWindowModality(Qt.WindowModal)
        bar.setMinimumDuration(0)
        bar.setAutoClose(False)
        bar.setAutoReset(False)
        bar.setMinimumWidth(420)
        bar.canceled.connect(lambda: stop.append(1))
        bar.show()
        self.b_read.setEnabled(False)

        def step(i, n, name):
            if not stop:
                bar.setValue(i)
                bar.setLabelText(f"Preset {i} of {n}: {name}")

        def work(progress=None):
            try:
                return M.read_all(progress=progress, cancelled=lambda: bool(stop), settle=M.SETTLE)
            except M.PedalError as e:                       # something to tell him, not a fault in the app
                return e

        def end():
            bar.close()
            bar.deleteLater()
            self.b_read.setEnabled(True)

        def done(r):
            end()
            if isinstance(r, M.PedalError):
                QMessageBox.warning(self, "Read from pedal", str(r))
                return
            try:
                got = L.take_in(self.lib, dev.code, r["presets"])
            except OSError as e:
                QMessageBox.warning(self, "Read from pedal", f"Read, but couldn't save them: {e}")
                return
            self.view = ("device", dev.code)
            self.scan()
            lines = [f"All {len(r['presets'])} presets read. {got['factory']} factory presets are under "
                     f"{dev.name} › Factory presets."]
            for what, ss in (("New among your own", got["new"]), ("Brought up to date", got["updated"])):
                if ss:
                    lines.append(f"{what}: " + ", ".join(s.label for s in ss) + ".")
            if not got["new"] and not got["updated"]:
                lines.append("None of your own in slots 94 to 99 that weren't here already.")
            want = int((dev.d.get("midi") or {}).get("channel") or 0)
            if want and r["channel"] != want:
                lines.append(f"The pedal is on MIDI channel {r['channel']}. The Setup Guide has it on {want}: push C3, "
                             "turn left to Globals, and change its MIDI channel there.")
            QMessageBox.information(self, "Read from pedal", "\n\n".join(lines))

        def failed(e):
            end()
            QMessageBox.warning(self, "Read from pedal", f"Couldn't read the pedal: {e}")
        run_job(Job(work, wants_progress=True), done=done, failed=failed, progress=step)

    # ------------------------------------------------------------------------------ actions
    def new_from_default(self):
        dev = self.lib.device(self.code)
        if dev is None:
            return
        name, ok = QInputDialog.getText(self, "New setting", f"A name for your own {dev.name} setting:")
        if ok and name.strip():
            s = self.lib.save_as(self.lib.defaults[dev.code], name.strip())
            self._after(s)

    def save_as(self):
        src = self.selected()
        if src is None:
            return
        name, ok = QInputDialog.getText(self, "Save as", f"A name for your own {src.device.name} setting, "
                                        f"copied from {src.label}:")
        if ok and name.strip():
            self._after(self.lib.save_as(src, name.strip()))

    def make_song_copy(self, src=None, sid=None):
        src = src or self.selected()
        if src is None or self.hooks is None:
            return None
        songs = self.hooks.songs()
        if sid is None:
            if not songs:
                QMessageBox.information(self, "Song copy", "There are no songs yet.")
                return None
            labels = [lab for _, lab in songs]
            lab, ok = QInputDialog.getItem(self, "Make song copy",
                                           f"Which song gets its own copy of {src.label} ({src.device.name})?",
                                           labels, 0, False)
            if not ok:
                return None
            sid = songs[labels.index(lab)][0]
        label = dict(songs).get(sid, sid)
        try:
            s = self.lib.make_song_copy(src, sid, label)
        except FileExistsError as e:
            QMessageBox.information(self, "Song copy", f"{e}. Open it and change it there.")
            return None
        except OSError as e:
            QMessageBox.warning(self, "Song copy", f"Couldn't write it: {e}")
            return None
        card = self.hooks.song_of(sid)
        if card is not None:
            L.set_on_card(card, src.device.code, L.SONG)
            card.save()
        self.hooks.card_changed(sid)
        self.view, self.code = ("device", src.device.code), src.device.code
        self._after(s)
        return s

    def _after(self, s):
        self.lib.scan()
        self._fill_tree()
        self._fill_list(s.path)

    def compare(self):
        s = self.selected()
        if s is None or s.kind == "default":
            return
        CompareDialog(self, self.lib, s).exec()
        self.lib.scan()
        self._fill_list(s.path)

    def delete(self):
        s = self.selected()
        if s is None or s.kind == "default" or self.hooks is None:
            return
        path = os.path.dirname(s.path) if s.kind == "song" and len(os.listdir(os.path.dirname(s.path))) == 1 \
            else s.path
        if self.hooks.delete([path], {path: f"{s.label} ({s.device.name})"}):
            if s.kind == "song":
                card = self.hooks.song_of(s.sid)
                if card is not None and (card.d.get("effects") or {}).get(s.device.code) == L.SONG:
                    L.set_on_card(card, s.device.code, None)
                    card.save()
                self.hooks.card_changed(s.sid)
            self.scan()


class CompareDialog(QDialog):
    """Every shown control of a setting beside the studio default, the differences bold, with a button to take the
    default's value for any line (spec 30.5)."""

    def __init__(self, parent, lib, s):
        super().__init__(parent)
        self.lib, self.s = lib, s
        self.setWindowTitle(f"Compare {s.label} with {L.STUDIO}")
        self.resize(760, 620)
        v = QVBoxLayout(self)
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels(["Control", s.label, L.STUDIO, ""])
        style.table(self.t)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        v.addWidget(self.t)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._fill()

    def _fill(self):
        s, base = self.s, self.lib.defaults[self.s.device.code]
        rows = DV.shown(s.device, s.values)
        differs = set(self.lib.differs(s))
        self.t.setRowCount(len(rows))
        for i, c in enumerate(rows):
            k = c["key"]
            bold = k in differs
            self.t.setItem(i, 0, _item(c.get("name") if c["group"] != "channels" else k, bold=bold))
            self.t.setItem(i, 1, _item(s.get(k) or "—", bold=bold))
            self.t.setItem(i, 2, _item(base.get(k) or "—"))
            if bold:
                b = QPushButton("Use the default's value")
                b.clicked.connect(lambda _=False, key=k: self._take(key))
                self.t.setCellWidget(i, 3, b)
            else:
                self.t.setCellWidget(i, 3, None)
                self.t.setItem(i, 3, _item(""))
        self.t.resizeColumnsToContents()

    def _take(self, key):
        v = self.lib.defaults[self.s.device.code].get(key)
        if v:
            self.s.values[key] = v
        else:
            self.s.values.pop(key, None)
        self.s.save()
        self._fill()
