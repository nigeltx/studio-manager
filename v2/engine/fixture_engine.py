"""Allowlisted V2 isolated engine; fixture mode and local copied Presets index."""
import json
import sqlite3
import sys
from pathlib import Path

# Source-mode tests use the exact V1 code in this same repository; the bundled
# app obtains these imports from PyInstaller (--paths repository root).
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import preset_library as presets
import preset_edits

def snapshot():
    bundled = Path(__file__).with_name("fixtures.json")
    path = bundled if bundled.is_file() else Path(__file__).resolve().parent.parent / "src" / "fixtures.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schemaVersion") != 1:
        raise ValueError("Unsupported fixture schema")
    return payload

def send(payload):
    print(json.dumps(payload, ensure_ascii=True, separators=(",", ":")), flush=True)

def main():
    args = sys.argv[1:]
    if args == ["snapshot"]:
        send(snapshot())
        return 0
    if len(args) != 1 or args[0] not in {"presets_status", "presets_import", "presets_query", "presets_detail", "presets_edit", "presets_preview", "presets_selftest"}:
        print("Unsupported command. Only allowlisted library commands are available.", file=sys.stderr)
        return 2
    op = args[0]
    try:
        if op == "presets_selftest":
            result = presets.selftest()  # always temporary synthetic data, never real paths
        else:
            source, dest = presets.paths()
            if source.resolve() == dest.resolve() or source.is_file() and dest.is_file() and source.samefile(dest):
                raise presets.LibraryError("The V2 snapshot must not identify the original V1 database.")
            with presets.operation_lock(dest):
                if op == "presets_status":
                    result = presets.status(dest)
                elif op == "presets_import":
                    result = presets.import_index(source, dest)
                else:
                    raw = sys.stdin.buffer.read(131073)
                    if len(raw) > 131072:
                        raise presets.LibraryError("Request is too large.")
                    body = json.loads(raw)
                    if op == "presets_query":
                        result = presets.query(dest, body)
                    elif op == "presets_edit":
                        result = preset_edits.edit(dest, body)
                    elif op == "presets_preview":
                        result = presets.preview_audio(dest, body)
                    elif isinstance(body, dict) and set(body) == {"key"}:
                        result = presets.details(dest, body["key"])
                    else:
                        raise presets.LibraryError("Invalid details request.")
        send({"ok": True, "value": result})
    except (presets.LibraryError, presets.search.QueryError) as e:
        send({"ok": False, "error": str(e)})
    except sqlite3.Error as e:
        send({"ok": False, "error": "The V2 library operation failed. "
              "No source writes were made. " + str(e)})
    except (OSError, ValueError, TypeError) as e:
        send({"ok": False, "error": "Unable to complete the V2 operation: " + str(e)})
    return 0

if __name__ == "__main__":
    sys.exit(main())
