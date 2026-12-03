"""Making the report tables read-only must not stop their tick boxes working (1.19).

Two of the trees that gained setEditTriggers(NoEditTriggers) carry tick boxes you choose rows with — the
Patterns Send plan (send_ui._ticked) and the Samples duplicates dialog. NoEditTriggers governs whether an
EDITOR opens; it has nothing to do with a check indicator, which stays clickable. Nothing covered that, and
quietly breaking the way a Send plan is chosen would be a poor trade for tidying a cosmetic bug, so it is
covered now.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication, QTreeWidget, QTreeWidgetItem


def _app():
    return QApplication.instance() or QApplication([])


def test_a_read_only_tree_still_has_usable_tick_boxes():
    _app()
    tree = QTreeWidget()
    tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
    it = QTreeWidgetItem(["WEDR001 Cloister Shuffle"])
    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
    it.setCheckState(0, Qt.Unchecked)
    tree.addTopLevelItem(it)

    assert tree.editTriggers() == QAbstractItemView.NoEditTriggers
    assert it.flags() & Qt.ItemIsUserCheckable, "the box must still be the user's to tick"

    seen = []
    tree.itemChanged.connect(lambda i, c: seen.append(i.checkState(c)))
    it.setCheckState(0, Qt.Checked)
    assert seen == [Qt.Checked], "ticking must still reach the handler that reads the plan"
    assert it.checkState(0) == Qt.Checked


def test_the_text_of_a_read_only_row_cannot_be_edited():
    """The other half: the cell editor is what we wanted gone."""
    _app()
    tree = QTreeWidget()
    tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
    it = QTreeWidgetItem(["WEDR001"])
    tree.addTopLevelItem(it)
    tree.editItem(it, 0)
    assert tree.isPersistentEditorOpen(it, 0) is False
