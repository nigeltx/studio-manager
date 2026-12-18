"""One look for every section (1.2, Nigel's UI review, 29 Nov 2026): titles, section headings, tables, the left
pane's headings, device pills, the star rating, plurals, and what the window remembers (ui.json: column widths, the
section and song last open, the window's size). Colours follow the Windows theme: muted text comes from the palette,
and the few highlight colours always carry their own dark text."""
from __future__ import annotations

import json
import os

from PySide6.QtCore import QByteArray, Qt, QTimer, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPushButton, QSizePolicy,
                               QToolButton, QTreeWidgetItem, QWidget)

from sm.settings import app_dir

ROW_H = 24
GOLD = "#b7791f"

# 1.13.1 (Nigel, 1 Dec 2026: "The background under Select a patch in patches is still blue"). The greys the app
# had were "cool" greys — more blue in them than red — which is what kept reading as blue on a wide screen. Every
# grey the app chooses is now a true grey: red, green and blue the same. GREYS is the whole set, light then dark,
# and test_no_blue.py checks that nothing here or in a stylesheet breaks the rule.
GREYS = {
    "select":   ("#595959", "#6e6e6e"),       # the selected row, and the section you are in
    "select_q": ("#a0a0a0", "#4a4a4a"),       # the same, when the window hasn't got the focus
    "stripe":   ("#f2f2f2", "#2b2b2b"),       # every other row, and the panels that use alternate-base
    "ink":      ("#262626", "#d6d6d6"),       # a link, and other text that must not be the system's blue
    "ink_soft": ("#595959", "#9c9c9c"),       # a visited link, a dim mark
    "on_select": ("#ffffff", "#ffffff"),      # text on "select"
}


def grey(name: str, dark: bool | None = None) -> str:
    """One of the app's true greys, for the theme in use (GREYS above)."""
    if dark is None:
        from sm.patches.ui.theme import is_dark
        dark = is_dark()
    return GREYS[name][1 if dark else 0]


def no_blue(app):
    """Nigel, 1 Dec 2026: "No blue". Fusion draws the selected row, the striped rows, a slider's groove and
    the focus ring in its own blue, and that blue comes from the palette rather than from anything the app
    sets. This swaps those few palette roles for true greys (GREYS above), in whichever theme Windows is in.
    It is the only place the app touches the palette: everything else still follows Windows."""
    from PySide6.QtGui import QColor
    pal = app.palette()
    dark = pal.color(QPalette.Window).lightness() < 128
    stripe = QColor(grey("stripe", dark))
    if dark:
        # 1.67.1 (Nigel: the alternating rows have too much contrast in dark mode, match the system): the stripe is
        # the system's own row colour a small step lighter, rather than a fixed grey that may not suit it
        v = min(255, pal.color(QPalette.Base).lightness() + 10)
        stripe = QColor(v, v, v)
    rows = {QPalette.Highlight: QColor(grey("select", dark)),
            QPalette.HighlightedText: QColor(grey("on_select", dark)),
            QPalette.AlternateBase: stripe,
            QPalette.Link: QColor(grey("ink", dark)),
            QPalette.LinkVisited: QColor(grey("ink_soft", dark))}
    for group in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
        for role, colour in rows.items():
            pal.setColor(group, role, colour)
    pal.setColor(QPalette.Inactive, QPalette.Highlight, QColor(grey("select_q", dark)))
    app.setPalette(pal)
    if not getattr(app, "_sm_follow_scheme", False):
        # Windows switching light/dark while the app runs gives Qt a fresh palette, which would bring back Fusion's
        # stripes and blue: apply the greys again once it has landed
        app._sm_follow_scheme = True
        try:
            from PySide6.QtCore import QTimer
            app.styleHints().colorSchemeChanged.connect(lambda *_: QTimer.singleShot(0, lambda: no_blue(app)))
        except (AttributeError, RuntimeError):
            pass


