"""The app's look: one set of colours for dark and one for light, and everything drawn from them (2 Jan 2027).

Nigel, 1 Jan 2027: *New UI for Studio Manager. I don't like the current UI.* Until then the app was Qt's own Fusion
style with its palette turned grey. Now every colour is a named token here (`c("accent")`), the palette and the one
stylesheet are both made from those tokens, and a window asks for what a thing IS - a panel, the primary button, a
pill - through sm/ui/style.py rather than for a colour.

The "no blue" rule of 1.9-1.13 is lifted (same day: *i don't have anything against blue, it was just the way it was
used in some features*). The app follows Windows' light or dark setting, as it always has.
"""
from __future__ import annotations

import logging
import os
import re

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPalette, QPen,
                           QPixmap)
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

log = logging.getLogger("sm.ui.look")

# token: (light, dark)
TOKENS = {
    "window":     ("#f4f2ee", "#181817"),     # behind everything
    "rail":       ("#eae7e1", "#131312"),     # the section rail
    "surface":    ("#ffffff", "#20201f"),     # panels, lists, the left pane
    "raised":     ("#faf9f6", "#2a2928"),     # buttons and fields standing on a surface
    "hover":      ("#efece6", "#343331"),
    "line":       ("#dcd8d0", "#383734"),     # hairlines and borders
    "line_strong": ("#bdb7ac", "#53514c"),    # the edge of a tick box, a field with the mouse on it
    "ink":        ("#1f1d1a", "#eeede9"),
    "soft":       ("#4b4842", "#c0beb6"),     # text that isn't the first thing to read
    "muted":      ("#6c675f", "#9b9991"),     # labels, counts, hints
    "off":        ("#a8a398", "#66645f"),     # switched off
    "accent":     ("#a55c24", "#d99e66"),     # copper
    "accent_hover": ("#8d4c1b", "#e8b27e"),
    "accent_ink": ("#ffffff", "#211a12"),     # text on accent
    "select":     ("#f4e2cf", "#3b2e21"),     # the selected row
    "on_synth":   ("#efede8", "#2b2a28"),     # a row whose sound is on a synth now
    "gold":       ("#a66d12", "#e5b04f"),     # rating stars
    "star_off":   ("#cfc9bd", "#4a4844"),
    "trans":      ("#f6e7c1", "#574216"),     # a transition in the arrangement, and the text on it
    "trans_ink":  ("#5c3d00", "#ffe3a3"),
    "warn":       ("#9a3f0c", "#f2b27a"),     # text that wants attention
    "warn_bg":    ("#fdebd6", "#3a2a1a"),
    "in_lib":     ("#e6e2da", "#3a3935"),     # a slot holding a sound that is in the library
    "cool":       ("#2b6a99", "#86b9de"),     # a second voice beside copper: a fill's outline, a mark that isn't a warning
    "danger":     ("#b3261e", "#f2938a"),
}
_dark = False


def is_dark() -> bool:
    return _dark


def c(name: str, dark: bool | None = None) -> str:
    """A token's colour, as "#rrggbb", in the theme in use."""
    return TOKENS[name][1 if (_dark if dark is None else dark) else 0]


_colours: dict = {}


def _q(name: str) -> QColor:
    """The shared QColor of a token, for painting with and nothing else."""
    got = _colours.get((name, _dark))
    if got is None:
        got = _colours[(name, _dark)] = QColor(c(name))
    return got


def q(name: str) -> QColor:
    """A token as a QColor of your own: you may change its alpha."""
    return QColor(_q(name))


# ------------------------------------------------------------------ applying it
class _Signals(QObject):
    """Things that paint their own colours once (icons) ask to be told when the theme turns over."""

    def __init__(self):
        super().__init__()
        self.fns = []

    def add(self, owner, fn):
        self.fns.append(fn)
        owner.destroyed.connect(lambda *_: self.fns.remove(fn) if fn in self.fns else None)

    def fire(self):
        for fn in list(self.fns):
            try:
                fn()
            except RuntimeError:            # its widget has gone
                self.fns.remove(fn)


_changed = None


