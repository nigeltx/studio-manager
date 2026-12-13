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


def section_order(secs: list) -> list:
    """The sections in the song's own order (`model.SECTIONS`). 1.59 put the Chorus first as the main
    pattern the others varied from; 1.60 took variations out, so it is just one more section."""
    secs = [x for x in secs if x]
    return [x for x in m.SECTIONS if x in secs] + [x for x in secs if x not in m.SECTIONS]


NEW, REPLACE = "new", "replace"


class RequestDialog(QDialog):
    """Request patterns (spec Table 11.4). Copy puts the request on the clipboard to paste into the Music Studio chat.

    1.60 (Nigel, 13 Dec 2026: *We need to remove the variation functionality because all requests will be
    new ... The request type should be either new or replace. If replace, the drop down should show the
    existing patterns for that song and the request should be populated with the selected pattern's section*):
    NEW asks for one pattern per ticked section, each on its own, named with a letter ("Intro A") that a later
    request moves on ("Intro B") and a delete frees again; REPLACE picks one of the song's patterns and asks
    for a new one in its place under the same ID. A song still fills in its genre, tempo, key and scale and
    locks them (1.59). Nothing is ticked to start with: 1.59 ticked the Chorus, and a request for an Intro
    then quietly asked for a Chorus as well."""

    def __init__(self, parent, patterns: list, next_ids=None, genre="Psychill", part="Drums", revise="",
                 songs=None, song_facts=None, song_ids=None, song="", song_feedback=None):
        super().__init__(parent)
        self.next_ids = next_ids              # (code, count) -> ['PCBS015', …], from the registry
        self.song_facts = song_facts or (lambda sid: {})
        self.song_ids = song_ids              # (sid, label, code, n, section) -> ['PT02 DR Intro A', …]
        self.song_feedback = song_feedback or (lambda sid: {})
        self.patterns = list(patterns)
        self._by_id = {p.pid: p for p in self.patterns}
        self._typed = {"genre": genre, "key": 0, "scale": 0, "bpm": ""}   # what a library request had
        self._new_part, self._new_bars = part, "4 bars"
        self.setWindowTitle("Request patterns")
        self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        intro = QLabel("Fill in what matters; leave the rest and Claude chooses. <b>Copy</b> puts the request on "
                       "the clipboard — paste it into the Music Studio chat.")
        intro.setWordWrap(True)
        v.addWidget(intro)
        form = QFormLayout()
        self.kind = QComboBox()
        self.kind.addItem("New patterns", NEW)
        self.kind.addItem("Replace a pattern", REPLACE)
        form.addRow("Request", self.kind)
        self.song = QComboBox()
        self.song.addItem("No song — one for the library", "")
        for sid, label in (songs or []):
            self.song.addItem(label, sid)
        form.addRow("For song", self.song)
        self.pick = QComboBox()
        self.pick.setToolTip("The pattern to replace. Its ID and section stay; the old pattern is not kept.")
        form.addRow("Pattern", self.pick)
        self.pick_row = self.pick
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
            box.stateChanged.connect(self._update)
            h.addWidget(box)
            self.secs.append(box)
        h.addStretch(1)
        self.secs_row = w
        form.addRow("Sections", w)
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
        self.copy_btn = bb.addButton("Copy", QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Close)
        self.copy_btn.clicked.connect(self.copy)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._form = form
        if song:
            i = self.song.findData(song)
            if i >= 0:
                self.song.setCurrentIndex(i)
        if revise and revise in self._by_id:           # "Replace with Claude…" on a pattern
            owner = getattr(self._by_id[revise], "song", "") or ""
            i = self.song.findData(owner) if owner else 0
            self.song.setCurrentIndex(max(0, i))
            self.kind.setCurrentIndex(1)
        self._fill_picks(revise)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.song.currentIndexChanged.connect(self._song_picked)
        self.pick.currentIndexChanged.connect(self._picked)
        for wdg in (self.bpm, self.style, self.revise):
            wdg.textChanged.connect(self._update)
        for wdg in (self.genre, self.part, self.key, self.scale, self.bars):
            wdg.currentIndexChanged.connect(self._update)
        self.extra.textChanged.connect(self._update)
        self._song_picked(refill=False)
        self._picked()

    # ------------------------------------------------------------------ state
    def mode(self) -> str:
        return self.kind.currentData() or NEW

    def replacing(self):
        """The pattern a Replace request is for, or None."""
        return self._by_id.get(self.pick.currentData() or "") if self.mode() == REPLACE else None

    def sections(self) -> list:
        """The ticked sections, in the song's order."""
        return section_order([b.text() for b in self.secs if b.isChecked()])

    def _song_patterns(self) -> list:
        sid = self.song.currentData() or ""
        if sid:
            return [p for p in self.patterns if (getattr(p, "song", "") or "") == sid]
        return [p for p in self.patterns if not (getattr(p, "song", "") or "")]

    def _fill_picks(self, want=""):
        cur = want or self.pick.currentData() or ""
        self.pick.blockSignals(True)
        self.pick.clear()
        for p in sorted(self._song_patterns(), key=lambda p: p.pid):
            self.pick.addItem(p.label, p.pid)
        i = self.pick.findData(cur) if cur else -1
        self.pick.setCurrentIndex(i if i >= 0 else (0 if self.pick.count() else -1))
        self.pick.blockSignals(False)

    def _kind_changed(self, *_):
        if self.mode() == NEW:                       # back from Replace: give back what was locked
            self.part.blockSignals(True); self.bars.blockSignals(True)
            self.part.setCurrentText(self._new_part); self.bars.setCurrentText(self._new_bars)
            self.part.blockSignals(False); self.bars.blockSignals(False)
            for b in self.secs:
                b.blockSignals(True); b.setChecked(False); b.blockSignals(False)
        else:
            self._new_part, self._new_bars = self.part.currentText(), self.bars.currentText()
        self._picked()

    def _picked(self, *_):
        """Replace: the picked pattern's part, length, style and section fill the form and are locked, because
        the new pattern takes its place and its ID."""
        p = self.replacing()
        if p is not None:
            for wdg in (self.part, self.bars, self.style):
                wdg.blockSignals(True)
            title = m.PART_TITLES.get(p.part, "") or m.PART_TITLES.get(_part_of(p.pid), "")
            if title:
                self.part.setCurrentText(title)
            b = f"{p.bars} bar{'s' if p.bars != 1 else ''}" if p.bars else ""
            if b and self.bars.findText(b) < 0:
                self.bars.addItem(b)
            if b:
                self.bars.setCurrentText(b)
            self.style.setText(", ".join(p.style) if isinstance(getattr(p, "style", None), list)
                               else (getattr(p, "style", "") or ""))
            for wdg in (self.part, self.bars, self.style):
                wdg.blockSignals(False)
            base = self._section_of(p).split(" ")[0] if self._section_of(p) else ""
            for box in self.secs:
                box.blockSignals(True); box.setChecked(box.text() == base); box.blockSignals(False)
        self._update()

    def _section_of(self, p) -> str:
        """The section a pattern is for, as its ID says it ("IM02 DR Intro A" -> "Intro A"), which is the
        truth for a song pattern; a library pattern's ID says none, so its own field answers."""
        from sm.patterns import library as L
        sec = L.section_of(p.pid, getattr(p, "song", "") or "")
        if sec:
            return sec
        own = p.section or ""
        return own if own[:1].isupper() else ""        # an archived set's "s1" is not a section

    def fields(self) -> dict:
        sid = self.song.currentData()
        facts = self.song_facts(sid) if sid else {}
        own = bool(sid)
        base = {"song": facts, "feedback": self.song_feedback(sid) if sid else {},
                "genre": facts.get("genre") or self.genre.currentText(), "part": self.part.currentText(),
                "key": "" if own else (self.key.currentData() if self.key.currentIndex() == 0
                                       else self.key.currentText()),
                "scale": "" if own else self.scale.currentData(), "bars": self.bars.currentText(),
                "bpm": "" if own else self.bpm.text().strip(),
                "style": self.style.text(), "extra": self.extra.toPlainText()}
        if self.mode() == REPLACE:
            p = self.replacing()
            sec = self._section_of(p) if p is not None else ""
            return dict(base, mode=REPLACE, replace=p.pid if p is not None else "", replace_section=sec,
                        replace_what=self.revise.text(), sections=[sec] if sec else [],
                        ids=[p.pid] if p is not None else [], count=1)
        secs = self.sections()
        part_code = m.PARTS.get(self.part.currentText().lower(), self.part.currentText()[:2].upper())
        if sid and self.song_ids:
            # one ID per ticked section, each the next free letter in the song's folder: Intro A, Intro B …
            label = facts.get("label") or sid
            ids = [self.song_ids(sid, label, part_code, 1, sec)[0] for sec in secs]
            from sm.patterns import library as L
            named = [L.section_of(i, sid) or s for i, s in zip(ids, secs)]
        else:
            code = m.pattern_code(self.genre.currentText(), self.part.currentText().lower())
            ids = self.next_ids(code, max(1, len(secs))) if (self.next_ids and code) else []
            named = secs
        return dict(base, mode=NEW, sections=named, ids=ids, count=max(1, len(secs)))

    def _song_picked(self, *_, refill=True):
        """A song decides its own genre, key, scale and tempo. They come off its card and are SHOWN in the
        fields, locked, so what the dialog says is what the request says; picking no song puts back what a
        library request had. It also decides which patterns Replace can pick from."""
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
        if refill:
            self._fill_picks()
            self._picked()
        else:
            self._update()

    def _update(self, *_):
        new = self.mode() == NEW
        sid = self.song.currentData()
        self._form.setRowVisible(self.pick, not new)
        self._form.setRowVisible(self.revise, not new)
        self.secs_row.setEnabled(new)
        for wdg in (self.part, self.bars, self.style):
            wdg.setEnabled(new)
        for wdg in (self.genre, self.key, self.scale, self.bpm):   # the song's card wins over these
            wdg.setEnabled(not sid)
        f = self.fields()
        ready = True
        if new:
            if sid and not f["sections"]:
                self.ids_lbl.setText("tick the sections you want — one new pattern each")
                ready = False
            else:
                self.ids_lbl.setText(", ".join(f["ids"]))
        else:
            if not f["replace"]:
                self.ids_lbl.setText("this song has no patterns to replace yet")
                ready = False
            else:
                self.ids_lbl.setText(f["replace"] + " — same ID; the old pattern is overwritten, not kept")
        self.copy_btn.setEnabled(ready)
        self.out.setPlainText(request.build(f) if ready else "")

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
