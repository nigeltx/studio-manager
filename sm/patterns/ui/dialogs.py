"""Request patterns (spec 11.4) and giving imported and kept patterns a genre and part (11.3)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit,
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


MAIN_SECTION = "Chorus"     # 1.59: the main pattern of a song; the other sections are variations of it


def section_order(secs: list) -> list:
    """The sections in the order a request asks for them: the main one (Chorus) first, because the others are
    built off it, then the rest in the song's own order (`model.SECTIONS`)."""
    secs = [x for x in secs if x]
    return ([MAIN_SECTION] if MAIN_SECTION in secs else []) + [x for x in secs if x != MAIN_SECTION]


class RequestDialog(QDialog):
    """Request patterns (spec Table 11.4). Copy puts the request on the clipboard to paste into the Music Studio chat.

    1.59 (Nigel, 12 Dec 2026: *The genre, bpm, and key should inherit from the song. Sections should be
    pickable. Number of versions can be removed because that will come from what is selected in sections.
    The chorus will always default as the main pattern, with variations usually built off of that*):
    a song fills in its genre, tempo, key and scale and locks them; the ticked sections ARE the patterns
    asked for, one each; and Chorus is ticked by default as the main pattern the others vary from."""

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
        self._was_vary = None                 # which mode the section ticks were last set up for
        self._typed = {"genre": genre, "key": 0, "scale": 0, "bpm": ""}   # what a library request had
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
        gp.addWidget(self.genre); gp.addWidget(self.part)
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
        form.addRow("Tempo", self.bpm)
        self.style = QLineEdit(); self.style.setPlaceholderText("rolling, dark, hypnotic …")
        form.addRow("Style", self.style)
        self.revise = QLineEdit(); self.revise.setPlaceholderText("e.g. fewer ghost hats, more kick variation")
        form.addRow("What to change", self.revise)
        self.secs: list = []
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
        for name in m.SECTIONS:
            box = QCheckBox(name)
            if name == MAIN_SECTION:
                box.setToolTip("The main pattern. The other sections ticked are variations of it.")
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
        self.ids_lbl.setWordWrap(True)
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
        self.extra.textChanged.connect(self._update)
        if revise:
            self.kind.setCurrentIndex(max(0, self.kind.findData(revise)))
        self._song_picked()

    def varying(self) -> str:
        """The pattern this request makes variations OF, or ""."""
        d = self.kind.currentData()
        return d[1] if isinstance(d, tuple) and d and d[0] == "vary" else ""

    def sections(self) -> list:
        """The ticked sections, the main one first (`section_order`)."""
        return section_order([b.text() for b in self.secs if b.isChecked()])

    def fields(self) -> dict:
        vary = self.varying()
        new = not self.kind.currentData()
        sid = self.song.currentData()
        facts = self.song_facts(sid) if sid else {}
        secs = self.sections()
        part_code = m.PARTS.get(self.part.currentText().lower(), self.part.currentText()[:2].upper())
        if sid and (new or vary) and self.song_ids:
            # one ID per ticked section, each minted against what is already in the song's folder; with
            # none ticked, one pattern with no section in its name
            label = facts.get("label") or sid
            code = m.PARTS.get(_part_of(vary), part_code) if vary else part_code
            ids = [self.song_ids(sid, label, code, 1, sec)[0] for sec in secs] if secs else \
                self.song_ids(sid, label, code, 1)
        elif new:
            code = m.pattern_code(self.genre.currentText(), self.part.currentText().lower())
            ids = self.next_ids(code, max(1, len(secs))) if (self.next_ids and code) else []
        else:
            ids = []
        # 1.59: with a song, its own genre, key, scale and tempo go in the request - the fields only SHOW
        # them - so `request.build` captions them as the song's rather than as something typed
        own = bool(sid)
        return {"song": facts, "feedback": self.song_feedback(sid) if sid else {},
                "vary": vary, "vary_what": self.revise.text(), "sections": secs,
                "revise": self.kind.currentData() if not vary else "",
                "revise_what": self.revise.text(), "genre": facts.get("genre") or self.genre.currentText(),
                "part": self.part.currentText(), "count": max(1, len(secs)), "ids": ids,
                "key": "" if own else (self.key.currentData() if self.key.currentIndex() == 0
                                       else self.key.currentText()),
                "scale": "" if own else self.scale.currentData(), "bars": self.bars.currentText(),
                "bpm": "" if own else self.bpm.text().strip(),
                "style": self.style.text(), "extra": self.extra.toPlainText(),
                "standards": [b.text() for b in self.stds if b.isChecked()]}

    def _song_picked(self, *_):
        """A song decides its own genre, key, scale and tempo. They come off its card and are SHOWN in the
        fields, locked, so what the dialog says is what the request says; picking no song puts back what a
        library request had."""
        sid = self.song.currentData()
        facts = self.song_facts(sid) if sid else {}
        for wdg in (self.genre, self.key, self.scale, self.bpm):
            wdg.blockSignals(True)
        if sid:
            if not getattr(self, "_showing_song", False):      # keep what was typed for the library
                self._typed = {"genre": self.genre.currentText(), "key": self.key.currentIndex(),
                               "scale": self.scale.currentIndex(), "bpm": self.bpm.text()}
            if facts.get("genre"):
                self.genre.setCurrentText(facts["genre"])
            ki = self.key.findText(facts.get("key") or "") if facts.get("key") else 0
            self.key.setCurrentIndex(max(0, ki))
            si = self.scale.findData(facts.get("scale") or "") if facts.get("scale") else 0
            self.scale.setCurrentIndex(max(0, si))
            self.bpm.setText(str(facts.get("bpm") or ""))
            self.bpm.setPlaceholderText("not on the song's card — Claude chooses")
            self._showing_song = True
        elif getattr(self, "_showing_song", False):
            self.genre.setCurrentText(self._typed["genre"])
            self.key.setCurrentIndex(self._typed["key"])
            self.scale.setCurrentIndex(self._typed["scale"])
            self.bpm.setText(self._typed["bpm"])
            self.bpm.setPlaceholderText("e.g. 95–110, or leave for Claude")
            self._showing_song = False
        for wdg in (self.genre, self.key, self.scale, self.bpm):
            wdg.blockSignals(False)
        self._update()

    def _set_default_sections(self, vary: bool):
        """New patterns start with the main section, Chorus, ticked; variations are usually OF the chorus,
        so they start with nothing ticked. Done when the mode changes, never over his own ticks."""
        if self._was_vary is vary:
            return
        self._was_vary = vary
        for b in self.secs:
            b.blockSignals(True)
            b.setChecked(b.text() == MAIN_SECTION and not vary)
            b.blockSignals(False)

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
                self.song.setCurrentIndex(i)          # through `_song_picked`, so its facts are shown
                return
        if new or vary:
            self._set_default_sections(bool(vary))
        sid = self.song.currentData()
        self.secs_row.setEnabled(bool(new or vary))
        for wdg in (self.part, self.bars, self.style):
            wdg.setEnabled(new)
        for wdg in (self.genre, self.key, self.scale, self.bpm):   # the song's card wins over these
            wdg.setEnabled(new and not sid)
        self.song.setEnabled(new)
        drums = self.part.currentText() in ("Drums", "Perc")
        for b in self.stds:
            b.setEnabled(new and drums)
        self.revise.setEnabled(not new)
        f = self.fields()
        ids = f["ids"]
        if new or vary:
            secs = f["sections"]
            if secs and len(ids) == len(secs):
                self.ids_lbl.setText(", ".join(ids))
            elif vary and not secs:
                self.ids_lbl.setText("tick the sections you want")
            else:
                self.ids_lbl.setText(", ".join(ids) if ids else "")
        else:
            self.ids_lbl.setText(self.kind.currentData())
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
