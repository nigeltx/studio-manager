"""Toolbar actions and the arguments Qt hands them (1.11.1).

Request a patch… failed on the installed app with "setCurrentText called with wrong argument types: (bool)".
QAction.triggered hands a bool — whether the action is checked — to any slot that will take one, so a slot
with arguments of its own gets that bool in its first argument. The tests here drove the dialog directly and
never went through the action, so nothing caught it.

This walks the source instead: a slot with arguments must never be wired straight to triggered.
"""
from __future__ import annotations

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIRED = re.compile(r"triggered\.connect\(self\.(\w+)\)")


def sources():
    for base, dirs, files in os.walk(os.path.join(ROOT, "sm")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for n in files:
            if n.endswith(".py"):
                yield os.path.join(base, n)


def test_no_slot_with_arguments_is_wired_straight_to_triggered():
    bad = []
    for path in sources():
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        for m in WIRED.finditer(text):
            name = m.group(1)
            d = re.search(r"def %s\(self([^)]*)\)" % re.escape(name), text)
            if d and d.group(1).strip().strip(","):
                line = text[:m.start()].count("\n") + 1
                bad.append(f"{os.path.relpath(path, ROOT)}:{line} {name}({d.group(1).strip(', ')})")
    assert bad == [], ("QAction.triggered passes a bool into the first argument. Wrap these in a lambda:\n  "
                       + "\n  ".join(bad))
