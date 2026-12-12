"""Request patterns (spec 11.4) and giving imported and kept patterns a genre and part (11.3)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QSpinBox,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from sm.patterns import model as m
from sm.patterns import request
from sm.patterns.model import NAMES, SCALES


def _part_of(pid: str) -> str:
    """The part a song pattern's ID names — 'PT02 DR Intro' -> 'drums'. Falls back to "" for anything else,
    so a library ID (PTDR001) or a name that says nothing leaves the caller's own default in place."""
    bits = (pid or "").split()
    code = bits[1].upper() if len(bits) > 1 else ""
    for part, c in m.PARTS.items():
        if c == code:
            return part
    return ""


class RequestDialog(QDialog):
    """Request patterns (spec Table 11.4). Copy puts the request on the clipboard to paste into the Music Studio chat."""

    def __init__(self, parent, patterns: list, next_ids=None, genre="Psychill", part="Drums", revise="",
                 songs=None, song_facts=None, song_ids=None, song="", song_feedback=None):
        super().__init__(parent)
        self.next_ids = next_ids              # (code, count) -> ['PCBS015', …], from the registry
        # 1.51: a request is made FOR A SONG by default (Nigel, 12 Dec 2026: *I want to move away from
        # generic genre-based patterns to song-specific patterns*). `song_ids` mints 'PT02 DR', 'PT02 DR2' …
        # inside the song's own folder, where the library's genre registry mints 'PTDR001'.
        self.song_facts = song_facts or (lambda sid: {})
        self.song_ids = song_ids              # (sid, label, code, n, section) -> ['PT02 DR Intro', …]
        # 1.53: the song's feedback.json as it stands, so the request can name what was kept and what was
        # thrown away. Read at build time rather than held, because he judges patterns between requests.
        self.song_feedback = song_feedback or (lambda sid: {})
        self._songs_of = {p.pid: getattr(p, "song", "") for p in patterns}
        self.setWindowTitle("Request patterns")
        self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        intro = QLabel("Fill in what matters; leave the rest and Claude chooses. <b>Copy</b> puts the request on "
                       "the clipboard — paste it into the Music Studio chat.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        form = QFormLayout()
        self.kind = QComboBox()
        self.kind.addItem("New patterns", "")
        # 1.52: a variation KEEPS the pattern he liked and changes what the section needs, where a revision
        # replaces it and keeps its ID. Two different things, so two entries per pattern.
        for p in patterns:
            self.kind.addItem(f"Variations of {p.label}", ("vary", p.pid))
        for p in patterns:
            self.kind.addItem(f"Revise {p.label}", p.pid)
        self.kind.currentIndexChanged.connect(self._update)
        form.addRow("Request", self.kind)
        self.song = QComboBox()
        self.song.addItem("No song — one for the library", "")
        for sid, label in (songs or []):
            self.song.addItem(label, sid)
        if song:
            i = self.song.findData(song)
            if i >= 0:
                self.song.setCurrentIndex(i)
        self.song.currentIndexChanged.connect(self._song_picked)
        form.addRow("For song", self.song)
        gp = QHBoxLayout()
        self.genre = QComboBox(); self.genre.addItems(request.genre_names()); self.genre.setCurrentText(genre)
        self.part = QComboBox(); self.part.addItems(request.PARTS); self.part.setCurrentText(part)
        self.count = QSpinBox(); self.count.setRange(1, 16); self.count.setValue(4)
        gp.addWidget(self.genre); gp.addWidget(self.part); gp.addWidget(QLabel("How many")); gp.addWidget(self.count)
        w = QWidget(); w.setLayout(gp)
        form.addRow("Genre and part", w)
        tk = QHBoxLayout()
        self.key = QComboBox(); self.key.addItem("Any key", ""); self.key.addItems(NAMES)
        self.scale = QComboBox(); self.scale.addItem("Claude's choice of scale", "")
        for sc in SCALES:
            if sc != "chromatic":
                self.scale.addItem(sc, sc)
        tk.addWidget(self.key); tk.addWidget(self.scale)
        w = QWidget(); w.setLayout(tk)
        form.addRow("Key and scale", w)
        self.bars = QComboBox(); self.bars.addItems(["4 bars", "2 bars", "8 bars", "1 bar", "a mix of 2, 4 and 8 bars"])
        form.addRow("Length", self.bars)
        self.bpm = QLineEdit(); self.bpm.setPlaceholderText("e.g. 95–110, or leave for Claude")
        form.addRow("Tempo range", self.bpm)
        self.style = QLineEdit(); self.style.setPlaceholderText("rolling, dark, hypnotic …")
        form.addRow("Style", self.style)
        self.revise = QLineEdit(); self.revise.setPlaceholderText("e.g. fewer ghost hats, more kick variation")
        form.addRow("What to change", self.revise)
        self.secs: list = []
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
        for name in m.SECTIONS:
            box = QCheckBox(name)
            box.stateChanged.connect(self._update)
            h.addWidget(box)
            self.secs.append(box)
        h.addStretch(1)
        self.secs_row = w
        form.addRow("Sections", w)
        # 1.20: which standards the new patterns must also suit, so they arrive declaring them
        self.stds: list = []
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
        for name in m.standards.names(m.STANDARDS):
            if name == (m.DEFAULT_LAYOUT or ""):
                continue
            box = QCheckBox(name)
            box.setToolTip((m.STANDARDS[name].get("about") or "")[:200])
            box.stateChanged.connect(self._update)
            h.addWidget(box)
            self.stds.append(box)
        h.addStretch(1)
        form.addRow("Also suits", w)
        self.ids_lbl = QLabel()
        form.addRow("IDs to use", self.ids_lbl)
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
        for wdg in (self.bpm, self.style, self.revise):
            wdg.textChanged.connect(self._update)
        for wdg in (self.genre, self.part, self.key, self.scale, self.bars):
            wdg.currentIndexChanged.connect(self._update)
        self.count.valueChanged.connect(self._update)
        self.extra.textChanged.connect(self._update)
        if revise:
            self.kind.setCurrentIndex(max(0, self.kind.findData(revise)))
        self._song_picked()

    def varying(self) -> str:
        """The pattern this request makes variations OF, or ""."""
        d = self.kind.currentData()
        return d[1] if isinstance(d, tuple) and d and d[0] == "vary" else ""

    def sections(self) -> list:
        return [b.text() for b in self.secs if b.isChecked()]

    def fields(self) -> dict:
        vary = self.varying()
        new = not self.kind.currentData()
        sid = self.song.currentData()
        facts = self.song_facts(sid) if sid else {}
        part_code = m.PARTS.get(self.part.currentText().lower(), self.part.currentText()[:2].upper())
        if vary and sid and self.song_ids:
            # one ID per ticked section, each minted against what is already in the song's folder
            secs = self.sections()
            label = facts.get("label") or sid
            code = m.PARTS.get(_part_of(vary), part_code)
            ids = [self.song_ids(sid, label, code, 1, sec)[0] for sec in secs] if secs else \
                self.song_ids(sid, label, code, self.count.value())
        elif sid and new and self.song_ids:
            ids = self.song_ids(sid, facts.get("label") or sid, part_code, self.count.value())
        else:
            code = m.pattern_code(self.genre.currentText(), self.part.currentText().lower())
            ids = self.next_ids(code, self.count.value()) if (new and self.next_ids and code) else []
        return {"song": facts, "feedback": self.song_feedback(sid) if sid else {},
                "vary": vary, "vary_what": self.revise.text(), "sections": self.sections(),
                "revise": self.kind.currentData() if not vary else "",
                "revise_what": self.revise.text(), "genre": self.genre.currentText(),
                "part": self.part.currentText(), "count": self.count.value(), "ids": ids,
                "key": self.key.currentData() if self.key.currentIndex() == 0 else self.key.currentText(),
                "scale": self.scale.currentData(), "bars": self.bars.currentText(), "bpm": self.bpm.text().strip(),
                "style": self.style.text(), "extra": self.extra.toPlainText(),
                "standards": [b.text() for b in self.stds if b.isChecked()]}

    def _song_picked(self, *_):
        """A song decides its own genre, key, scale and tempo — they come off its card, so the fields that
        would contradict it are turned off rather than silently ignored."""
        sid = self.song.currentData()
        facts = self.song_facts(sid) if sid else {}
        self.genre.setEnabled(not sid)
        for wdg, val in ((self.key, facts.get("key")), (self.scale, facts.get("scale"))):
            wdg.setEnabled(not sid)
        self.bpm.setPlaceholderText(f"{facts['bpm']} — the song's own" if facts.get("bpm")
                                    else "e.g. 95–110, or leave for Claude")
        self._update()

    def _update(self, *_):
        vary = self.varying()
        new = not self.kind.currentData()
        # A variation belongs to the song its PARENT belongs to, not to whatever the picker was left on:
        # the IDs are minted inside that song's folder and the files are saved there, so a stale pick
        # would put them in another song's folder under its name.
        if vary:
            owner = self._songs_of.get(vary) or ""
            i = self.song.findData(owner) if owner else -1
            if i >= 0 and i != self.song.currentIndex():
                self.song.blockSignals(True)
                self.song.setCurrentIndex(i)
                self.song.blockSignals(False)
        sid = self.song.currentData()
        self.secs_row.setEnabled(bool(vary))
        for wdg in (self.genre, self.part, self.count, self.key, self.scale, self.bars, self.bpm, self.style):
            wdg.setEnabled(new)
        if new and sid:                        # the song's card wins over these three
            for wdg in (self.genre, self.key, self.scale):
                wdg.setEnabled(False)
        self.song.setEnabled(new)
        drums = self.part.currentText() in ("Drums", "Perc")
        for b in self.stds:
            b.setEnabled(new and drums)
        self.revise.setEnabled(not new)
        for wdg in (self.count,):               # a variation's count is however many sections are ticked
            wdg.setEnabled(new and not vary)
        f = self.fields()
        ids = f["ids"]
        if vary:
            self.ids_lbl.setText(", ".join(ids) if ids else "tick the sections you want")
        else:
            self.ids_lbl.setText(("" if not ids else ids[0] if len(ids) == 1 else f"{ids[0]} to {ids[-1]}")
                                 if new else self.kind.currentData())
        self.out.setPlainText(request.build(f))

    def copy(self):
        QApplication.clipboard().setText(self.out.toPlainText())
        QMessageBox.information(self, "Request patterns", "The request is on the clipboard. Paste it into the Music "
                                                          "Studio chat.")


class AssignDialog(QDialog):
    """Give imported and kept patterns a genre and part (spec 11.3): one row each, the part guessed from the name
    first (spec 16.1). result: [(pattern, genre, part)]."""

    def __init__(self, parent, patterns: list, title="Genre and part"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(720, 420)
        self.patterns = patterns
        self.result_value: list = []
        v = QVBoxLayout(self)
        lb = QLabel("Each pattern gets an ID from its genre and part, like PCBS015. The part is guessed from the "
                    "name; change anything that's wrong.")
        lb.setWordWrap(True)
        v.addWidget(lb)
        self.t = QTableWidget(len(patterns), 3)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)   # a report, not a grid
        self.t.setHorizontalHeaderLabels(["Pattern", "Genre", "Part"])
        self.t.verticalHeader().hide()
        self.boxes = []
        for r, p in enumerate(patterns):
            it = QTableWidgetItem(f"{p.name}  ({p.source}, {p.bars} bar{'s' if p.bars != 1 else ''})")
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.t.setItem(r, 0, it)
            g = QComboBox(); g.addItems(request.genre_names())
            if p.genre:
                g.setCurrentText(p.genre.title())
            part = QComboBox(); part.addItems(request.PARTS)
            guess = p.part or m.guess_part(p.name, "", p.kind)
            if guess:
                part.setCurrentText(m.PART_TITLES.get(guess, guess.title()))
            self.t.setCellWidget(r, 1, g); self.t.setCellWidget(r, 2, part)
            self.boxes.append((g, part))
        self.t.resizeColumnsToContents()
        self.t.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self.t, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _ok(self):
        self.result_value = [(p, g.currentText().lower(), part.currentText().lower())
                             for p, (g, part) in zip(self.patterns, self.boxes)]
        self.accept()