def on_change(owner, fn):
    """Call fn now, and again whenever Windows turns light or dark. Forgotten with `owner`."""
    global _changed
    if _changed is None:
        _changed = _Signals()
    _changed.add(owner, fn)
    fn()


def system_dark(app) -> bool:
    try:
        s = app.styleHints().colorScheme()
        if s != Qt.ColorScheme.Unknown:
            return s == Qt.ColorScheme.Dark
    except AttributeError:
        pass
    return app.palette().color(QPalette.Window).lightness() < 128


def palette(dark: bool) -> QPalette:
    t = {k: QColor(v[1 if dark else 0]) for k, v in TOKENS.items()}
    p = QPalette()
    for role, tok in ((QPalette.Window, "window"), (QPalette.WindowText, "ink"), (QPalette.Base, "surface"),
                      (QPalette.AlternateBase, "raised"), (QPalette.Text, "ink"), (QPalette.Button, "raised"),
                      (QPalette.ButtonText, "ink"), (QPalette.BrightText, "danger"), (QPalette.ToolTipBase, "raised"),
                      (QPalette.ToolTipText, "ink"), (QPalette.PlaceholderText, "muted"), (QPalette.Link, "accent"),
                      (QPalette.LinkVisited, "accent"), (QPalette.Highlight, "select"),
                      (QPalette.HighlightedText, "ink"), (QPalette.Light, "hover"), (QPalette.Midlight, "hover"),
                      (QPalette.Mid, "line"), (QPalette.Dark, "line"), (QPalette.Accent, "accent")):
        p.setColor(role, t[tok])
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, t["off"])
    return p


def apply(app, dark: bool | None = None):
    """Dress the whole app. Called once at start-up; it then follows Windows by itself. `dark` is for tests and
    screenshots - leave it out to follow Windows."""
    global _dark
    _dark = system_dark(app) if dark is None else dark
    app.setPalette(palette(_dark))
    app.setStyleSheet(sheet())
    if _changed is not None:
        _changed.fire()
    if dark is None and not getattr(app, "_sm_follow_scheme", False):
        app._sm_follow_scheme = True
        try:
            app.styleHints().colorSchemeChanged.connect(lambda *_: QTimer.singleShot(0, lambda: apply(app)))
        except AttributeError:
            pass