def rail_selected(button, on: bool):
    """1.13.1 (Nigel: "The major areas … need to highlight which one is selected by reversing the text and
    background colors"). The section you are in is drawn the other way round — background where the text was —
    so it reads at a glance from across the room. Qt's own "checked" look is a faint sunken edge, which on a
    wide screen is no mark at all."""
    from sm.patches.ui.theme import is_dark
    dark = is_dark()
    if on:
        button.setStyleSheet(
            f"QToolButton {{ background:{grey('select', dark)}; color:{grey('on_select', dark)}; "
            f"font-weight:700; border:1px solid {grey('select', dark)}; border-radius:4px; }}"
            f"QToolButton:hover {{ background:{grey('select', dark)}; }}")
    else:
        button.setStyleSheet(
            "QToolButton { background:transparent; border:1px solid transparent; border-radius:4px; }"
            f"QToolButton:hover {{ background:{grey('stripe', dark)}; }}")


# ---------------------------------------------------------------- words
def plural(n: int, word: str, many: str = "") -> str:
    """'1 song', '2 songs', '1 patch', '3 patches'."""
    return f"{n:,} {word if n == 1 else (many or word + 's')}"


def friendly(err: str) -> str:
    """A raw device error as a plain sentence for the status bar."""
    e = (err or "").lower()
    if "portaudio" in e or "audio output" in e or "no preview audio" in e:
        return "No audio output found — playback is off"
    if "alsa" in e or "midiin" in e or "midiout" in e or "midi ports" in e:
        return "No MIDI ports found"
    return err


# ---------------------------------------------------------------- text
def title(label: QLabel, big: bool = False) -> QLabel:
    """The title of the middle pane or the inspector."""
    f = label.font()
    f.setBold(True)
    f.setPointSizeF(f.pointSizeF() + (4 if big else 2.5))
    label.setFont(f)
    label.setStyleSheet("")
    label.setWordWrap(True)
    return label


def muted(label: QLabel) -> QLabel:
    """Secondary text, in the theme's own grey."""
    label.setStyleSheet("")
    label.setForegroundRole(QPalette.PlaceholderText)
    return label


def heading(text: str) -> QLabel:
    """A section heading inside a card or inspector: bold, sentence case, no colour."""
    lab = QLabel(text)
    f = lab.font()
    f.setBold(True)
    f.setPointSizeF(f.pointSizeF() + 1)
    lab.setFont(f)
    lab.setContentsMargins(0, 10, 0, 2)
    return lab


# ---------------------------------------------------------------- left pane
def tree_head(tree, text: str) -> QTreeWidgetItem:
    """LIBRARY / SOURCES / TARGETS / SMART LISTS: a bold heading that can't be selected."""
    it = QTreeWidgetItem([text])
    f = it.font(0)
    f.setBold(True)
    it.setFont(0, f)
    it.setFlags(Qt.ItemIsEnabled)
    tree.addTopLevelItem(it)
    it.setExpanded(True)
    return it


def style_head(it: QTreeWidgetItem):
    f = it.font(0)
    f.setBold(True)
    it.setFont(0, f)
    it.setForeground(0, it.treeWidget().palette().text() if it.treeWidget() else it.foreground(0))


def counted(text: str, n) -> str:
    return f"{text}  ({n:,})" if isinstance(n, int) else text


# ---------------------------------------------------------------- tables
def table(view, stretch_last: bool = True):
    """The same table everywhere: 24-pixel rows, striped, whole-row selection, plain headers, no wrapping."""
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setWordWrap(False)
    view.verticalHeader().setVisible(False)
    view.verticalHeader().setDefaultSectionSize(ROW_H)
    view.verticalHeader().setMinimumSectionSize(ROW_H)
    hh = view.horizontalHeader()
    hh.setHighlightSections(False)
    hh.setStretchLastSection(stretch_last)
    hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    f = hh.font()
    f.setBold(False)
    hh.setFont(f)
    return view


