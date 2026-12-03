"""The kit list, and the patterns a kit's page offers (1.19).

Both from Nigel, 2 Dec 2026: "When I click on a kit sometimes instead of opening the kit page it acts like a
spreadsheet", and "Patterns that I just added are not appearing in the kit sheet".
"""
from __future__ import annotations

import inspect
import os

from PySide6.QtWidgets import QAbstractItemView

from sm.kits.ui.main_window import MainWindow as KitsWindow


def test_the_kit_list_is_not_editable():
    """It was the one table in the app that never said this, so Qt's defaults turned a double-click into an
    inline cell editor — the "acts like a spreadsheet"."""
    src = inspect.getsource(KitsWindow.__init__)
    assert "setEditTriggers" in src and "NoEditTriggers" in src


def test_clicking_a_row_opens_the_kit_even_when_it_is_already_selected():
    """Opening on selection alone meant clicking the row you had just come back from did nothing."""
    assert "cellClicked" in inspect.getsource(KitsWindow.__init__)
    assert hasattr(KitsWindow, "_row_clicked")


def test_every_table_in_the_app_refuses_editing():
    """The Kits list was missed once; this notices the next one."""
    import pathlib
    import re

    bad = []
    for p in pathlib.Path("sm").rglob("*.py"):
        src = p.read_text(encoding="utf-8")
        makes = len(re.findall(r"=\s*QTableWidget\(", src)) + len(re.findall(r"=\s*QTreeWidget\(", src))
        if makes and "EditTriggers" not in src and "setItemWidget" not in src:
            bad.append(str(p))
    assert not bad, f"these make a table or tree and never refuse editing: {bad}"


def test_the_kit_page_rereads_patterns_that_appeared_while_the_app_was_running(tmp_path, monkeypatch):
    """The real complaint: patterns written to Drive after start-up were invisible on the kit page, because
    only Songs ever re-read them."""
    from sm.ui import main_window as MW

    reads = []

    class FakeStudio:
        patterns_dir = str(tmp_path)
        patterns: dict = {}

        def read_patterns(self):
            reads.append(1)

    class Win:
        studio = FakeStudio()
        refresh_patterns_if_changed = MW.MainWindow.refresh_patterns_if_changed

    w = Win()
    os.makedirs(os.path.join(str(tmp_path), "AI"), exist_ok=True)
    w.refresh_patterns_if_changed()
    assert len(reads) == 1, "the first ask must read"
    w.refresh_patterns_if_changed()
    assert len(reads) == 1, "and nothing should be re-read while the folder is unchanged"

    with open(os.path.join(str(tmp_path), "AI", "WEDR001 Cloister Shuffle.pmpat"), "w", encoding="utf-8") as f:
        f.write("{}")
    w.refresh_patterns_if_changed()
    assert len(reads) == 2, "a new pattern file on Drive must bring the list up to date"


def test_the_kit_page_asks_for_them():
    """The hook the kit page calls must be the one that refreshes; without this the fix is unreachable."""
    from sm.ui import main_window as MW
    assert "refresh_patterns_if_changed" in inspect.getsource(MW.MainWindow._kit_hooks)
