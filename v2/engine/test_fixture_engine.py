import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine" / "fixture_engine.py"

class TestFixtureEngine(unittest.TestCase):
    def test_snapshot_exactly_matches_browser(self):
        result = subprocess.run([sys.executable, str(ENGINE), "snapshot"], capture_output=True, text=True, check=True, timeout=5)
        self.assertEqual(json.loads(result.stdout), json.loads((ROOT / "src" / "fixtures.json").read_text(encoding="utf-8")))
    def test_command_allowlist(self):
        result = subprocess.run([sys.executable, str(ENGINE), "write", "anywhere"], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
if __name__ == "__main__":
    unittest.main()