def remember_columns(view, key: str):
    """Keep this table's column widths, order and sort between runs (ui.json › columns › key). Call after the columns
    exist. A saved state for a different number of columns is ignored."""
    hh: QHeaderView = view.horizontalHeader()
    saved = (ui_get("columns") or {}).get(key)
    if saved and saved.get("n") == hh.count():
        try:
            hh.restoreState(QByteArray.fromBase64(saved["state"].encode()))
        except Exception:  # noqa: BLE001
            pass
    timer = QTimer(view)
    timer.setSingleShot(True)
    timer.setInterval(600)

    def save():
        cols = dict(ui_get("columns") or {})
        cols[key] = {"n": hh.count(), "state": bytes(hh.saveState().toBase64()).decode()}
        ui_set("columns", cols)
    timer.timeout.connect(save)
    for sig in (hh.sectionResized, hh.sectionMoved, hh.sortIndicatorChanged):
        sig.connect(lambda *_: timer.start())


# ---------------------------------------------------------------- toolbar
def spacer() -> QWidget:
    w = QWidget()
    w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    return w


def help_button(tip: str, fn) -> QPushButton:
    b = QPushButton("?")
    b.setFixedWidth(26)
    b.setToolTip(tip)
    b.clicked.connect(fn)
    return b


def pill(label, text: str, ok: bool = False, warn: bool = False):
    """A device's state at the right of the toolbar: amber when something wants attention, grey
    otherwise. `ok` is kept so callers read the same, but it no longer colours anything (1.9: no
    blue or green in the app) - the words in the pill say whether it is connected."""
    label.setText(f"  {text}  ")
    bg, fg = ("#fde8d0", "#7c2d12") if warn else ("#e7e7e7", "#282828")   # no green for ok: the words say it
    label.setStyleSheet(f"background:{bg};color:{fg};font-weight:600;border-radius:8px;padding:3px;")


# ---------------------------------------------------------------- rating
class Stars(QWidget):
    """Five stars to click, and 'clear' (keys 1–5 and 0 are the section's own shortcuts)."""
    changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.value = 0
        self.btns = []
        for i in range(1, 6):
            b = QToolButton()
            b.setText("☆")
            b.setAutoRaise(True)
            b.setStyleSheet(f"font-size:18px; color:{GOLD}; border:none;")
            b.setToolTip(f"{i} star{'s' if i > 1 else ''} (key {i})")
            b.clicked.connect(lambda _=False, i=i: self._pick(i))
            row.addWidget(b)
            self.btns.append(b)
        self.clear_btn = QToolButton()
        self.clear_btn.setText("clear")
        self.clear_btn.setToolTip("No rating (key 0)")
        self.clear_btn.clicked.connect(lambda: self._pick(0))
        row.addWidget(self.clear_btn)
        row.addStretch(1)

    def set(self, n):
        self.value = int(n or 0)
        for i, b in enumerate(self.btns, 1):
            b.setText("★" if i <= self.value else "☆")

    def _pick(self, n):
        self.set(n)
        self.changed.emit(n)


# ---------------------------------------------------------------- what the window remembers
_ui = None


def _ui_path() -> str:
    return os.path.join(app_dir(), "ui.json")


def _load() -> dict:
    global _ui
    if _ui is None or _ui.get("__path") != _ui_path():
        try:
            with open(_ui_path(), encoding="utf-8") as f:
                _ui = json.load(f)
        except (OSError, ValueError):
            _ui = {}
        _ui["__path"] = _ui_path()
    return _ui


def ui_get(key: str, default=None):
    return _load().get(key, default)


def ui_set(key: str, value):
    d = _load()
    d[key] = value
    try:
        tmp = _ui_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in d.items() if k != "__path"}, f, indent=1)
        os.replace(tmp, _ui_path())
    except OSError:
        pass
