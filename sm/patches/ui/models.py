"""Qt models for the patch list."""
from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QColor, QFont

from ..library import ptypes
from ..library.formats import SYNTH_LABEL

COLUMNS = ["", "F", "Name", "Type", "Synth", "Pack", "Source", "Tags", "Rating", "Copies", "ID", "Slot"]
C_TYPE, C_TAGS, C_RATING, C_COPIES, C_ID, C_SLOT = 3, 7, 8, 9, 10, 11
from .theme import INK, tone  # noqa: E402

PICKED, AMBER, AMBER_TEXT = "#e7e7e7", "#fde7c7", "#7c2d12"


def picked_bg() -> QColor:
    """The "on a synth now" shade. 1.67.1 (Nigel: *too much contrast in dark mode. use dark grey (match the system)
    instead of white*): in dark mode it is a dark grey a step off the system's own rows, with the system's text."""
    from .theme import picked
    return QColor(picked())
TYPE_LABEL = {"ai": "AI", "free": "Free", "factory": "Factory", "paid": "Paid", "user": "User", "songs": "Songs", "unsorted": "Unsorted", "backup": "Backup",
              "card": "SD Card"}
STAR = "★"


def stars(n):
    return STAR * (n or 0)


def is_ai(r) -> bool:
    """1.10: the patch came from an AI source (spec 19.2). It is a mark, not a colour — 1.9 took those out."""
    return "ai" in set((r.get("types") or "").split(",")) - {""}


def type_text(r):
    if r["kind"] != "sound":
        return ""
    return ", ".join(ptypes.unpack(r.get("ptypes")) or [ptypes.UNKNOWN])


class PatchModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = [dict(r) for r in rows]
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLUMNS[section]
        if orientation == Qt.Horizontal and role == Qt.ToolTipRole and section == 0:
            return "▶ = a preview recording is available (press Space to play it)"
        if orientation == Qt.Horizontal and role == Qt.ToolTipRole and section == 1:
            return "F = a factory preset, AI = written by an AI. A shaded row is a sound that is on a synth now."
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        r, c = self.rows[index.row()], index.column()
        if role == Qt.DisplayRole:
            if c == 0:
                return "▶" if r["has_preview"] else ""
            if c == 1:
                return "F" if r.get("is_factory") else ("AI" if is_ai(r) else "")
            if c == 2:
                return r["name"]
            if c == C_TYPE:
                return type_text(r)
            if c == 4:
                return SYNTH_LABEL.get(r["synth"], r["synth"])
            if c == 5:
                return r["pack"] or ""
            if c == 6:
                return ", ".join(TYPE_LABEL.get(t, t) for t in sorted(set((r["types"] or "").split(",")) - {""}))
            if c == C_TAGS:
                return " ".join(t for t in (r["tags"] or "").split() if not t.endswith("?"))
            if c == C_RATING:
                return stars(r["rating"])
            if c == C_COPIES:
                return str(r["n_origins"]) if r["n_origins"] and r["n_origins"] > 1 else ""
            if c == C_ID:
                return r.get("pid") or ""
            if c == C_SLOT:                         # 1.67.1: where it is on its own synth, as Patches knows it
                return r.get("slots") or ""
        if role == Qt.UserRole:                     # sort key
            if c == C_RATING:
                return r["rating"] or 0
            if c == C_COPIES:
                return r["n_origins"] or 0
            if c == C_ID and r.get("pid"):
                return f"{r['pid'][:2]}{int(r['pid'][2:]):06d}"
            if c == C_SLOT:                         # by number, so 202 comes before 1300; no slot sorts last
                return r.get("first_slot") if r.get("first_slot") is not None else 10 ** 9
            return (self.data(index, Qt.DisplayRole) or "").lower()
        if role == Qt.BackgroundRole:
            if c == 1 and r.get("is_factory"):
                return QColor(AMBER)
            if c == 1 and is_ai(r):
                return picked_bg()
            if r.get("on_synth"):
                return picked_bg()
        if role == Qt.TextAlignmentRole and c == 1:
            return int(Qt.AlignCenter)
        if role == Qt.ForegroundRole:
            from .theme import is_dark
            shade = not is_dark()                   # the "on a synth" shade is light only in light mode
            lit = (c == 1 and (r.get("is_factory") or (is_ai(r) and shade))) or (r.get("on_synth") and shade)
            if c == C_TYPE and r["kind"] == "sound" and not r.get("ptype_user"):
                return QColor("#545454") if lit else tone("#545454", "#a2a2a2")
            if c == C_RATING:
                return QColor("#b7791f") if lit else tone("#b7791f", "#f6c453")
            if c == 0:
                return QColor("#181818") if lit else tone("#181818", "#e7e7e7")
            if c == 1:
                return QColor(AMBER_TEXT) if lit else tone(AMBER_TEXT, "#fdba74")
            if r["kind"] != "sound":
                return QColor("#727272") if lit else tone("#727272", "#a2a2a2")
            if lit:
                return QColor(INK)
        if role == Qt.FontRole and c == 1:
            f = QFont(); f.setBold(True); return f
        if role == Qt.ToolTipRole:
            if r.get("on_synth") and c in (1, 2):
                return "On the synth now: " + (r.get("places") or "")
            if c == 1 and r.get("is_factory"):
                return "A factory preset"
            if c == 1 and is_ai(r):
                return "Written by an AI — it lives in Sources › AI"
            if c == C_TYPE and r["kind"] == "sound":
                return ptypes.how(r).capitalize() + " · right-click → Set type… to change it"
            if c == C_ID and r.get("pid"):
                return ("The preset's own ID: type code + number. It stays with the sound; a new type gives a new ID. "
                        "Type the ID in the search box to find it.")
            if c == C_TAGS:
                sugg = [t[:-1] for t in (r["tags"] or "").split() if t.endswith("?")]
                return ("Suggested (not yet confirmed): " + ", ".join(sugg)) if sugg else None
            if c == 2 and r["kind"] != "sound":
                return {"backup": "A whole-synth backup, kept as one item"}.get(r["kind"])
        if role == Qt.FontRole and c == C_TYPE and r["kind"] == "sound" and not r.get("ptype_user"):
            f = QFont(); f.setItalic(True); return f
        if role == Qt.FontRole and c == 2 and r["kind"] != "sound":
            f = QFont(); f.setItalic(True); return f
        return None

    def row(self, i):
        return self.rows[i]


class SortProxy(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSortRole(Qt.UserRole)
