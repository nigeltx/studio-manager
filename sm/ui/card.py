"""The song card view (spec 6.2): header, sounds, patterns, samples, run sheet, mix and notes. Every edit is saved to
the song file at once. No file logic here beyond calling Song.save()."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from sm import deluge, genres
from sm import song as S

ROOTS = ["", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _item(text, data=None, tip=None):
    it = QTableWidgetItem(str(text if text is not None else ""))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if data is not None:
        it.setData(Qt.UserRole, data)
    if tip:
        it.setToolTip(tip)
    return it


def _table(cols):
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.horizontalHeader().setStretchLastSection(True)
    t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return t


def _fit(t: QTableWidget, min_rows=1):
    t.resizeColumnsToContents()
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    t.horizontalHeader().setStretchLastSection(True)
    h = t.horizontalHeader().height() + 4
    for r in range(max(t.rowCount(), min_rows)):
        h += t.rowHeight(r) if r < t.rowCount() else 26
    t.setFixedHeight(h)


def _heading(text):
    lab = QLabel(text)
    f = lab.font()
    f.setBold(True)
    f.setPointSizeF(f.pointSizeF() + 1)
    lab.setFont(f)
    lab.setContentsMargins(0, 10, 0, 2)
    return lab


class CardView(QScrollArea):
    changed = Signal()                  # the card was saved
    selected = Signal(object)           # ("sound", line) | ("sample", line) | None
    action = Signal(str)                # "sheet", "copy", "folder", "read", "add", "edit", "remove", "plan"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.card = None
        self.studio = None
        self._loading = False
        w = QWidget()
        self.setWidget(w)
        v = QVBoxLayout(w)
        v.setContentsMargins(12, 8, 12, 12)
        self.title = QLabel()
        f = self.title.font(); f.setPointSizeF(f.pointSizeF() + 6); f.setBold(True)
        self.title.setFont(f)
        v.addWidget(self.title)
        self.facts = QLabel()
        self.facts.setWordWrap(True)
        v.addWidget(self.facts)
        self.setup = QLabel()
        self.setup.setWordWrap(True)
        self.setup.setFrameShape(QFrame.StyledPanel)
        self.setup.setContentsMargins(6, 4, 6, 4)
        v.addWidget(self.setup)

        grid = QGridLayout()
        self.name = QLineEdit(); self.name.editingFinished.connect(self._save_fields)
        self.status = QComboBox()
        for k in S.STATUSES:
            self.status.addItem(S.STATUS_LABELS[k], k)
        self.status.activated.connect(lambda *_: self._save_fields())
        self.bpm = QSpinBox(); self.bpm.setRange(0, 300); self.bpm.setSpecialValueText("—")
        self.bpm.editingFinished.connect(self._save_fields)
        self.root = QComboBox(); self.root.addItems(ROOTS); self.root.activated.connect(lambda *_: self._save_fields())
        self.scale = QLineEdit(); self.scale.setPlaceholderText("minor, phrygian …")
        self.scale.editingFinished.connect(self._save_fields)
        self.kit = QComboBox()
        self.kit.addItem("—", "")
        for k in genres.SYNTAKT_KITS:
            self.kit.addItem(genres.kit_label(k), k)
        self.kit.activated.connect(lambda *_: self._save_fields())
        self.rating = QComboBox(); self.rating.addItems(["—", "★", "★★", "★★★", "★★★★", "★★★★★"])
        self.rating.activated.connect(lambda *_: self._save_fields())
        self.tags = QLineEdit(); self.tags.setPlaceholderText("dark, driving …")
        self.tags.editingFinished.connect(self._save_fields)
        for i, (lab, wid) in enumerate([("Name", self.name), ("Status", self.status), ("BPM", self.bpm),
                                        ("Key", self._pair(self.root, self.scale)), ("Syntakt kit", self.kit),
                                        ("Rating", self.rating), ("Tags", self.tags)]):
            grid.addWidget(QLabel(lab), i // 2, (i % 2) * 2)
            grid.addWidget(wid, i // 2, (i % 2) * 2 + 1)
        grid.setColumnStretch(1, 1); grid.setColumnStretch(3, 1)
        v.addLayout(grid)

        v.addWidget(_heading("Sounds"))
        self.sounds = _table(["Synth", "Name", "Patch", "Role", "Plays in", "Slot", "Program the Deluge sends", "State"])
        self.sounds.itemSelectionChanged.connect(self._sound_selected)
        self.sounds.doubleClicked.connect(lambda *_: self.action.emit("edit"))
        v.addWidget(self.sounds)
        row = QHBoxLayout()
        for text, act in (("Add sound…", "add"), ("Edit…", "edit"), ("Remove", "remove"), ("Plan slots", "plan")):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, a=act: self.action.emit(a))
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)

        v.addWidget(_heading("Run sheet"))
        self.run = _table(["Where", "Bar", "Change", "Program", "Sent by"])
        v.addWidget(self.run)
        self.warn = QLabel()
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color:#9a3412;")
        v.addWidget(self.warn)
        row = QHBoxLayout()
        self.prep = QPushButton("Prepare song…")
        self.prep.setToolTip("Put the song's copies on the Take 5 and Sub 37, named for the song, in their song slots. "
                             "Shown first; only blank slots or this song's own copies are written.")
        self.prep.clicked.connect(lambda: self.action.emit("prepare"))
        row.addWidget(self.prep)
        self.set_prog = QPushButton("Set programs in the Deluge song…")
        self.set_prog.setToolTip("Write the program each MIDI clip must send into the Deluge song, so loading it "
                                 "selects the song's copies. Shown first; the old song is kept.")
        self.set_prog.clicked.connect(lambda: self.action.emit("programs"))
        row.addWidget(self.set_prog)
        row.addStretch(1)
        v.addLayout(row)

        v.addWidget(_heading("Patterns"))
        self.pat_label = QLabel()
        self.pat_label.setWordWrap(True)
        v.addWidget(self.pat_label)
        self.patterns = _table([])
        self.patterns.setSelectionMode(QAbstractItemView.NoSelection)
        v.addWidget(self.patterns)

        v.addWidget(_heading("Samples"))
        self.smp_label = QLabel()
        v.addWidget(self.smp_label)
        self.samples = _table(["Sample", "On the Deluge card"])
        self.samples.itemSelectionChanged.connect(self._sample_selected)
        v.addWidget(self.samples)

        v.addWidget(_heading("Mix and notes"))
        form = QFormLayout()
        self.cq = QLineEdit(); self.cq.setPlaceholderText("the CQ-18T scene for this song")
        self.cq.editingFinished.connect(self._save_fields)
        self.mix = QLineEdit(); self.mix.setPlaceholderText("pedals, levels …")
        self.mix.editingFinished.connect(self._save_fields)
        self.notes = QPlainTextEdit(); self.notes.setFixedHeight(90)
        self.notes.focusOutEvent = self._notes_out
        form.addRow("CQ-18T scene", self.cq)
        form.addRow("Mix", self.mix)
        form.addRow("Notes", self.notes)
        v.addLayout(form)
        self.recordings = QLabel()
        self.recordings.setWordWrap(True)
        v.addWidget(self.recordings)

        row = QHBoxLayout()
        for text, act in (("Song sheet", "sheet"), ("Copy as new song…", "copy"), ("Open the song's folder", "folder"),
                          ("Read Deluge", "read")):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, a=act: self.action.emit(a))
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)

    @staticmethod
    def _pair(a, b):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(a)
        h.addWidget(b, 1)
        return w

    # ---------------------------------------------------------------- show
    def show_card(self, card, studio):
        self.card, self.studio = card, studio
        self._loading = True
        d = card.d
        self.title.setText(card.label)
        bits = [genres.genre_for(S.split_id(card.sid)[0]) or card.genre]
        setd = d.get("set") or {}
        if setd.get("id"):
            p = studio.sets.get(setd["id"])
            bits.append(f"pattern set {setd['id']} revision {setd.get('revision')}" +
                        (f" — <b style='color:#9a3412'>revision {p.revision} is newer</b>" if p and p.revision > int(setd.get("revision") or 0) else ""))
        else:
            bits.append("no pattern set")
        if d.get("from"):
            bits.append(f"from {d['from']}")
        dl = d.get("deluge") or {}
        bits.append(f"Deluge song {os.path.basename(dl['file'])} read {dl.get('read', '').replace('T', ' ')}"
                    if dl.get("file") else "Deluge song not read yet")
        self.facts.setText(" · ".join(bits))
        self.setup.setText("<b>To play:</b> " + card.setup_line())
        self.name.setText(card.name)
        self.status.setCurrentIndex(max(0, self.status.findData(card.status)))
        self.bpm.setValue(int(d.get("bpm") or 0))
        k = d.get("key") or {}
        self.root.setCurrentText(k.get("root", ""))
        self.scale.setText(k.get("scale", ""))
        self.kit.setCurrentIndex(max(0, self.kit.findData(card.kit)))
        self.rating.setCurrentIndex(int(d.get("rating") or 0))
        self.tags.setText(", ".join(d.get("tags") or []))
        mix = d.get("mix") or {}
        self.cq.setText(mix.get("cq_scene", ""))
        self.mix.setText(mix.get("notes", ""))
        self.notes.setPlainText(d.get("notes", ""))
        self._fill_sounds()
        self._fill_run()
        self._fill_patterns()
        self._fill_samples()
        rec = os.path.join(card.folder, "Recordings") if card.folder else ""
        files = sorted(os.listdir(rec)) if rec and os.path.isdir(rec) else []
        self.recordings.setText("<b>Recordings:</b> " + (", ".join(files) if files else
                                                          "none yet — drop masters and stems in the song's Recordings folder"))
        self._loading = False

    def _fill_sounds(self):
        c, t = self.card, self.sounds
        t.setRowCount(0)
        for i, s in enumerate(c.sounds()):
            synth = s.get("synth", "")
            name = c.copy_name(s) or s.get("name", "")
            origin = self.studio.label_for(s["origin"]) if s.get("origin") else ("the song's own" if synth == "deluge" else "—")
            plays = ", ".join(c.section_label(x) for x in s.get("plays_in", []))
            copies = genres.SYNTHS.get(synth, {}).get("copies")
            slot = S.slot_text(synth, s.get("slot")) if copies else ""
            prog = S.program_text(synth, s.get("slot")) if copies else ""
            warn = self.studio.slot_warning(c, s) if copies else ""
            if copies and not s.get("slot"):
                state = "no slot yet"
            elif copies and s.get("hash") and s.get("name") == name:
                state = "● on the synth" + (f" ({s['written'].replace('T', ' ')})" if s.get("written") else "")
            elif copies and s.get("hash"):
                state = "○ name changed — Prepare song again"
            elif copies:
                state = "○ not on the synth yet — Prepare song"
            else:
                state = "in the Deluge song" if (c.d.get("deluge") or {}).get("file") else ""
            if warn:
                state = "⚠ " + warn
            t.insertRow(i)
            for j, v in enumerate([genres.synth_label(synth), name, origin, s.get("role", ""), plays, slot, prog, state]):
                t.setItem(i, j, _item(v, i if j == 0 else None, warn or None))
        _fit(t)

    def _fill_run(self):
        rows, warns = self.card.run_sheet()
        t = self.run
        t.setRowCount(0)
        for i, r in enumerate(rows):
            t.insertRow(i)
            for j, v in enumerate([r["where"], r["bar"] or "", f"{genres.synth_label(r['synth'])} → {r['name']}",
                                   r["program"], r["sent_by"]]):
                t.setItem(i, j, _item(v))
        _fit(t)
        msgs = warns + deluge.program_checks(self.card)
        self.warn.setText("\n".join("⚠ " + m for m in msgs))
        self.warn.setVisible(bool(msgs))
        self.set_prog.setEnabled(bool((self.card.d.get("deluge") or {}).get("file")))

    def _fill_patterns(self):
        setd = self.card.d.get("set") or {}
        p = self.studio.sets.get(setd.get("id", "")) if setd else None
        t = self.patterns
        if not p:
            self.pat_label.setText("No pattern set." if not setd else f"Pattern set {setd.get('id')} isn't in "
                                   "Studio › Patterns › Claude.")
            t.setVisible(False)
            return
        t.setVisible(True)
        d = p.data
        secs = [x.get("id") for x in d.get("sections") or []]
        parts = [x.get("id") for x in d.get("parts") or []]
        cells = {(x.get("part"), x.get("section")): x for x in d.get("patterns") or []}
        if not parts:
            parts = sorted({x.get("part") for x in d.get("patterns") or [] if x.get("part")})
        self.pat_label.setText(f"{p.label} · revision {p.revision} · {len(cells)} pattern{'s' if len(cells) != 1 else ''} · "
                               f"{d.get('bpm', '—')} BPM · {d.get('key', {}).get('root', '')} "
                               f"{d.get('key', {}).get('scale', '')}")
        t.clear()
        t.setColumnCount(len(secs) + 1)
        t.setHorizontalHeaderLabels([""] + [self.card.section_label(s) for s in secs])
        t.setRowCount(len(parts))
        for r, part in enumerate(parts):
            t.setItem(r, 0, _item(part))
            for c, sec in enumerate(secs):
                x = cells.get((part, sec))
                t.setItem(r, c + 1, _item(f"{x.get('bars', '')} bars" if x and x.get("bars") else ("●" if x else ""),
                                          tip=x.get("id") if x else None))
        _fit(t)

    def _fill_samples(self):
        t = self.samples
        t.setRowCount(0)
        lines = self.card.samples()
        self.smp_label.setText(f"{len(lines)} sample{'s' if len(lines) != 1 else ''}, from the Deluge song" if lines else
                               "None yet — Read Deluge fills these in from the song file.")
        for i, s in enumerate(lines):
            t.insertRow(i)
            lab = self.studio.label_for(s["id"]) if s.get("id") else "not in the library"
            t.setItem(i, 0, _item(lab, i))
            t.setItem(i, 1, _item(s.get("path", "")))
        _fit(t, 0)
        t.setVisible(bool(lines))

    # ---------------------------------------------------------------- edits
    def _save_fields(self):
        if self._loading or not self.card:
            return
        d = self.card.d
        d["name"] = self.name.text().strip() or d.get("name", "")
        d["status"] = self.status.currentData()
        d["bpm"] = self.bpm.value() or None
        d["key"] = {"root": self.root.currentText(), "scale": self.scale.text().strip()} if self.root.currentText() else {}
        d.setdefault("syntakt", {})["kit"] = self.kit.currentData()
        d["rating"] = self.rating.currentIndex()
        d["tags"] = [x.strip() for x in self.tags.text().split(",") if x.strip()]
        d.setdefault("mix", {})["cq_scene"] = self.cq.text().strip()
        d["mix"]["notes"] = self.mix.text().strip()
        d["notes"] = self.notes.toPlainText().strip()
        self.card.save()
        self.title.setText(self.card.label)
        self.setup.setText("<b>To play:</b> " + self.card.setup_line())
        self._fill_run()
        self.changed.emit()

    def _notes_out(self, ev):
        QPlainTextEdit.focusOutEvent(self.notes, ev)
        self._save_fields()

    def current_sound(self):
        rows = self.sounds.selectionModel().selectedRows() if self.sounds.selectionModel() else []
        if not rows or not self.card:
            return None
        it = self.sounds.item(rows[0].row(), 0)
        i = it.data(Qt.UserRole) if it else None
        return self.card.sounds()[i] if i is not None and i < len(self.card.sounds()) else None

    def _sound_selected(self):
        s = self.current_sound()
        self.selected.emit(("sound", s) if s else None)

    def _sample_selected(self):
        rows = self.samples.selectionModel().selectedRows()
        if rows:
            i = self.samples.item(rows[0].row(), 0).data(Qt.UserRole)
            self.selected.emit(("sample", self.card.samples()[i]))
