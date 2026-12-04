"""No class may define the same method twice.

Python keeps the last one and says nothing, so a second `def _startup` quietly replaces the first and the
app loses whatever that first one did. 1.28 wrote exactly that while adding one line to Samples' start-up —
the tests still passed, because the lost method was only called at start-up. This reads the source so it
can't happen again.

The same for a module defining the same top-level function twice.
"""
from __future__ import annotations

import ast
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(os.path.dirname(HERE), "sm")

DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _files():
    for folder, _dirs, names in os.walk(PKG):
        if "__pycache__" in folder:
            continue
        for n in sorted(names):
            if n.endswith(".py"):
                yield os.path.join(folder, n)


def _overloads(body) -> set:
    """Names that are allowed to repeat: @property with its setter, @singledispatch, @overload."""
    ok = set()
    for b in body:
        for d in getattr(b, "decorator_list", []):
            text = ast.unparse(d)
            if text.endswith(".setter") or text.endswith(".deleter") or text.endswith(".register") \
                    or text in ("overload", "typing.overload"):
                ok.add(b.name)
    return ok


def test_no_class_defines_a_method_twice():
    bad = []
    for path in _files():
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), path)
        rel = os.path.relpath(path, os.path.dirname(HERE))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            allowed, seen = _overloads(node.body), {}
            for b in node.body:
                if isinstance(b, DEFS) and b.name not in allowed:
                    if b.name in seen:
                        bad.append(f"{rel}: {node.name}.{b.name} at lines {seen[b.name]} and {b.lineno}")
                    seen[b.name] = b.lineno
    assert not bad, "a later def silently replaces the earlier one:\n  " + "\n  ".join(bad)


def test_no_module_defines_a_function_twice():
    bad = []
    for path in _files():
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), path)
        rel = os.path.relpath(path, os.path.dirname(HERE))
        allowed, seen = _overloads(tree.body), {}
        for b in tree.body:
            if isinstance(b, DEFS) and b.name not in allowed:
                if b.name in seen:
                    bad.append(f"{rel}: {b.name} at lines {seen[b.name]} and {b.lineno}")
                seen[b.name] = b.lineno
    assert not bad, "a later def silently replaces the earlier one:\n  " + "\n  ".join(bad)
