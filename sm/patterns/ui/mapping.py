"""The mapping card (1.20) — Nigel, 3 December 2026: *I would need a card to help make the mapping obvious and easy*.

Voices down the left, one column per standard, each cell saying where that voice lands in that standard's own
terms: a row for a Deluge kit, a note for GM, a pad for an MPC. A blank cell
means the standard can't express that voice and carries the reason. With a pattern selected, the voices it
actually uses are marked — amber where the standard would leave one out, rust where it would lose the kick — so
a translation's cost is visible before anything is sent anywhere.

Cells are editable: type a place in the standard's own words, or clear one to say it has no home. An edited
built-in becomes Nigel's, kept in Patterns\\_Studio Manager\\standards.json so it survives the next release.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout

from sm.patterns import model as m
from sm.patterns import standards as S
from sm.ui import style

AMBER_BG, RUST_FG, MUTED_FG = "#fde8d0", "#7c2d12", "#737373"


OWN = ""                      # the tick that means "each pattern's own standard"
# This has moved twice and both moves are worth keeping, because each was a correction of a belief:
#   1.22  GM1, believing the MPC's pads answered General MIDI note numbers. They do not.
#   1.24  MPC Factory, once Akai's chromatic C1 default was known - six voices that play a stock kit untouched.
#   1.25  DRUMS-2, because Nigel chose to standardise on it and align his kits to it instead (3 Dec 2026:
#         *we simply standardize on drums-2 for the app and the deluge, and i will make sure the kits align*).
#         DRUMS-2 is now sixteen rows, which is exactly one MPC bank, so the MPC is served by a kit built to
#         DRUMS-2 rather than by a second translation. GM1 and MPC Factory stay in the registry, unticked.
#   1.33.1 MPC DRUMS-2 (renamed plain "MPC" in 1.33.2, which also dropped MPC Factory: once every kit answers
#         the full map there is nothing left for a guess at six pads to do), because 1.33 stopped waiting
#         for the kits to be aligned by hand and aligned them: all
#         441 drum programs on the card and the internal drive now answer that standard's notes. Sending in
#         DRUMS-2 writes sixteen rows that a Deluge MIDI kit has to be laid out by hand to match; sending in
#         MPC DRUMS-2 writes rows in note order from 35, which is what a plain Deluge MIDI kit already is.
#         It also settles the one voice the two disagree on: perc is 56 on every normalized kit, which is
#         where this standard puts it and where GM1 does not (GM1's perc is 75, its perc3 is 56).
#  1.57  DRUMS-3 (Nigel, 12 Dec 2026: *Migrate to the drums-3 standard*). Sixteen voices on MPC bank A, pad =
#         note - 35, and the kits on the card were MOVED to it - the sounds themselves, not the note map, which
#         is chromatic again. A Deluge MIDI kit for it is sixteen rows from 36. `migrations._drums3_send` moves
#         a saved ["MPC"] across once, since a saved choice wins over this line.
#  1.58  still DRUMS-3, and now also what the library is WRITTEN in, so a DRUMS-3 send is each pattern's own
#         rows, untranslated, and "" and "DRUMS-3" are one file. DRUMS-2 is retired and cannot be ticked.
DEFAULT_SENDS = ["DRUMS-3"]


def reach(std: dict) -> str:
    """1.23: what the app can actually DO with a standard, which is not the same as what it can describe.
    "deluge" — a send can write it (a kit's rows, or notes with a base note, which is a kit in GM order).
    "card"   — it can be described, edited and printed, and nothing can write to it yet.
    1.46 dropped "demo", which was kept for a standard that could be played but not written: its only kind
    was tracks and its only writer Send demo, and both were gone. The card still says this per column,
    because a standard can be describable without being sendable."""
    if S.is_deluge_kit(std):
        return "deluge"
    if std.get("deluge_kit"):
        # 1.64: the Syntakt. Nothing is sent in it - DRUMS-3 patterns go as they are - but Kits writes the
        # Deluge kit whose rows send its notes, so it is more than a description.
        return "kit"
    return "card"


REACH_WORDS = {"deluge": "sent to the Deluge",
               "kit": "played through a Deluge kit that Kits › Deluge drum kits… writes; patterns go in DRUMS-3",
               "card": "described and printed only — nothing can write to it yet"}


def chosen_standards() -> list:
    """1.22: every standard a send writes, as ticked on the card. One send can now write a pattern in several,
    so this is a list; "" in it means each pattern's own. Falls back to 1.20's single setting, then to
    DEFAULT_SENDS. A saved setting wins, so this default only decides what an untouched install sends."""
    v = style.ui_get("send_standards")
    if isinstance(v, list):
        # 1.58: a retired name cannot be sent - `translated_rows` would refuse it as unknown and take the whole
        # send down. `migrations._drums2_send` moves a saved DRUMS-2 tick across; this covers a second PC.
        live = _dedupe(S.resolve(x) for x in v if isinstance(x, str) and not S.retired(x))
        return live if live or not v else list(DEFAULT_SENDS)
    old = style.ui_get("send_standard")
    return _dedupe([S.resolve(old)]) if old and not S.retired(old) else list(DEFAULT_SENDS)


def _dedupe(names) -> list:
    """1.33.2: two old names can resolve to the same one (MPC DRUMS-2 and MPC Factory both became MPC), and a
    tick list with the same standard twice would plan the same file twice. Order is kept."""
    out: list = []
    for n in names:
        if n not in out:
            out.append(n)
    return out


def set_chosen_standards(names: list) -> None:
    style.ui_set("send_standards", list(names))


class MappingCard(QDialog):
    def __init__(self, parent, root: str = "", pattern=None, patterns=None):
        super().__init__(parent)
        self.setWindowTitle("Drum mapping standards")
        self.root = root
        self.std = m.STANDARDS
        self.patterns = list(patterns or [])
        self.pattern = pattern
        self.resize(900, 620)
        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel("Drum mapping standards"), big=True))
        v.addWidget(style.muted(QLabel(
            "A pattern is written in one standard and says which others it is good for. Each cell is where that "
            "voice lands on the device; an empty cell means the standard cannot express it, and why.")))

        top = QHBoxLayout()
        top.addWidget(QLabel("Mark the voices used by"))
        self.pick = QComboBox()
        self.pick.addItem("— no pattern —", None)
        for p in self.patterns:
            if p.kind in ("kit", "drum"):
                self.pick.addItem(p.label, p)
        if pattern is not None and pattern.kind in ("kit", "drum"):
            i = self.pick.findText(pattern.label)
            if i >= 0:
                self.pick.setCurrentIndex(i)
        self.pick.currentIndexChanged.connect(self._fill)
        top.addWidget(self.pick, 1)
        add = QPushButton("Add a standard…")
        add.clicked.connect(self._add)
        top.addWidget(add)
        self.print_btn = QPushButton("Print…")
        self.print_btn.clicked.connect(self._print)
        top.addWidget(self.print_btn)
        v.addLayout(top)

        self.table = QTableWidget()
        style.table(self.table, stretch_last=False)
        # The one table in the app that is meant to be typed into — a mapping is edited here. Even so it takes a
        # deliberate double-click, not Qt's defaults, so a single click on a cell never turns it into a text box
        # (1.19's fault in the kit list).
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.table.setAlternatingRowColors(True)
        self.table.itemChanged.connect(self._edited)
        v.addWidget(self.table, 1)

        # Which standards a send writes. Several at once since 1.22, so one send can keep one machine's file and
        # the MPC's both current; "" is each pattern's own.
        row = QHBoxLayout()
        row.addWidget(QLabel("Send drums to the Deluge as"))
        want = chosen_standards()
        self.sends: dict = {}
        for name, label in [(OWN, "each pattern's own")] + [(n, n) for n in S.names(self.std)
                                                            if S.is_deluge_kit(self.std[n])]:
            box = QCheckBox(label)
            box.setChecked(name in want)
            box.toggled.connect(self._sends_changed)
            self.sends[name] = box
            row.addWidget(box)
        row.addStretch(1)
        v.addLayout(row)
        # 1.21: say where the file lands, because one pattern can now be on the card in two standards at once.
        self.naming = style.muted(QLabel(""))
        self.naming.setWordWrap(True)
        v.addWidget(self.naming)
        # 1.23: a standard can be described here that the app cannot write to. Say which is which, so a column
        # added for a machine is not mistaken for a machine the app can send to.
        self.reach = style.muted(QLabel(""))
        self.reach.setWordWrap(True)
        v.addWidget(self.reach)
        self._sends_changed()

        self.note = style.muted(QLabel(""))
        self.note.setWordWrap(True)
        v.addWidget(self.note)

        bb = QDialogButtonBox()
        bb.addButton("Save", QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Close)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._filling = False
        self._fill()
        self._say_reach()

    # ------------------------------------------------------------------ what a send writes
    def _say_reach(self):
        groups: dict = {}
        for n in self._names():
            groups.setdefault(reach(self.std[n]), []).append(n)
        bits = [f"<b>{', '.join(ns)}</b> — {REACH_WORDS[k]}" for k, ns in groups.items() if ns]
        self.reach.setText("What the app can do with each: " + " · ".join(bits) + ".")

    def _sends_changed(self, *_):
        picked = [n for n, b in self.sends.items() if b.isChecked()]
        set_chosen_standards(picked)
        if not picked:
            self.naming.setText("<b>Nothing ticked</b> — a send would write no drum patterns. Tick at least one.")
            return
        # 1.33.3: the suffix appears only when a send writes more than one standard, because that is the only
        # time it is telling two files apart. The example only makes sense for a standard the library is not
        # already written in: a DRUMS-3 pattern sent as DRUMS-3 keeps its plain name either way.
        extra = [n for n in picked if n and n != S.WRITTEN_IN]
        words = ", ".join(n or "each pattern's own" for n in picked)
        note = f"A send writes {style.plural(len(picked), 'file')} per drum pattern: {words}."
        if len(picked) > 1 and extra:
            note += (f' With more than one ticked, a standard that is not the pattern\'s own goes on the end '
                     f'of the file name — "PCDR014 Drums {extra[0]}.XML" beside "PCDR014 Drums.XML" — so they '
                     "sit on the card together rather than replacing each other.")
        elif extra:
            note += (' It keeps the plain name — "PCDR014 Drums.XML" — so a send replaces the file already '
                     "there rather than leaving a second one beside it. Tick a second standard and each one "
                     "takes its own name.")
        self.naming.setText(note)

    # ------------------------------------------------------------------ the grid
    def _names(self) -> list:
        return S.names(self.std)

    def _used(self) -> list:
        p = self.pick.currentData()
        return m.voices_of(p) if p is not None else []

    def _fill(self, *_):
        self._filling = True
        names = self._names()
        used = self._used()
        self.table.clear()
        self.table.setColumnCount(len(names) + 1)
        self.table.setRowCount(len(S.VOICES))
        own = getattr(self.pick.currentData(), "kit_layout", "")
        self.table.setHorizontalHeaderLabels(
            ["Voice"] + [f"{n}  ·  written in" if n == own else n for n in names])
        for r, (voice, label) in enumerate(S.VOICES):
            head = QTableWidgetItem(label)
            head.setFlags(head.flags() & ~Qt.ItemIsEditable)
            if voice in used:
                f = head.font(); f.setBold(True); head.setFont(f)
                head.setToolTip("this pattern uses it")
            self.table.setItem(r, 0, head)
            for c, name in enumerate(names, start=1):
                std = self.std[name]
                it = QTableWidgetItem(S.text(std, voice))
                at = S.place(std, voice)
                if at is None:
                    it.setText("—")
                    it.setToolTip(S.why_not(std, voice))
                    it.setForeground(QBrush(QColor(MUTED_FG)))
                    if voice in used:
                        if voice in S.CRITICAL:
                            it.setText("—  lost")
                            it.setForeground(QBrush(QColor(RUST_FG)))
                            f = it.font(); f.setBold(True); it.setFont(f)
                        else:
                            it.setText("—  left out")
                            it.setBackground(QBrush(QColor(AMBER_BG)))
                            it.setForeground(QBrush(QColor(RUST_FG)))
                else:
                    others = S.shared(std, voice)
                    if others:
                        it.setToolTip("shared with " + ", ".join(S.VOICE_LABELS.get(o, o).lower() for o in others))
                        it.setText(S.text(std, voice) + "  ·  shared")
                self.table.setItem(r, c, it)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        for c in range(1, len(names) + 1):
            self.table.horizontalHeader().setSectionResizeMode(c, QHeaderView.Stretch)
        self._filling = False
        self._say()

    def _say(self):
        p = self.pick.currentData()
        if p is None:
            kinds = ", ".join(f"{n} ({self.std[n].get('device') or self.std[n].get('kind')})" for n in self._names())
            self.note.setText(f"{style.plural(len(self._names()), 'standard')}: {kinds}. "
                              "Pick a pattern above to see what a translation would cost it.")
            return
        used = self._used()
        bits = []
        for name in self._names():
            std = self.std[name]
            left = S.unplaced(used, std)
            stops = S.blocked(used, std)
            if stops:
                bits.append(f"<b>{name}: cannot take it</b> — no place for the "
                            + ", ".join(S.VOICE_LABELS.get(v, v).lower() for v in stops))
            elif left:
                bits.append(f"{name}: leaves out "
                            + ", ".join(S.VOICE_LABELS.get(v, v).lower() for v in left))
            else:
                bits.append(f"{name}: all {len(used)} voices place")
        self.note.setText(f"<b>{p.label}</b> uses {style.plural(len(used), 'voice')}. " + " · ".join(bits))

    # ------------------------------------------------------------------ editing
    def _edited(self, it: QTableWidgetItem):
        if self._filling or it.column() == 0:
            return
        name = self._names()[it.column() - 1]
        std = self.std[name]
        voice = S.VOICES[it.row()][0]
        said = it.text().strip()
        if said.startswith("—") or not said:
            S.set_place(std, voice, None, f"{S.VOICE_LABELS[voice]} has no place in {name} (set here)")
        else:
            S.set_place(std, voice, S.parse(std, said))
        self._rebuild_tables()
        self._fill()

    @staticmethod
    def _rebuild_tables():
        """The model's LAYOUTS and OLD_TO_NOW are built from the registry, so an edit has to rebuild them
        before anything reads a row order again."""
        m.rebuild_from_standards()

    def _add(self):
        name, ok = QInputDialog.getText(self, "Add a standard", "Name — GM2, MPC Kit …")
        name = (name or "").strip()
        if not ok or not name:
            return
        if name in self.std:
            QMessageBox.information(self, "Add a standard", f"{name} is already here.")
            return
        d = QDialog(self)
        d.setWindowTitle(f"Add {name}")
        f = QFormLayout(d)
        kind = QComboBox()
        for k, text in (("rows", "rows — a Deluge kit, counted from the bottom row"),
                        ("notes", "notes — MIDI note numbers, like General MIDI"),
                        ("pads", "pads — a pad number, like an MPC drum program")):
            kind.addItem(text, k)
        f.addRow("Addressed by", kind)
        dev = QComboBox(); dev.setEditable(True)
        dev.addItems(["Deluge kit", "a General MIDI kit", "Akai MPC"])
        f.addRow("Device", dev)
        pos = QSpinBox(); pos.setRange(1, 1024); pos.setValue(16)
        f.addRow("How many places", pos)
        warn = style.muted(QLabel(""))
        warn.setWordWrap(True)

        def say(*_):
            k = kind.currentData()
            r = "deluge" if k == "rows" else "card"
            extra = (" A notes standard becomes sendable once you give it a bottom note on the card, the way GM1 "
                     "has one." if k == "notes" else "")
            warn.setText(f"The app can have this {REACH_WORDS[r]}.{extra}")
        kind.currentIndexChanged.connect(say)
        say()
        f.addRow("", warn)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
        f.addRow(bb)
        if d.exec() != QDialog.Accepted:
            return
        self.std[name] = {"kind": kind.currentData(), "device": dev.currentText().strip(),
                          "positions": pos.value(), "places": {}, "cant": {}, "mine": True,
                          "about": "Added here."}
        self._fill()

    # ------------------------------------------------------------------ out
    def _save(self):
        mine = {n: s for n, s in self.std.items() if s.get("mine")}
        if not self.root:
            QMessageBox.information(self, "Drum mapping standards",
                                    "There is no Studio folder set, so there is nowhere to keep these yet.")
            return
        try:
            S.save(self.root, mine)
        except OSError as e:
            QMessageBox.warning(self, "Drum mapping standards", style.friendly(str(e)))
            return
        self._rebuild_tables()
        self.accept()

    def _print(self):
        from sm.patterns import mapsheet
        try:
            path = mapsheet.write(self.std, self.root, self.pick.currentData())
        except OSError as e:
            QMessageBox.warning(self, "Print", style.friendly(str(e)))
            return
        mapsheet.open_it(path)
