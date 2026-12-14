"""Delete… and the Deleted history (1.30): the one confirmation and the one Undo, for every section.

The confirmation shows every file the delete would touch, grouped the way the libraries are, with a song's own
copies tickable so a pattern or a kit worth reusing can be kept — and with anything locked listed underneath
with its reason, rather than quietly left out. Nothing is deleted: it says where the files go and that Undo is
on History.
"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout)

from sm import deletion as D
from sm import marker
from sm.ui import style

WARN = "#7c2d12"                        # the rust the rest of the app uses for "look at this"


def size_text(n: int) -> str:
    if n < 1024:
        return f"{n:,} bytes"
    for unit, div in (("KB", 1 << 10), ("MB", 1 << 20), ("GB", 1 << 30)):
        if n < div * 1024 or unit == "GB":
            return f"{n / div:,.1f} {unit}"
    return f"{n:,} bytes"


def when_text(at: float) -> str:
    return time.strftime("%a %d %b, %H:%M", time.localtime(at)) if at else ""


# --------------------------------------------------------------------------------- the confirmation
def confirm(parent, plan: D.Plan) -> bool:
    """Show the plan and ask. -> True when it should go ahead; the plan's tick marks are left as chosen."""
    if not plan.items:
        QMessageBox.information(parent, "Delete", "There is nothing to delete.")
        return False
    if not plan.ok and plan.blocked:
        d = plan.blocked[0]
        QMessageBox.information(parent, "Delete", f"<b>{d.label}</b><br><br>{d.problem}" if len(plan.blocked) == 1
                                else "None of those can be deleted:<br><br>• "
                                     + "<br>• ".join(f"{i.label} — {i.problem}" for i in plan.blocked[:8]))
        return False
    return DeleteDialog(parent, plan).exec() == QDialog.Accepted


