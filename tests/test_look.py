"""The look (sm/ui/look.py): every token reads on what it is drawn on, in both themes, and old inks are lifted."""
import re

import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem

from sm.ui import look, style


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    keep = (QPalette(a.palette()), a.styleSheet())
    yield a
    look._dark = False
    a.setStyleSheet(keep[1])
    a.setPalette(keep[0])


def _lum(h):
    v = [x / 255 for x in QColor(h).getRgb()[:3]]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def _contrast(a, b):
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("dark", [False, True])
def test_every_text_can_be_read_on_what_it_is_drawn_on(dark):
    pairs = [(t, b) for t in ("ink", "soft", "muted") for b in ("window", "rail", "surface", "raised", "on_synth")]
    pairs += [("ink", "select"), ("ink", "hover"), ("ink", "in_lib"), ("accent_ink", "accent"), ("accent_ink", "accent_hover"),
              ("warn", "warn_bg"), ("warn", "surface"), ("danger", "surface"), ("accent", "surface"), ("trans_ink", "trans")]
    bad = [f"{t} on {b}: {_contrast(look.c(t, dark), look.c(b, dark)):.1f}" for t, b in pairs
           if _contrast(look.c(t, dark), look.c(b, dark)) < 4.5]
    assert not bad, bad


@pytest.mark.parametrize("dark", [False, True])
def test_apply_dresses_the_app(app, dark):
    look.apply(app, dark)
    assert look.is_dark() == dark
    assert app.palette().color(QPalette.Base).name() == look.c("surface")
    sheet = app.styleSheet()
    assert not re.search(r"(?<!\w)@[a-z_]+|%\(", sheet), "every token and mark was filled in"
    for m in re.findall(r'url\("([^"]+)"\)', sheet):
        assert open(m, "rb").read(4) == b"\x89PNG"


def test_icons_turn_over_with_the_theme(app):
    from PySide6.QtWidgets import QToolButton
    b = QToolButton()
    look.apply(app, False)
    look.set_icon(b, "songs")
    light = b.icon().pixmap(20, 20).toImage()
    look.apply(app, True)
    assert b.icon().pixmap(20, 20).toImage() != light


def test_an_old_ink_is_readable_on_the_dark_theme(app):
    look.apply(app, True)
    assert look.readable(QColor("#282828")).name() == look.c("ink")
    assert look.readable(QColor("#282828"), on_own=True).name() == "#282828"     # it has its own pale background
    assert look.readable(QColor("#123456")).name() == "#123456"


def test_the_tables_draw(app):
    """The row delegate paints Python-side: a slip in it would fail on screen, not in any other test."""
    look.apply(app, True)
    t = QTableWidget(2, 3)
    style.table(t, name=0, stars=1, chips=(2,))
    for r in range(2):
        for c, v in enumerate(("Glass Choir", "★★★", "F")):
            t.setItem(r, c, QTableWidgetItem(v))
    t.selectRow(0)
    t.resize(400, 200)
    img = t.grab().toImage()
    seen = {img.pixelColor(x, y).name() for x in range(0, img.width(), 1) for y in range(0, img.height(), 2)}
    assert {look.c("select"), look.c("accent"), look.c("gold")} <= seen


def test_the_left_pane_keeps_its_words(app):
    """Counts are drawn apart from their names, but the line's text stays whole: other code and tests read it."""
    from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem
    t = QTreeWidget()
    h = style.tree_head(t, "LIBRARY")
    h.addChild(QTreeWidgetItem(["Bass  (1,204 · 16 on)"]))
    t.resize(300, 200)
    t.grab()
    assert h.child(0).text(0) == "Bass  (1,204 · 16 on)"
    m = look._COUNT.match(h.child(0).text(0))
    assert m.groups() == ("Bass", "1,204 · 16 on") and not look._COUNT.match("SONGS  (not read yet)")


def test_no_colour_is_written_anywhere_else():
    """Patterns' step view was white on a dark window because its colours were its own. A hex colour outside look.py is
    one that cannot follow the theme. The printed sheets are left out: paper is always white."""
    import os
    here = os.path.dirname(os.path.dirname(os.path.abspath(look.__file__)))
    bad = []
    for d, dirs, files in os.walk(here):
        for f in files:
            if f.endswith(".py") and f not in ("look.py", "sheet.py", "mapsheet.py"):
                for n, line in enumerate(open(os.path.join(d, f), encoding="utf-8"), 1):
                    if re.search(r"""["':\s]#[0-9a-fA-F]{6}\b""", line) or "Qt.gray" in line:
                        bad.append(f"{f}:{n} {line.strip()[:80]}")
    assert not bad, bad
