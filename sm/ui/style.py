"""The parts every section is built from (1.2, Nigel's UI review, 29 Nov 2026): titles, panels, tables, the left
pane, device pills, the star rating, plurals, and what the window remembers (ui.json: column widths, the section and
song last open, the window's size). What they look like - every colour, and the stylesheet - is in sm/ui/look.py."""
from __future__ import annotations

import json
import os

from PySide6.QtCore import QByteArray, Qt, QTimer, Signal

from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QSizePolicy, QToolButton, QTreeWidgetItem, QVBoxLayout, QWidget)

from sm.settings import app_dir

from sm.ui import look

ROW_H = 32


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
    f.setPointSizeF(f.pointSizeF() + (8 if big else 4))
    label.setFont(f)
    label.setStyleSheet("")
    label.setWordWrap(True)
    return label


def muted(label: QLabel) -> QLabel:
    """Secondary text, in the theme's own grey."""
    label.setStyleSheet("")
    return look.mark(label, tone="muted")


def heading(text: str) -> QLabel:
    """A section heading inside a card or inspector: bold, sentence case, no colour."""
    lab = QLabel(text)
    f = lab.font()
    f.setBold(True)
    f.setPointSizeF(f.pointSizeF() + 1)
    lab.setFont(f)
    lab.setContentsMargins(0, 10, 0, 2)
    return lab


def rule() -> QFrame:
    """A hairline between two parts of a panel."""
    return look.mark(QFrame(), rule=True)


class Panel(QFrame):
    """A titled box: the title at the left of its first line, its buttons at the right of it, the rest under it."""

    def __init__(self, text: str = "", kind: str = "true"):
        super().__init__()
        look.mark(self, panel=kind)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 12, 16, 14)
        self.body.setSpacing(8)
        self.head = QHBoxLayout()
        self.head.setSpacing(6)
        if text:
            lab = heading(text)
            lab.setContentsMargins(0, 2, 0, 2)
            self.head.addWidget(lab)
            self.head.addStretch(1)
            self.body.addLayout(self.head)


def pane(widget, layout=None):
    """A middle or right-hand pane standing on the list colour, with the margins every pane has."""
    look.mark(widget, pane=True)
    if layout is not None:
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
    return widget


def form(layout):
    """A form's labels a step back from its values, and room between its rows."""
    from PySide6.QtWidgets import QFormLayout
    layout.setVerticalSpacing(9)
    layout.setHorizontalSpacing(14)
    for i in range(layout.rowCount()):
        it = layout.itemAt(i, QFormLayout.LabelRole)
        if it is not None and isinstance(it.widget(), QLabel):
            muted(it.widget())
    return layout


def primary(button):
    """The one button a page is really for."""
    button.setStyleSheet("")
    return look.mark(button, primary=True)


# ---------------------------------------------------------------- left pane
def dress_tree(tree):
    """The left pane's rows (look.TreeDelegate), the first time a heading is put in it."""
    if not isinstance(tree.itemDelegate(), look.TreeDelegate):
        tree.setItemDelegate(look.TreeDelegate(tree))
        tree.setIndentation(15)
        tree.setMouseTracking(True)


def tree_head(tree, text: str) -> QTreeWidgetItem:
    """LIBRARY / SOURCES / TARGETS / SMART LISTS: a bold heading that can't be selected."""
    it = QTreeWidgetItem([text])
    dress_tree(tree)
    it.setFlags(Qt.ItemIsEnabled)
    tree.addTopLevelItem(it)
    it.setExpanded(True)
    return it


def style_head(it: QTreeWidgetItem):
    """A heading made somewhere else (Samples): the same look as tree_head's."""
    it.setData(0, look.HEAD_ROLE, True)
    if it.treeWidget():
        dress_tree(it.treeWidget())


def counted(text: str, n) -> str:
    return f"{text}  ({n:,})" if isinstance(n, int) else text


# ---------------------------------------------------------------- tables
def table(view, stretch_last: bool = True, name=None, stars=None, chips=()):
    """The same table everywhere: a hairline under each row, whole-row selection, plain headers, no wrapping.
    `name` is the column to read first, `stars` a rating, `chips` short marks: see look.RowDelegate."""
    view.setAlternatingRowColors(False)
    view.setShowGrid(False)
    view.setItemDelegate(look.RowDelegate(view, name, stars, chips))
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
    b.setFixedWidth(30)
    look.mark(b, small=True)
    b.setToolTip(tip)
    b.clicked.connect(fn)
    return b


def pill(label, text: str, ok: bool = False, warn: bool = False):
    """A device's state at the right of the toolbar: amber when something wants attention, full ink once it has been
    read, and a step back until then."""
    label.setText(text)
    look.mark(label, pill="warn" if warn else "ok" if ok else "plain")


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
            look.mark(b, star=True)
            b.setToolTip(f"{i} star{'s' if i > 1 else ''} (key {i})")
            b.clicked.connect(lambda _=False, i=i: self._pick(i))
            row.addWidget(b)
            self.btns.append(b)
        self.clear_btn = QToolButton()
        self.clear_btn.setText("clear")
        look.mark(self.clear_btn, quiet=True)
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
