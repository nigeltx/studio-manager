"""The arrangement grid on the song card (1.70, spec 34.2): sections across, tracks down, every column the same
width however long the section is - Nigel asked for exactly that, 19 Dec 2026: *all of the same visual size*.

It shows and it names. It has no way to move, add or delete a clip: arranging stays on the Deluge. What it knows
is in sm/grid.py; this only draws it and says what was clicked."""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPalette, QPen
from PySide6.QtWidgets import (QHBoxLayout, QInputDialog, QLabel, QMenu, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from sm import grid as G
from sm.instruments.deluge import arranger
from sm.ui import look, style

LABEL_W, COL_W, HEAD_H, ROW_H, GAP = 118, 64, 42, 32, 4
# a transition's gold: (fill, text) light, then dark
GOLD = (("#f6e7c1", "#5c3d00"), ("#574216", "#ffe3a3"))


class _Canvas(QWidget):
    picked = Signal(int)
    section_clicked = Signal(int)
    track_clicked = Signal(str)
    menu = Signal(int, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.g, self.sel = None, 0
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    def show_grid(self, g, sel=0):
        self.g, self.sel = g, sel
        n, r = (len(g["sections"]), len(g["tracks"])) if g else (0, 0)
        self.setMinimumSize(LABEL_W + n * (COL_W + GAP), HEAD_H + r * (ROW_H + GAP) + 2)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    # every column gets the same share of the width, and never less than COL_W
    def col_w(self) -> int:
        n = len(self.g["sections"]) if self.g else 1
        return max(COL_W, (self.width() - LABEL_W) // max(1, n) - GAP)

    def col_rect(self, i: int) -> QRect:
        w = self.col_w()
        return QRect(LABEL_W + i * (w + GAP), 0, w, self.height())

    def left(self) -> int:
        """How far the grid is scrolled: the track names stay at the edge of what can be seen."""
        return max(0, -self.x())

    def at(self, pos) -> tuple:
        """-> ("head" | "cell" | "track" | "", column or row)"""
        if not self.g:
            return "", -1
        row = (pos.y() - HEAD_H) // (ROW_H + GAP)
        if pos.x() < self.left() + LABEL_W:
            return ("track", row) if pos.y() >= HEAD_H and 0 <= row < len(self.g["tracks"]) else ("", -1)
        i = (pos.x() - LABEL_W) // (self.col_w() + GAP)
        if not 0 <= i < len(self.g["sections"]):
            return "", -1
        return ("head" if pos.y() < HEAD_H else "cell"), i

    def paintEvent(self, _):
        if not self.g:
            return
        g, p, pal = self.g, QPainter(self), self.palette()
        p.setRenderHint(QPainter.Antialiasing)
        dark = pal.color(QPalette.Window).lightness() < 128
        ink, soft = pal.color(QPalette.WindowText), pal.color(QPalette.PlaceholderText)
        gold, gold_ink = (QColor(c) for c in GOLD[1 if dark else 0])
        edge = look.q("line_strong")
        plain, bold, small = p.font(), p.font(), p.font()
        bold.setBold(True)
        small.setPointSizeF(max(7.0, plain.pointSizeF() - 1.5))
        fm, fs = QFontMetrics(bold), QFontMetrics(small)
        lets, song_view = G.letters(g), g["view"] == "song"
        for i, s in enumerate(g["sections"]):
            r, trans = self.col_rect(i), s["kind"] == "transition"
            if i == self.sel:
                p.setPen(QPen(look.q("accent"), 1.5))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(r.adjusted(-1, 1, 1, -1), 5, 5)
            p.setFont(bold)
            p.setPen(ink if s["name"] or s["kind"] != "section" else soft)
            text = G.label(g, s) if s["name"] or s["kind"] != "section" else "Name…"
            if trans and fm.horizontalAdvance(text) > r.width() - 6:
                text = "T" + text.split()[-1]
            p.drawText(r.adjusted(3, 4, -3, 0), Qt.AlignHCenter | Qt.AlignTop, fm.elidedText(text, Qt.ElideRight, r.width() - 6))
            if not song_view:
                p.setFont(small)
                p.setPen(soft)
                p.drawText(QRect(r.x(), 22, r.width(), 16), Qt.AlignCenter, f"{s['from']}–{s['to']}")
                for t in G.ticks_in(g, s):                   # where one track changes alone: he may split here
                    x = r.x() + int(r.width() * (t["bar"] - s["from"]) / (s["to"] - s["from"] + 1))
                    p.setPen(QPen(edge, 2))
                    p.drawLine(x, HEAD_H - 5, x, HEAD_H - 1)
            for j, t in enumerate(g["tracks"]):
                box = QRect(r.x(), HEAD_H + j * (ROW_H + GAP), r.width(), ROW_H)
                what = G.cell(g, s, t, lets)
                if what:
                    p.setPen(QPen(edge, 1))
                    p.setBrush(gold if trans else pal.color(QPalette.AlternateBase))
                else:
                    pen = QPen(edge, 1, Qt.DotLine)
                    p.setPen(pen)
                    p.setBrush(gold if trans and not s["filled"] else Qt.NoBrush)
                p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 4, 4)
                if what:
                    p.setFont(small if fm.horizontalAdvance(what) > box.width() - 8 else plain)
                    p.setPen(gold_ink if trans else ink)
                    p.drawText(box, Qt.AlignCenter, fs.elidedText(what, Qt.ElideRight, box.width() - 6))
        x0 = self.left()
        if x0:
            p.fillRect(QRect(x0, 0, LABEL_W - 2, self.height()), pal.color(QPalette.Base))
        for j, t in enumerate(g["tracks"]):
            y = HEAD_H + j * (ROW_H + GAP)
            p.setFont(bold)
            p.setPen(ink)
            p.drawText(QRect(x0, y + 2, LABEL_W - 8, 16), Qt.AlignLeft | Qt.AlignVCenter,
                       fm.elidedText(G.track_label(t), Qt.ElideRight, LABEL_W - 10))
            p.setFont(small)
            p.setPen(soft)
            p.drawText(QRect(x0, y + 16, LABEL_W - 8, 14), Qt.AlignLeft | Qt.AlignVCenter,
                       f"channel {t['channel']}" if t.get("channel") else t["kind"])

    def mouseMoveEvent(self, e):
        what, i = self.at(e.position().toPoint())
        s = self.g["sections"][i] if what in ("head", "cell") else None
        named = what == "track" or (what == "head" and s["kind"] == "section")
        self.setCursor(Qt.IBeamCursor if named else Qt.ArrowCursor)
        tip = "Click to name this track" if what == "track" else ""
        if s:
            tip = G.label(self.g, s)
            if self.g["view"] != "song":
                tip += f" · bars {s['from']} to {s['to']}"
            if what == "head" and s["kind"] == "section":
                tip += "\nClick the name to change it"
            if s["kind"] == "transition" and not s["filled"]:
                tip += "\nA gap: nothing plays here"
        self.setToolTip(tip)

    def mousePressEvent(self, e):
        what, i = self.at(e.position().toPoint())
        if what in ("head", "cell"):
            self.sel = i
            self.update()
            self.picked.emit(i)
            if e.button() == Qt.RightButton:
                self.menu.emit(i, e.globalPosition().toPoint())
            elif what == "head" and e.position().y() < 24 and self.g["sections"][i]["kind"] == "section":
                self.section_clicked.emit(i)
        elif what == "track" and e.button() == Qt.LeftButton:
            self.track_clicked.emit(self.g["tracks"][i]["key"])

    def keyPressEvent(self, e):
        if self.g and e.key() in (Qt.Key_Left, Qt.Key_Right):
            self.sel = min(len(self.g["sections"]) - 1, max(0, self.sel + (1 if e.key() == Qt.Key_Right else -1)))
            self.update()
            self.picked.emit(self.sel)
        elif self.g and e.key() in (Qt.Key_Return, Qt.Key_F2) and self.g["sections"][self.sel]["kind"] == "section":
            self.section_clicked.emit(self.sel)
        else:
            super().keyPressEvent(e)


class GridView(QWidget):
    """The grid, a line saying what is selected, and the few things you can do to it."""
    edited = Signal()                   # a name, a split or a join: the card wants saving

    def __init__(self, parent=None):
        super().__init__(parent)
        self.card = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.about = style.muted(QLabel())
        self.about.setWordWrap(True)
        v.addWidget(self.about)
        self.canvas = _Canvas()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setWidget(self.canvas)
        self.canvas.setAutoFillBackground(False)            # the panel it stands on shows through
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.horizontalScrollBar().valueChanged.connect(lambda *_: self.canvas.update())
        v.addWidget(self.scroll)
        row = QHBoxLayout()
        self.what = QLabel()
        self.b_name = QPushButton("Name section…")
        self.b_split = QPushButton("Split…")
        self.b_join = QPushButton("Join with next")
        self.b_split.setToolTip("Start a new section where a track changes — the small marks under the bar numbers")
        self.b_join.setToolTip("Make this section and the next one into one")
        self.b_name.clicked.connect(lambda: self.ask_section(self.canvas.sel))
        self.b_split.clicked.connect(lambda: self.ask_split(self.canvas.sel))
        self.b_join.clicked.connect(lambda: self.join(self.canvas.sel))
        for b in (self.b_name, self.b_split, self.b_join):
            row.addWidget(b)
        row.addWidget(self.what, 1)
        v.addLayout(row)
        self.canvas.picked.connect(self._picked)
        self.canvas.section_clicked.connect(self.ask_section)
        self.canvas.track_clicked.connect(self.ask_track)
        self.canvas.menu.connect(self._menu)

    def show_card(self, card):
        same = self.card is not None and card is not None and self.card.sid == card.sid
        self.card = card
        g = G.of(card)
        sel = min(self.canvas.sel, len(g["sections"]) - 1) if g and same else 0
        self.canvas.show_grid(g, max(0, sel))
        self.scroll.setVisible(bool(g))
        if g:
            bar = self.scroll.horizontalScrollBar().sizeHint().height()
            self.scroll.setFixedHeight(self.canvas.minimumHeight() + bar + 2)
        read = arranger.was_read(card)
        self.about.setText(G.summary(card) + (" · from song view: nothing is in the arranger yet"
                                              if g and g["view"] == "song" else "") if g else
                           "Nothing is arranged on the Deluge yet. Arrange the song there, save it, then Sync." if read else
                           "Not read yet. Save the song on the Deluge, then Sync.")
        for w in (self.b_name, self.b_split, self.b_join, self.what):
            w.setVisible(bool(g))
        self._buttons()

    def _picked(self, i):
        r = self.canvas.col_rect(i)                         # the arrow keys can walk past the edge
        bar = self.scroll.horizontalScrollBar()
        if r.left() - LABEL_W < bar.value():
            bar.setValue(r.left() - LABEL_W)
        elif r.right() > bar.value() + self.scroll.viewport().width():
            bar.setValue(r.right() - self.scroll.viewport().width() + GAP)
        self._buttons()

    def _buttons(self):
        g = G.of(self.card)
        if not g:
            return
        s = g["sections"][self.canvas.sel]
        self.b_name.setEnabled(s["kind"] == "section")
        self.b_split.setEnabled(bool(G.ticks_in(g, s)))
        self.b_join.setEnabled(G.can_join(g, self.canvas.sel))
        n = s["to"] - s["from"] + 1
        self.what.setText(G.label(g, s) + ("" if g["view"] == "song" else f" · {n} bar{'' if n == 1 else 's'}")
                          + (" · a gap, nothing plays here" if s["kind"] == "transition" and not s["filled"] else ""))

    def _menu(self, i, pos):
        g = G.of(self.card)
        s, m = g["sections"][i], QMenu(self)
        if s["kind"] == "section":
            m.addAction("Name section…", lambda: self.ask_section(i))
        for t in G.ticks_in(g, s):
            m.addAction(f"Split at bar {t['bar']}", lambda b=t["bar"]: self.split(b))
        if G.can_join(g, i):
            m.addAction("Join with next", lambda: self.join(i))
        if not m.isEmpty():
            m.exec(pos)

    # ---------------------------------------------------------------- the edits, without and with a question
    def _did(self, ok: bool) -> bool:
        if ok:
            self.show_card(self.card)
            self.edited.emit()
        return ok

    def name_section(self, i, name) -> bool:
        return self._did(G.name_section(self.card, i, name))

    def name_track(self, key, name) -> bool:
        return self._did(G.name_track(self.card, key, name))

    def split(self, bar) -> bool:
        return self._did(G.split(self.card, bar))

    def join(self, i) -> bool:
        return self._did(G.join(self.card, i))

    def ask_section(self, i):
        from sm.patterns.model import SECTIONS
        s = G.of(self.card)["sections"][i]
        words = list(SECTIONS) if s["name"] in SECTIONS or not s["name"] else [s["name"], *SECTIONS]
        name, ok = QInputDialog.getItem(self, "Name section", f"Bars {s['from']} to {s['to']}:", words,
                                        words.index(s["name"]) if s["name"] in words else 0, True)
        if ok:
            self.name_section(i, name)

    def ask_track(self, key):
        t = next(t for t in G.of(self.card)["tracks"] if t["key"] == key)
        where = f"MIDI channel {t['channel']}" if t.get("channel") else t["kind"].title()
        name, ok = QInputDialog.getText(self, "Name track", f"{where}:", text=t["name"])
        if ok:
            self.name_track(key, name)

    def ask_split(self, i):
        g = G.of(self.card)
        bars = [str(t["bar"]) for t in G.ticks_in(g, g["sections"][i])]
        if len(bars) == 1:
            self.split(int(bars[0]))
        elif bars:
            b, ok = QInputDialog.getItem(self, "Split section", "Start a new section at bar:", bars, 0, False)
            if ok:
                self.split(int(b))
