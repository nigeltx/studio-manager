"""Every name the app uses must exist. A missing import is invisible to the other tests when the line that needs it
only runs on the studio PC — 1.6.0 shipped a kit page that raised NameError the first time Build from the recipe
was pressed, because its import had not landed and nothing exercised that line."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_nothing_in_sm_uses_a_name_that_does_not_exist():
    try:
        import pyflakes                                      # noqa: F401
    except ImportError:
        pytest.skip("pyflakes isn't installed")
    r = subprocess.run([sys.executable, "-m", "pyflakes", os.path.join(ROOT, "sm")],
                       capture_output=True, text=True)
    bad = [ln for ln in (r.stdout + r.stderr).splitlines()
           if "undefined name" in ln or "may be undefined" in ln]
    assert not bad, "\n".join(bad)