class DeleteDialog(QDialog):
    def __init__(self, parent, plan: D.Plan):
        super().__init__(parent)
        self.plan = plan
        self.setWindowTitle("Delete")
        self.resize(620, 480)
        v = QVBoxLayout(self)

        v.addWidget(style.title(QLabel(f"Delete {plan.title}?"), big=True))
        lead = QLabel("Nothing is deleted outright. Everything below moves into its library's own "
                      f"<i>{marker.NAME} › {D.TRASH}</i> folder, where the app never reads it again, and "
                      "<b>Undo</b> on History puts it back. Empty the trash when you want the space.")
        lead.setWordWrap(True)
        v.addWidget(style.muted(lead))

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["What", "Size"])
        self.tree.setSelectionMode(QAbstractItemView.NoSelection)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)   # nothing here is typed into
        self.tree.setRootIsDecorated(True)
        self.tree.setAlternatingRowColors(True)          # style.table is for tables; a tree sets its own
        self.tree.setColumnWidth(0, 500)
        self.tree.setColumnWidth(1, 110)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setHighlightSections(False)
        v.addWidget(self.tree, 1)

        self.note = QLabel()
        self.note.setWordWrap(True)
        v.addWidget(style.muted(self.note))

        bb = QDialogButtonBox()
        self.go = bb.addButton("Delete", QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

        self._fill()
        self.tree.itemChanged.connect(self._ticked)

    # ------------------------------------------------------------------ filling
    def _fill(self):
        self.tree.clear()
        groups = {}
        for it in self.plan.items:
            if not it.ok:
                continue
            groups.setdefault(it.what, []).append(it)
        for what, items in groups.items():
            head = style.tree_head(self.tree, style.counted(what, len(items)))
            head.setExpanded(True)
            for it in items:
                # The path inside the library, not the bare name: a song's copies are all called the same
                # thing, so the name alone would be five identical rows.
                row = QTreeWidgetItem(head, [it.rel, size_text(it.size)])
                row.setData(0, Qt.UserRole, it)
                row.setToolTip(0, os.path.join(it.library, it.rel))
                if it.optional:
                    row.setFlags(row.flags() | Qt.ItemIsUserCheckable)
                    row.setCheckState(0, Qt.Checked if it.chosen else Qt.Unchecked)
                    row.setToolTip(0, "A copy made for this song. Untick it to keep it.")
        if self.plan.blocked:
            head = style.tree_head(self.tree, style.counted("Left alone", len(self.plan.blocked)))
            head.setExpanded(True)
            for it in self.plan.blocked:
                row = QTreeWidgetItem(head, [f"{it.label} — {it.problem}", ""])   # the group says the library
                row.setToolTip(0, it.problem)
                row.setForeground(0, Qt.gray)
        self.tree.setCurrentItem(None)                   # a heading must never look like a selected row
        self._ticked()

    def _ticked(self, *_):
        for i in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(i)
            for j in range(head.childCount()):
                row = head.child(j)
                it = row.data(0, Qt.UserRole)
                if it is not None and it.optional:
                    it.chosen = row.checkState(0) == Qt.Checked
        n, b = len(self.plan.going), self.plan.bytes
        kept = [i for i in self.plan.items if i.ok and not i.chosen]
        text = f"{style.plural(n, 'item')}, {size_text(b)}." if n else "Nothing is ticked."
        if kept:
            text += f"  Keeping {style.plural(len(kept), 'copy', 'copies')}."
        self.note.setText(text)
        self.go.setEnabled(n > 0)


# --------------------------------------------------------------------------------- the history and Undo
class DeletedDialog(QDialog):
    """History › Deleted: what each delete took, with Undo, and Empty the trash.

    `after_undo` is called with the libraries a successful Undo put files back into, so the window can rescan
    just those sections."""

    def __init__(self, parent, studio_root: str, after_undo=None):
        super().__init__(parent)
        self.root = studio_root
        self.after_undo = after_undo
        self.setWindowTitle("Deleted")
        self.resize(620, 460)
        v = QVBoxLayout(self)
        v.addWidget(style.title(QLabel("Deleted"), big=True))
        lead = QLabel(f"Everything deleted from a library, newest first. The files are in each library's "
                      f"<i>{marker.NAME} › {D.TRASH}</i> folder until the trash is emptied, so Undo can put "
                      "them back — unless something is there again, which wins.")
        lead.setWordWrap(True)
        v.addWidget(style.muted(lead))

        self.lst = QListWidget()
        self.lst.itemSelectionChanged.connect(self._picked)
        v.addWidget(self.lst, 1)

        self.note = QLabel()
        self.note.setWordWrap(True)
        v.addWidget(style.muted(self.note))

        row = QHBoxLayout()
        self.undo_btn = QPushButton("Undo this delete")
        self.undo_btn.clicked.connect(self._undo)
        row.addWidget(self.undo_btn)
        self.empty_btn = QPushButton("Empty the trash…")
        self.empty_btn.clicked.connect(self._empty)
        row.addWidget(self.empty_btn)
        row.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        v.addLayout(row)

        self._fill()

    # ------------------------------------------------------------------ filling
    def _fill(self):
        self.lst.clear()
        self.recs = D.history(self.root)
        for r in self.recs:
            where = sorted({m["library"] for m in r.moves})
            text = f"{when_text(r.at)}   {r.title}"
            tail = ", ".join(where) + f" · {style.plural(len(r.moves), 'item')}"
            it = QListWidgetItem(f"{text}\n      {tail}" + ("   — put back" if r.undone else ""))
            if r.undone:
                it.setForeground(Qt.gray)
            self.lst.addItem(it)
        if not self.recs:
            self.lst.addItem(QListWidgetItem("Nothing has been deleted."))
            self.lst.setEnabled(False)
        else:
            self.lst.setCurrentRow(0)
        total = sum(size for _d, size, _w in D.in_trash(self.root))
        self.empty_btn.setEnabled(total > 0)
        self.empty_btn.setToolTip(f"{size_text(total)} in the trash" if total else "The trash is empty")
        self._picked()

    def _rec(self):
        i = self.lst.currentRow()
        return self.recs[i] if self.recs and 0 <= i < len(self.recs) else None

    def _picked(self):
        r = self._rec()
        self.undo_btn.setEnabled(bool(r) and not r.undone)
        if r is None:
            self.note.setText("")
            return
        lines = [f"{m['library']} › {m['rel']}" for m in r.moves[:6]]
        more = len(r.moves) - len(lines)
        self.note.setText("  •  ".join(lines) + (f"  … and {more:,} more" if more > 0 else "")
                          + (f"<br><span style='color:{WARN}'>{'<br>'.join(r.problems)}</span>"
                             if r.problems else ""))

    # ------------------------------------------------------------------ doing it
    def _undo(self):
        r = self._rec()
        if r is None:
            return
        problems = D.undo(self.root, r)
        libs = sorted({m["library"] for m in r.moves})
        if problems:
            QMessageBox.warning(self, "Undo", "Some of it was left in the trash:<br><br>• "
                                + "<br>• ".join(problems[:10]))
        if callable(self.after_undo):
            self.after_undo(libs)
        self._fill()

    def _empty(self):
        folders = D.in_trash(self.root)
        total = sum(size for _d, size, _w in folders)
        if QMessageBox.question(self, "Empty the trash",
                                f"Really delete {style.plural(len(folders), 'deleted batch', 'deleted batches')}"
                                f" — {size_text(total)}?<br><br>This is the one thing in the app that cannot be "
                                "undone. Undo will no longer put any of it back.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        gone, freed = D.empty(self.root)
        QMessageBox.information(self, "Empty the trash",
                                f"{style.plural(gone, 'batch', 'batches')} deleted, {size_text(freed)} freed.")
        self._fill()


# --------------------------------------------------------------------------------- the one action
SECTION = {"Songs": "songs", "Patterns": "patterns", "Patches": "patches", "Samples": "samples", "Kits": "kits",
           "Effects": "effects"}


def main_window(section_win):
    """The Studio Manager window, reached from any section's own window. Each section holds it on its hooks."""
    for attr in ("hooks", "songs"):
        w = getattr(getattr(section_win, attr, None), "win", None)
        if w is not None:
            return w
    return section_win if hasattr(section_win, "mark_stale") else None


def studio_root(section_win) -> str:
    win = main_window(section_win)
    try:
        return win.settings["studio_root"]
    except (AttributeError, KeyError, TypeError):
        return ""


def do_delete(section_win, plan: D.Plan, forget=None):
    """Confirm the plan, move it to the trash, and tell every section whose folder was written that it must read
    it again. `forget` is called with the moves of this section's own library, so it can take the rows out of its
    database rather than leave them to show up as missing. -> the Record, or None when nothing happened."""
    if not confirm(section_win, plan):
        return None
    rec = D.run(plan)
    if rec.problems:
        QMessageBox.warning(section_win, "Delete", "Some of it could not be moved:<br><br>• "
                            + "<br>• ".join(rec.problems[:10]))
    if not rec.moves:
        return rec
    if callable(forget):
        forget([m for m in rec.moves])
    win = main_window(section_win)
    if win is not None:
        keys = [SECTION[m["library"]] for m in rec.moves if m["library"] in SECTION]
        win.mark_stale(*sorted(set(keys)), why=f"deleted {plan.title}")
    return rec
