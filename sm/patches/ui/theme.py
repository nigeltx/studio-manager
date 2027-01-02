"""The shades Presets paints rows and slots with, by what they mean (the colours are in sm/ui/look.py)."""
from __future__ import annotations

from PySide6.QtGui import QBrush

from sm.ui import look

INKS = {"warn_bg": "warn"}              # a shade that needs a text colour of its own; the rest take full ink


def picked() -> str:
    """The "on a synth now" shade: a small step off the list's own colour in either theme (Nigel, 17 Dec 2026: a light
    grey row in dark mode was a white bar on a dark list)."""
    return look.c("on_synth")


def paint(item, shade: str | None, ink: str | None = None):
    """Give a table or tree item a shade (a token), or for None the list's own colours back."""
    if not shade:
        item.setBackground(QBrush())
        item.setForeground(QBrush())
        return
    item.setBackground(look.q(shade))
    item.setForeground(look.q(ink or INKS.get(shade, "ink")))
