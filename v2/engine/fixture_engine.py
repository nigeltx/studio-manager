"""Read-only feasibility probe. No imports from sm, no studio path or MIDI access."""
import json
import sys
from pathlib import Path

def snapshot():
    # PyInstaller bundles this synthetic fixture next to __file__; source mode
    # uses the exact same JSON that the React browser build imports.
    bundled = Path(__file__).with_name("fixtures.json")
    path = bundled if bundled.is_file() else Path(__file__).resolve().parent.parent / "src" / "fixtures.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schemaVersion") != 1:
        raise ValueError("Unsupported fixture schema")
    return payload

if __name__ == "__main__":
    if sys.argv[1:] != ["snapshot"]:
        print("Only the read-only snapshot command is supported", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(snapshot(), ensure_ascii=True, separators=(",", ":")))
