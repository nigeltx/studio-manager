"""Follow the Windows theme (Nigel, 27 Nov 2026): the app takes Windows' light or dark colours.

The app's own highlight colours (green "on the synth", amber "factory", the slot grids) are light, so wherever one is
painted the text on it is set dark, and the few coloured texts drawn on the normal background get a lighter shade in
dark mode. Everything else comes from the system palette.
"""
from __future__ import annotations

from PySide6.QtGui import QBrush, QColor, QGuiApplication, QPalette

INK = "#181818"                       # text on the app's light highlight colours


def is_dark() -> bool:
    app = QGuiApplication.instance()
    if app is None:
        return False
    return app.palette().color(QPalette.Window).lightness() < 128


def tone(light: str, dark: str) -> QColor:
    """A text colour that reads on the normal background in either theme."""
    return QColor(dark if is_dark() else light)


LIGHT_PICKED = "#e7e7e7"               # models.PICKED: the "on a synth" / "ticked" shade in light mode


def picked() -> str:
    """That shade for the theme in use. In dark mode a light grey row was a white bar on a dark list (Nigel, 17 Dec
    2026), so it is the system's own row colour a step lighter, always a true grey (r = g = b)."""
    if not is_dark():
        return LIGHT_PICKED
    base = QGuiApplication.instance().palette().color(QPalette.Base)
    v = min(255, base.lightness() + 22)
    return f"#{v:02x}{v:02x}{v:02x}"


def paint(item, colour: str | None, ink: str | None = None):
    """Give a table/tree item a highlight background with readable text — or, for None / white, the theme's own."""
    if not colour or colour.lower() in ("#ffffff", "#fff", "white"):
        item.setBackground(QBrush())
        item.setForeground(QBrush())
        return
    if colour.lower() == LIGHT_PICKED and is_dark():           # the dark grey, with the system's own text
        item.setBackground(QColor(picked()))
        item.setForeground(QBrush())
        return
    item.setBackground(QColor(colour))
    item.setForeground(QColor(ink or INK))
