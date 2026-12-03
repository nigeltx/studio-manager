"""Sections keep in step (1.13.1, Nigel 1 Dec 2026: "The areas also need to do a data refresh because changes
from one are not being seen in the other"), and the section you are in is drawn in reverse."""
from __future__ import annotations

import os

from sm import trash
from sm import freshness
from sm.ui import style


def test_signature_notices_a_new_file_and_a_changed_one(tmp_path):
    root = tmp_path / "Patches"
    (root / "Take 5" / "Paid").mkdir(parents=True)
    f = root / "Take 5" / "Paid" / "bank.syx"
    f.write_bytes(b"x" * 10)
    first = freshness.signature(str(root))
    assert first[0] == 1 and first[1] == 10
    assert freshness.signature(str(root)) == first              # looking twice says the same
    (root / "Take 5" / "Paid" / "more.syx").write_bytes(b"y" * 4)
    assert freshness.signature(str(root)) != first              # a file arrived
    second = freshness.signature(str(root))
    f.write_bytes(b"x" * 11)
    assert freshness.signature(str(root)) != second             # a file grew


def test_signature_ignores_the_folders_no_section_reads(tmp_path):
    root = tmp_path / "Patches"
    (root / "Take 5" / "Paid").mkdir(parents=True)
    (root / "Take 5" / "Paid" / "bank.syx").write_bytes(b"x")
    base = freshness.signature(str(root))
    for skip in ("Backups", "Archive", "_Patch Manager", trash.OLD[0]):
        d = root / "Take 5" / skip
        d.mkdir(parents=True, exist_ok=True)
        (d / "junk.syx").write_bytes(b"z" * 99)
    assert freshness.signature(str(root)) == base


def test_signature_of_a_folder_that_is_not_there(tmp_path):
    assert freshness.signature(str(tmp_path / "nope")) == (0, 0, 0)
    assert freshness.signature("") == (0, 0, 0)


def test_watch_says_when_a_section_should_read_again(tmp_path):
    root = tmp_path / "Patterns"
    root.mkdir()
    (root / "a.pmpat").write_text("{}")
    w = freshness.Watch(str(root))
    assert not w.stale()                       # never settled: the section reads when it opens anyway
    w.settle()
    assert not w.stale()                       # nothing has changed since
    (root / "b.pmpat").write_text("{}")
    assert w.stale()                           # a file arrived while we were elsewhere
    w.settle()
    assert not w.stale()
    w.mark("a song copy")                      # something we did wrote in there
    assert w.stale()
    w.settle()
    assert not w.stale()


def test_the_rail_draws_the_section_you_are_in_in_reverse():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QToolButton
    QApplication.instance() or QApplication([])
    b = QToolButton()
    style.rail_selected(b, True)
    on = b.styleSheet()
    style.rail_selected(b, False)
    off = b.styleSheet()
    sel, ink = style.grey("select", dark=False), style.grey("on_select", dark=False)
    assert sel in on and ink in on and "font-weight:700" in on   # background where the text was
    assert "transparent" in off and sel not in off
