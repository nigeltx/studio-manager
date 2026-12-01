"""No blue (Nigel, 30 Nov and 1 Dec 2026: "remove the blue and green colors", "No blue").

Three ways blue got into the app, and one check for each:

1. The palette. Fusion draws the selected row, the striped rows, a slider's groove and the focus ring from
   palette roles that are blue by default. style.no_blue replaces them.
2. Colours the app writes into a stylesheet or paints itself. These were "cool" greys — more blue in them
   than red — which is what still read as blue on a wide screen (1.13.1). Every grey the app chooses is now
   a true grey: red, green and blue the same.
3. New code. This test walks the source, so a cool grey added later fails here rather than on Nigel's screen.

sm/sheet.py is left out on purpose: the song sheet PDF keeps its colours.
"""
from __future__ import annotations

import os
import re

import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from sm.ui import style

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEX = re.compile(r"#([0-9a-fA-F]{6})\b")
EXCLUDE = {os.path.join("sm", "sheet.py")}


def _rgb(h: str):
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _sources():
    for d, dirs, files in os.walk(os.path.join(HERE, "sm")):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for f in files:
            if f.endswith(".py"):
                p = os.path.join(d, f)
                if os.path.relpath(p, HERE) not in EXCLUDE:
                    yield p


def test_no_colour_in_the_source_has_a_blue_cast():
    """A grey with more blue in it than red reads as blue. Saturated colours are allowed — amber, rust, red
    and the rating gold all stay — but none of them is bluer than it is red either."""
    bad = []
    for p in _sources():
        for n, line in enumerate(open(p, encoding="utf-8"), 1):
            for m in HEX.finditer(line):
                r, g, b = _rgb(m.group(1))
                if b > r:
                    bad.append(f"{os.path.relpath(p, HERE)}:{n}  #{m.group(1)}  (r={r} g={g} b={b})")
    assert not bad, "colours with a blue cast:\n  " + "\n  ".join(bad)


def test_the_app_greys_are_true_greys():
    for name, (light, dark) in style.GREYS.items():
        for h in (light, dark):
            r, g, b = _rgb(h.lstrip("#"))
            assert r == g == b, f"{name} {h} is not a true grey"
    assert style.grey("select", dark=False) != style.grey("select", dark=True)


@pytest.mark.parametrize("window", ["#ffffff", "#1e1e1e"])
def test_no_blue_leaves_no_blue_in_the_palette(window):
    """In either theme, after no_blue none of the roles Fusion draws those parts from is bluer than it is red.

    The palette is put back afterwards: it belongs to the whole application, so a test that left it dark would
    change what every later test sees."""
    app = QApplication.instance() or QApplication([])
    before = QPalette(app.palette())
    try:
        pal = QPalette()
        pal.setColor(QPalette.Window, QColor(window))
        app.setPalette(pal)
        style.no_blue(app)
        _check_palette(app.palette())
    finally:
        app.setPalette(before)


def _check_palette(out):
    roles = (QPalette.Highlight, QPalette.HighlightedText, QPalette.AlternateBase, QPalette.Link,
             QPalette.LinkVisited)
    for group in (QPalette.Active, QPalette.Inactive, QPalette.Disabled):
        for role in roles:
            c = out.color(group, role)
            assert c.blue() <= c.red(), f"{role} in {group} is {c.name()}"
            assert c.red() == c.green() == c.blue(), f"{role} in {group} is {c.name()}, not a true grey"
