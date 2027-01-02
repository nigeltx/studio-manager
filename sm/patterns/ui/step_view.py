"""The step view (spec 6.3): a pattern drawn bar by bar. Drums as a row grid in the pattern's kit layout, DRUMS-3
since 1.58 (kick at the bottom, as on the Deluge), melodic parts as a piano roll from the set's root. Velocity is the shade; probability a fainter fill
with its percent; iterance a badge; fill an outline; not-fill a dashed outline; nudge shows as an offset."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from sm.patterns import model as m
from sm.ui import look

LABEL_W = 96
ROW_H = 22
MIN_STEP_W = 9


class StepView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.p: m.Pattern | None = None
        self.rows: list = []           # (key, label) from top to bottom
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setMinimumHeight(120)

    def set_pattern(self, p: m.Pattern | None):
        self.p = p
        self.rows = self._rows(p) if p else []
        self.updateGeometry()
        self.setMinimumHeight(24 + max(4, len(self.rows)) * ROW_H + 8)
        self.update()

    @staticmethod
    def _rows(p: m.Pattern) -> list:
        if p.kind == "drum":
            return [(0, p.name or "Drum")]
        if p.kind == "kit":
            used = {n[2] for n in p.notes}
            labels = m.row_labels(p.kit_layout)
            first = 8 if p.kit_layout == "DRUMS-1" else 7  # always DRUMS-1 rows 1–9 / the Deluge's first screen
            top = max([first] + list(used))
            return [(k, labels[k] if k < len(labels) else f"Row {k + 1}") for k in range(top, -1, -1)]
        keys = [n[2] for n in p.notes] or [p.root]
        lo, hi = min(min(keys), p.root or min(keys)), max(keys)
        return [(k, m.note_name(k)) for k in range(hi, lo - 1, -1)]

    def sizeHint(self):
        steps = self.p.width // m.STEP if self.p else 16
        return QSize(LABEL_W + steps * 12, 24 + max(4, len(self.rows)) * ROW_H + 8)

    def paintEvent(self, _ev):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.fillRect(self.rect(), look.q("surface"))
        if not self.p:
            qp.setPen(look.q("muted"))
            qp.drawText(self.rect(), Qt.AlignCenter, "Choose a pattern to see its notes")
            return
        p = self.p
        steps = max(1, p.width // m.STEP)
        sw = max(MIN_STEP_W, (self.width() - LABEL_W - 6) / steps)
        tick_w = sw / m.STEP
        top = 20
        small = QFont(self.font()); small.setPointSizeF(max(6.5, self.font().pointSizeF() - 2))
        qp.setFont(small)
        # header: bar numbers
        qp.setPen(look.q("muted"))
        for b in range(p.width // m.BAR + (1 if p.width % m.BAR else 0)):
            qp.drawText(QRectF(LABEL_W + b * 16 * sw + 2, 2, 60, 16), Qt.AlignLeft | Qt.AlignVCenter, f"Bar {b + 1}")
        grid = look.q("line")
        grid.setAlpha(110)                                  # a step's line, fainter than a beat's
        index = {k: i for i, (k, _) in enumerate(self.rows)}
        # rows and grid
        for i, (k, label) in enumerate(self.rows):
            y = top + i * ROW_H
            black = p.kind == "melodic" and (k % 12) in (1, 3, 6, 8, 10)
            root = p.kind == "melodic" and k % 12 == p.root % 12
            qp.fillRect(QRectF(LABEL_W, y, steps * sw, ROW_H), look.q("raised" if black else "surface"))
            qp.setPen(look.q("ink" if root else "soft"))
            f = qp.font(); f.setBold(bool(root)); qp.setFont(f)   # the root row is bold, not coloured
            qp.drawText(QRectF(4, y, LABEL_W - 8, ROW_H), Qt.AlignRight | Qt.AlignVCenter, label)
            qp.setPen(QPen(grid, 1))
            qp.drawLine(LABEL_W, y + ROW_H, LABEL_W + steps * sw, y + ROW_H)
        h = len(self.rows) * ROW_H
        for s_ in range(steps + 1):
            x = LABEL_W + s_ * sw
            pen = QPen(look.q("line_strong"), 1.6) if s_ % 16 == 0 else QPen(look.q("line"), 1) if s_ % 4 == 0 else QPen(grid, 1)
            qp.setPen(pen)
            qp.drawLine(int(x), top, int(x), top + h)
        # notes
        for n in p.notes:
            t, ln, k, vel, prob, it, fill = n
            if k not in index:
                continue
            y = top + index[k] * ROW_H + 2
            x = LABEL_W + t * tick_w + 1
            w = max(3.0, ln * tick_w - 2)
            c = look.q("accent")
            c.setAlphaF(0.25 + 0.75 * vel / 127)
            if prob < 100:
                c.setAlphaF(max(0.15, c.alphaF() * 0.45))
            r = QRectF(x, y, w, ROW_H - 4)
            qp.setPen(Qt.NoPen)
            qp.setBrush(c)
            qp.drawRoundedRect(r, 3, 3)
            if fill == 2:
                qp.setBrush(Qt.NoBrush); qp.setPen(QPen(look.q("cool"), 1.8)); qp.drawRoundedRect(r, 3, 3)
            elif fill == 1:
                qp.setBrush(Qt.NoBrush); qp.setPen(QPen(look.q("cool"), 1.4, Qt.DashLine)); qp.drawRoundedRect(r, 3, 3)
            label = ""
            if it:
                label = m.iter_text(it)
            elif prob < 100 and w >= 16:
                label = f"{prob}"
            if label:
                if it:
                    br = QRectF(x, y, max(w, 22), ROW_H - 4)
                    qp.setPen(Qt.NoPen); qp.setBrush(look.q("ink")); qp.drawRoundedRect(br, 2, 2)
                    qp.setPen(look.q("surface"))
                    qp.drawText(br, Qt.AlignCenter, label)
                else:
                    qp.setPen(look.q("ink"))
                    qp.drawText(r, Qt.AlignCenter, label)
        qp.end()