def _marks() -> dict:
    """The little marks a stylesheet can only take as picture files (arrows, the tick), drawn once per theme."""
    from sm.settings import app_dir
    folder = os.path.join(app_dir(), "look")
    out = {}
    try:
        os.makedirs(folder, exist_ok=True)
        for name, tok in (("down", "muted"), ("up", "muted"), ("down_off", "off"), ("up_off", "off"),
                          ("tick", "accent_ink"), ("tick_off", "surface")):
            f = os.path.join(folder, f"{name}-{'dark' if _dark else 'light'}.png")
            for scale, path in ((1, f), (2, f.replace(".png", "@2x.png"))):
                pm = QPixmap(12 * scale, 12 * scale)
                pm.fill(Qt.transparent)
                p = QPainter(pm)
                p.setRenderHint(QPainter.Antialiasing)
                p.scale(scale, scale)
                p.setPen(QPen(q(tok), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                pts = {"d": ((2.5, 4.5), (6, 8), (9.5, 4.5)), "u": ((2.5, 7.5), (6, 4), (9.5, 7.5)),
                       "t": ((2.5, 6.3), (5, 8.8), (9.7, 3.6))}[name[0]]
                p.drawPolyline([QPointF(*x) for x in pts])
                p.end()
                pm.save(path, "PNG")
            out[name] = f.replace("\\", "/")
    except OSError as e:
        log.warning("Couldn't write the theme's marks: %s", e)
    return out


def sheet() -> str:
    m = _marks()

    def img(name):
        return f'image: url("{m[name]}");' if name in m else ""
    css = """
* { outline: 0; }
QToolTip { background: @raised; color: @ink; border: 1px solid @line; padding: 5px 7px; }
QMainWindow, QDialog { background: @window; }
QMainWindow::separator, QSplitter::handle { background: @line; }
QSplitter::handle:horizontal { width: 1px; }
QSplitter::handle:vertical { height: 1px; }

QToolBar { background: @window; border: 0; border-bottom: 1px solid @line; padding: 7px 10px; spacing: 5px; }
QToolBar::separator { background: @line; width: 1px; margin: 5px 6px; }
QToolButton { background: transparent; color: @soft; border: 1px solid transparent; border-radius: 6px; padding: 5px 4px; }
QToolButton:hover { background: @hover; color: @ink; }
QToolButton:pressed, QToolButton:open { background: @select; color: @ink; }
QToolButton:disabled { color: @off; }
QToolButton::menu-indicator { image: none; width: 0; }
QToolButton#qt_toolbar_ext_button { background: @raised; border: 1px solid @line; padding: 0; %(down)s }
QToolButton[quiet="true"] { color: @muted; padding: 2px 6px; }
QToolButton[star="true"] { color: @gold; font-size: 19px; padding: 0 2px; }
QToolButton[star="true"]:hover { background: transparent; color: @accent; }
QToolButton[star="true"]:disabled { color: @star_off; }
QToolButton[dev="absent"] { color: @muted; }
QToolButton[dev="checking"] { color: @gold; }
QToolButton[dev="ready"] { color: @ink; font-weight: 600; }
QToolButton[dev="problem"] { color: @danger; font-weight: 600; }

QWidget#rail { background: @rail; border-right: 1px solid @line; }
QWidget#rail QToolButton { color: @muted; padding: 8px 8px; border-radius: 7px; border-left: 3px solid transparent; }
QWidget#rail QToolButton:hover { background: @hover; color: @ink; }
QWidget#rail QToolButton:checked { background: @select; color: @ink; font-weight: 600; border-left: 3px solid @accent; }
QWidget#rail QToolButton:disabled { color: @off; }
QWidget#rail QLabel { color: @muted; }
QWidget#rail QLabel#brand { color: @ink; font-weight: 700; }

QPushButton { background: @raised; color: @ink; border: 1px solid @line; border-radius: 6px; padding: 5px 12px; }
QPushButton:hover { background: @hover; border-color: @line_strong; }
QPushButton:pressed { background: @select; }
QPushButton:checked { background: @select; border-color: @accent; }
QPushButton:focus { border-color: @accent; }
QPushButton:disabled { color: @off; background: transparent; }
QPushButton:flat { background: transparent; border-color: transparent; color: @muted; padding: 3px 6px; }
QPushButton:flat:hover { background: @hover; color: @ink; }
QPushButton::menu-indicator { image: none; width: 0; }
QPushButton[small="true"] { padding: 5px 0; }
QPushButton[primary="true"], QDialogButtonBox QPushButton:default { background: @accent; color: @accent_ink; border-color: @accent; font-weight: 600; }
QPushButton[primary="true"]:hover, QDialogButtonBox QPushButton:default:hover { background: @accent_hover; border-color: @accent_hover; }
QPushButton[primary="true"]:disabled, QDialogButtonBox QPushButton:default:disabled { background: @raised; color: @off; border-color: @line; }
QPushButton[chip] { text-align: center; }
QPushButton[chip="on"] { background: @select; color: @ink; border: 1px solid @accent; border-radius: 10px; padding: 2px 9px; }
QPushButton[chip="guess"] { background: transparent; color: @muted; border: 1px dashed @line_strong; border-radius: 10px; padding: 2px 9px; }
QPushButton[chip]:hover { background: @hover; color: @ink; }

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit {
  background: @raised; color: @ink; border: 1px solid @line; border-radius: 6px; padding: 4px 8px;
  selection-background-color: @accent; selection-color: @accent_ink; }
QLineEdit:hover, QPlainTextEdit:hover, QTextEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover { border-color: @line_strong; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border-color: @accent; }
QLineEdit:disabled, QPlainTextEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { color: @off; background: transparent; }
QComboBox { padding-right: 22px; }
QComboBox::drop-down { border: 0; width: 22px; }
QComboBox::down-arrow { %(down)s width: 12px; height: 12px; }
QComboBox::down-arrow:disabled { %(down_off)s }
QComboBox QAbstractItemView { background: @raised; border: 1px solid @line; padding: 3px; selection-background-color: @select; selection-color: @ink; }
QSpinBox, QDoubleSpinBox { padding-right: 2px; min-height: 19px; }
QSpinBox::up-button, QDoubleSpinBox::up-button { border: 0; width: 18px; subcontrol-origin: border; subcontrol-position: top right; }
QSpinBox::down-button, QDoubleSpinBox::down-button { border: 0; width: 18px; subcontrol-origin: border; subcontrol-position: bottom right; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { %(up)s width: 9px; height: 9px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { %(down)s width: 9px; height: 9px; }
QLineEdit[bad="true"] { background: @warn_bg; border-color: @warn; }

QCheckBox, QRadioButton { spacing: 8px; }
QCheckBox::indicator, QAbstractItemView::indicator, QGroupBox::indicator { width: 14px; height: 14px; border: 1px solid @line_strong; border-radius: 4px; background: @raised; }
QCheckBox::indicator:hover, QAbstractItemView::indicator:hover { border-color: @accent; }
QCheckBox::indicator:checked, QAbstractItemView::indicator:checked, QGroupBox::indicator:checked { background: @accent; border-color: @accent; %(tick)s }
QCheckBox::indicator:indeterminate, QAbstractItemView::indicator:indeterminate { background: @line_strong; border-color: @line_strong; }
QCheckBox::indicator:checked:disabled { background: @off; border-color: @off; %(tick_off)s }
QCheckBox:disabled, QRadioButton:disabled { color: @off; }
QRadioButton::indicator { width: 12px; height: 12px; border: 1px solid @line_strong; border-radius: 7px; background: @raised; }
QRadioButton::indicator:checked { border: 4px solid @accent; width: 6px; height: 6px; background: @accent_ink; }

QSlider::groove:horizontal { height: 4px; background: @line; border-radius: 2px; }
QSlider::sub-page:horizontal { background: @accent; border-radius: 2px; }
QSlider::handle:horizontal { background: @ink; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled { background: @off; }
QProgressBar { background: @line; border: 0; border-radius: 4px; text-align: center; color: @ink; min-height: 14px; }
QProgressBar::chunk { background: @accent; border-radius: 4px; }

QAbstractItemView { background: @surface; border: 0; }
QTreeView { padding: 6px 4px; }
QDialog QAbstractItemView, QListView { border: 1px solid @line; border-radius: 6px; }
QHeaderView { background: @surface; border: 0; }
QHeaderView::section { background: @surface; color: @muted; border: 0; border-bottom: 1px solid @line; padding: 7px 8px; }
QHeaderView::section:hover { color: @ink; }
QHeaderView::section:vertical { border-bottom: 0; border-right: 1px solid @line; padding: 2px 8px; }
QHeaderView::up-arrow { %(up)s width: 9px; height: 9px; subcontrol-position: center right; right: 4px; }
QHeaderView::down-arrow { %(down)s width: 9px; height: 9px; subcontrol-position: center right; right: 4px; }
QTableCornerButton::section { background: @surface; border: 0; border-bottom: 1px solid @line; }

QScrollArea { background: transparent; border: 0; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 11px; margin: 0; }
QScrollBar::handle { background: @line_strong; border-radius: 4px; margin: 2px; }
QScrollBar::handle:vertical { min-height: 32px; }
QScrollBar::handle:horizontal { min-width: 32px; }
QScrollBar::handle:hover { background: @muted; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QMenu { background: @raised; border: 1px solid @line; padding: 5px; }
QMenu::item { padding: 6px 22px 6px 12px; border-radius: 5px; }
QMenu::item:selected { background: @select; color: @ink; }
QMenu::item:disabled { color: @off; }
QMenu::separator { height: 1px; background: @line; margin: 5px 8px; }

QTabWidget::pane { border: 1px solid @line; border-radius: 6px; top: -1px; }
QTabBar::tab { background: transparent; color: @muted; padding: 7px 14px; border-bottom: 2px solid transparent; }
QTabBar::tab:hover { color: @ink; }
QTabBar::tab:selected { color: @ink; border-bottom-color: @accent; }
QGroupBox { border: 1px solid @line; border-radius: 8px; margin-top: 10px; padding: 10px 8px 8px 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: @muted; }

QStatusBar { background: @window; border-top: 1px solid @line; color: @muted; }
QStatusBar QLabel { color: @muted; }
QStatusBar::item { border: 0; }

QWidget#bar { background: @window; border-bottom: 1px solid @line; }
QPushButton[pad="true"] { text-align: left; padding: 6px 9px; border-radius: 8px; }
QPushButton[pad="true"]:checked { background: @select; border: 1px solid @accent; }
QFrame[panel="true"] { background: @surface; border: 1px solid @line; border-radius: 9px; }
QFrame[panel="inset"] { background: @window; border: 1px solid @line; border-radius: 8px; }
QFrame[panel="warn"] { background: @warn_bg; border: 1px solid @warn; border-radius: 8px; }
QFrame[rule="true"] { background: @line; border: 0; max-height: 1px; min-height: 1px; }
QWidget[pane="true"] { background: @surface; }
QLabel[box="true"] { background: @raised; color: @ink; border: 1px solid @line; border-radius: 6px; padding: 9px; }
QLabel[tone="muted"] { color: @muted; }
QLabel[tone="soft"] { color: @soft; }
QLabel[tone="warn"] { color: @warn; }
QLabel[bar="warn"] { background: @warn_bg; color: @warn; padding: 8px 14px; border-left: 3px solid @warn; }
QLabel[tone="danger"] { color: @danger; }
QLabel[pill="plain"] { background: @raised; color: @muted; border: 1px solid @line; border-radius: 10px; padding: 3px 11px; }
QLabel[pill="ok"] { background: @raised; color: @ink; border: 1px solid @line; border-radius: 10px; padding: 3px 11px; }
QLabel[pill="warn"] { background: @warn_bg; color: @warn; border: 1px solid @warn; border-radius: 10px; padding: 3px 11px; }
"""
    css = re.sub(r"@([a-z_]+)", lambda x: c(x.group(1)), css)       # colours first: a path may hold an @
    for k in ("down", "up", "down_off", "up_off", "tick", "tick_off"):
        css = css.replace(f"%({k})s", img(k))
    return css


def mark(widget, **props):
    """Say what a widget is (primary=True, tone="warn", pill="ok"); the stylesheet does the rest."""
    for k, v in props.items():
        v = {True: "true", False: "false"}.get(v, v)
        if widget.property(k) != v:
            widget.setProperty(k, v)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
    return widget


# ------------------------------------------------------------------ icons
def _wave(p, ys, x0=3.0, step=3.0):
    for i, h in enumerate(ys):
        x = x0 + i * step
        p.moveTo(x, 12 - h)
        p.lineTo(x, 12 + h)


def _paths(name: str):
    """One line icon on a 24 x 24 grid. Drawn here, so there is nothing to ship or license."""
    p = QPainterPath()
    if name == "songs":                                   # a list, and a note
        for y, x in ((6, 20), (11, 12), (16, 9)):
            p.moveTo(3, y); p.lineTo(x, y)
        p.addEllipse(QPointF(15.5, 17.5), 2.7, 2.5)
        p.moveTo(18.2, 17.5); p.lineTo(18.2, 10); p.lineTo(21, 11.2)
    elif name == "patterns":                              # steps on a piano roll
        for x, y, w in ((3, 5, 6), (11, 9.5, 5), (5, 14, 5), (14, 18, 7)):
            p.addRoundedRect(QRectF(x, y - 1.4, w, 2.8), 1.2, 1.2)
    elif name == "patches":                               # faders
        for x, y in ((6, 15), (12, 8), (18, 13)):
            p.moveTo(x, 4); p.lineTo(x, y - 2.2)
            p.addEllipse(QPointF(x, y), 2.2, 2.2)
            p.moveTo(x, y + 2.2); p.lineTo(x, 20)
    elif name == "kits":                                  # pads
        for x in (4, 13.5):
            for y in (4, 13.5):
                p.addRoundedRect(QRectF(x, y, 6.5, 6.5), 1.6, 1.6)
    elif name == "samples":
        _wave(p, (2, 5, 8, 4, 6.5, 3, 1.5))
    elif name == "effects":
        for y in (7, 12, 17):
            p.moveTo(3, y); p.cubicTo(6, y - 4, 9, y - 4, 12, y); p.cubicTo(15, y + 4, 18, y + 4, 21, y)
    elif name == "settings":
        for y, x in ((7, 15), (17, 8)):
            p.moveTo(3, y); p.lineTo(x - 2.3, y)
            p.addEllipse(QPointF(x, y), 2.3, 2.3)
            p.moveTo(x + 2.3, y); p.lineTo(21, y)
    elif name == "history":
        p.addEllipse(QPointF(12, 12), 8.5, 8.5)
        p.moveTo(12, 7); p.lineTo(12, 12); p.lineTo(15.5, 14)
    elif name == "help":
        p.addEllipse(QPointF(12, 12), 8.5, 8.5)
        p.moveTo(9.6, 9.8); p.cubicTo(9.8, 6.6, 14.6, 6.8, 14.4, 9.8); p.cubicTo(14.2, 11.6, 12, 11.6, 12, 13.6)
        p.moveTo(12, 16.3); p.lineTo(12, 16.5)
    elif name == "back":
        p.moveTo(20, 12); p.lineTo(5, 12); p.moveTo(11, 6); p.lineTo(5, 12); p.lineTo(11, 18)
    else:
        raise ValueError(f"no icon '{name}'")
    return p


def icon(name: str, size: int = 20) -> QIcon:
    """The icon in muted, copper when its button is checked, and dim when it is off."""
    path, out = _paths(name), QIcon()
    for tok, mode, state in (("muted", QIcon.Normal, QIcon.Off), ("accent", QIcon.Normal, QIcon.On),
                             ("ink", QIcon.Active, QIcon.Off), ("accent", QIcon.Active, QIcon.On),
                             ("off", QIcon.Disabled, QIcon.Off)):
        for dpr in (1, 2, 3):
            pm = QPixmap(size * dpr, size * dpr)
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(size / 24, size / 24)
            p.setPen(QPen(q(tok), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
            p.end()
            out.addPixmap(pm, mode, state)
    return out


def set_icon(button, name: str, size: int = 20):
    button.setIconSize(QSize(size, size))
    on_change(button, lambda: button.setIcon(icon(name, size)))


# ------------------------------------------------------------------ rows
# Inks written before there were tokens, all of them chosen for a white page, and what each one was saying.
_OLD_INKS = {"#282828": "ink", "#181818": "ink", "#545454": "soft", "#535353": "soft", "#6f6f6f": "muted",
             "#727272": "muted", "#9a3412": "warn", "#7c2d12": "warn", "#c2410c": "warn", "#b45309": "warn",
             "#8a5a00": "gold", "#b91c1c": "danger", "#dc2626": "danger"}
# and a cell coloured from a token before Windows turned light or dark still holds the other theme's value
_OLD_INKS.update({h: t for t in ("ink", "soft", "muted", "gold", "warn", "danger") for h in TOKENS[t]})


def readable(brush, on_own: bool = False):
    """A cell's own text colour, in the token that means the same: on the dark theme #282828 was black on black.
    Left alone where the cell has a background of its own (on_own), which its colour was chosen to sit on."""
    colour = brush.color() if hasattr(brush, "color") else QColor(brush)
    tok = None if on_own else _OLD_INKS.get(colour.name())
    return q(tok) if tok else colour


class _HoverRow(QObject):
    """Which row the mouse is on: Qt only knows the cell."""

    def __init__(self, view):
        super().__init__(view)
        self.view, self.row = view, -1
        view.setMouseTracking(True)
        view.viewport().installEventFilter(self)

    def eventFilter(self, _o, e):
        if e.type() == QEvent.MouseMove:
            row = self.view.indexAt(e.position().toPoint()).row()
        elif e.type() == QEvent.Leave:
            row = -1
        else:
            return False
        if row != self.row:
            self.row = row
            self.view.viewport().update()
        return False


_SELECTED = QStyle.State_Selected
_TEXT, _BACK, _FORE, _FONT = Qt.DisplayRole, Qt.BackgroundRole, Qt.ForegroundRole, Qt.FontRole
_ALIGN, _CHECK, _ICON = Qt.TextAlignmentRole, Qt.CheckStateRole, Qt.DecorationRole
_LINE, _LEFT = int(Qt.TextSingleLine), int(Qt.AlignLeft | Qt.AlignVCenter)
_VERTICAL = int(Qt.AlignVertical_Mask)


class RowDelegate(QStyledItemDelegate):
    """A list's rows: a hairline under each, a copper bar on the selected one, the name in full ink and the rest a
    step back. `name`, `stars` and `chips` are column numbers. A model's own colours still win."""

    def __init__(self, view, name=None, stars=None, chips=()):
        super().__init__(view)
        self.view, self.name, self.stars, self.chips = view, name, stars, set(chips)
        self.hover = _HoverRow(view)

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)                # room for the margins, and for the name's heavier type
        return QSize(int(s.width() * (1.1 if self.name == index.column() else 1)) + 14, s.height())

    def paint(self, p, option, index):
        """Runs for every cell in sight on every scroll, so it asks the model for each thing once and draws plain
        words itself; going through the stylesheet for each cell doubled the cost of a scroll."""
        r, col, data = option.rect, index.column(), index.data
        picked = bool(option.state & _SELECTED)
        own, text = data(_BACK), data(_TEXT)
        text = "" if text is None else str(text)
        chip = bool(text) and col in self.chips
        if picked:
            p.fillRect(r, _q("select"))
        else:
            back = index.siblingAtColumn(self.name or 0).data(_BACK) if chip else own
            if back is not None:
                p.fillRect(r, back)
            if index.row() == self.hover.row:
                h = q("hover")
                h.setAlpha(150)
                p.fillRect(r, h)
        x, y, w, h = r.x(), r.y(), r.width(), r.height()
        p.fillRect(x, y + h - 1, w, 1, _q("line"))
        if picked and self.view.horizontalHeader().visualIndex(col) == 0:
            p.fillRect(x, y, 3, h, _q("accent"))
        special = data(_CHECK) is not None or data(_ICON) is not None
        if not text and not special:
            return
        if self.stars == col:
            p.save()
            self._stars(p, r, len(text))
            p.restore()
            return
        fg = data(_FORE)
        ink = (readable(fg, own is not None and not picked) if fg is not None
               else _q("ink" if picked or self.name is None or self.name == col else "soft"))
        font = data(_FONT)
        font = font.resolve(option.font) if font is not None else option.font
        if self.name == col:
            font = QFont(font)
            font.setWeight(QFont.DemiBold)
        if chip:
            p.save()
            self._chip(p, r, text, font, ink, own)
            p.restore()
            return
        if special:                                        # a tick box or an icon: the style knows how
            o = QStyleOptionViewItem(option)
            self.initStyleOption(o, index)
            o.backgroundBrush = Qt.NoBrush
            o.state &= ~(QStyle.State_Selected | QStyle.State_MouseOver | QStyle.State_HasFocus)
            o.palette.setColor(QPalette.Text, ink)
            o.rect = r.adjusted(5, 0, -3, -1)
            self.view.style().drawControl(QStyle.CE_ItemViewItem, o, p, self.view)
            return
        p.setFont(font)
        p.setPen(ink)
        align = data(_ALIGN)
        align = _LEFT if align is None else int(align) if int(align) & _VERTICAL else int(align) | int(Qt.AlignVCenter)
        fm = option.fontMetrics if font is option.font else QFontMetrics(font)
        p.drawText(x + 8, y, w - 14, h - 1, _LINE | align,
                   fm.elidedText(text.replace("\n", " "), option.textElideMode, w - 14))

    @staticmethod
    def _stars(p, r, n):
        f = QFont(p.font())
        f.setPointSizeF(f.pointSizeF() + 1)
        p.setFont(f)
        w = QFontMetrics(f).horizontalAdvance("★") + 1
        if not n:
            return
        for i in range(5):
            p.setPen(q("gold" if i < n else "star_off"))
            p.drawText(QRectF(r.left() + 7 + i * w, r.top(), w + 2, r.height()), Qt.AlignVCenter | Qt.AlignLeft, "★")

    @staticmethod
    def _chip(p, r, text, font, ink, own):
        f = QFont(font)
        f.setBold(True)
        f.setPointSizeF(max(6.5, f.pointSizeF() - 1.5))
        p.setFont(f)
        w = min(r.width() - 4, max(17, QFontMetrics(f).horizontalAdvance(text) + 9))
        box = QRectF(r.center().x() - w / 2 + 1, r.center().y() - 8, w, 17)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(own if own is not None else q("raised"))
        p.drawRoundedRect(box, 4, 4)
        p.setPen(ink)
        p.drawText(box, Qt.AlignCenter, text)


_COUNT = re.compile(r"^(.*?)  \(([\d,]+(?: · [\d,]+ on)?)\)$", re.S)


HEAD_ROLE = Qt.UserRole + 770           # a left pane line drawn as a heading


class TreeDelegate(QStyledItemDelegate):
    """The left pane: small spaced headings, and each line's count set at the right, out of the way of its name."""
    ROW, HEAD = 27, 34

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QSize(s.width(), self.HEAD if self._head(index) else self.ROW)

    @staticmethod
    def _head(index) -> bool:
        return not index.parent().isValid() and (bool(index.data(HEAD_ROLE)) or not index.flags() & Qt.ItemIsSelectable)

    def paint(self, p, option, index):
        o = QStyleOptionViewItem(option)
        self.initStyleOption(o, index)
        view = o.widget
        if self._head(index):
            p.save()
            f = QFont(view.font())
            f.setPointSizeF(max(6.5, f.pointSizeF() - 1))
            f.setWeight(QFont.DemiBold)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 0.9)
            p.setFont(f)
            p.setPen(q("muted"))
            m = _COUNT.match(o.text)
            if o.state & QStyle.State_Selected:
                p.fillRect(o.rect, q("select"))
            p.drawText(o.rect.adjusted(3, 6, -6, 0), Qt.AlignVCenter | Qt.AlignLeft, m.group(1) if m else o.text)
            if m:
                p.drawText(o.rect.adjusted(3, 6, -6, 0), Qt.AlignVCenter | Qt.AlignRight, m.group(2))
            p.restore()
            return
        fg = index.data(Qt.ForegroundRole)
        if fg is not None and index.data(Qt.BackgroundRole) is None:
            o.palette.setColor(QPalette.Text, readable(fg))
        m = _COUNT.match(o.text)
        picked = bool(o.state & QStyle.State_Selected)
        if m:
            o.text = m.group(1)
        if picked:                                         # from the pane's edge, under the indent as well
            first = index.column() == 0
            p.fillRect(QRectF(o.rect) if not first else QRectF(0, o.rect.top(), o.rect.right() + 1, o.rect.height()),
                       q("select"))
            if first:
                p.fillRect(QRectF(0, o.rect.top(), 3, o.rect.height()), q("accent"))
        elif o.state & QStyle.State_MouseOver:
            p.fillRect(o.rect, q("hover"))
        o.state &= ~(QStyle.State_Selected | QStyle.State_MouseOver | QStyle.State_HasFocus)
        whole = QRectF(o.rect)
        if m:
            f = QFont(o.font)
            f.setPointSizeF(max(6.5, f.pointSizeF() - 1))
            n, w = m.group(2), QFontMetrics(f).horizontalAdvance(m.group(2)) + 10
            p.save()
            p.setFont(f)
            p.setPen(q("accent" if picked else "muted"))
            p.drawText(whole.adjusted(0, 0, -6, 0), Qt.AlignVCenter | Qt.AlignRight, n)
            p.restore()
            o.rect = o.rect.adjusted(0, 0, -w, 0)
        o.textElideMode = Qt.ElideRight
        view.style().drawControl(QStyle.CE_ItemViewItem, o, p, view)

