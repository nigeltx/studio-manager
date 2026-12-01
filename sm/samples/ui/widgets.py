"""The waveform view. (The background worker is sm.ui.jobs.)"""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget



class Waveform(QWidget):
    def __init__(self):
        super().__init__()
        self.peaks = None
        self.frames = 0
        self.loop = None
        self.message = "Select a sample"
        self.setMinimumHeight(90)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_data(self, peaks: np.ndarray | None, frames: int = 0, loop=None, message: str = ""):
        self.peaks, self.frames, self.loop, self.message = peaks, frames, loop, message
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        p.fillRect(r, QColor("#f4f4f4"))
        p.setPen(QPen(QColor("#cbcbcb")))
        p.drawRect(r)
        if self.peaks is None or len(self.peaks) == 0:
            p.setPen(QColor("#6f6f6f"))
            p.drawText(r, Qt.AlignCenter, self.message)
            return
        mid, h, w = r.center().y(), r.height() / 2 - 4, r.width()
        n = len(self.peaks)
        top = max(float(self.peaks.max()), 1e-6)
        pen = QPen(QColor("#545454"))
        pen.setWidthF(max(1.0, w / n))
        p.setPen(pen)
        for i, v in enumerate(self.peaks):
            x = r.left() + i * w / n
            a = float(v) / top * h
            p.drawLine(int(x), int(mid - a), int(x), int(mid + a))
        if self.loop and self.frames:
            s, e = self.loop
            p.setPen(QPen(QColor("#6f6f6f"), 1.5, Qt.DashLine))
            for f in (s, e):
                x = r.left() + f / self.frames * w
                p.drawLine(int(x), r.top(), int(x), r.bottom())
            p.fillRect(QRectF(r.left() + s / self.frames * w, r.top(), (e - s) / self.frames * w, 12), QColor(6, 95, 70, 60))
