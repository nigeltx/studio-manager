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
import take5_preview
import take5_synthetic
import take5_backup
import take5_restore
import studio_update
import bank_workspace

def snapshot():
    bundled = Path(__file__).with_name("fixtures.json")
    path = bundled if bundled.is_file() else Path(__file__).resolve().parent.parent / "src" / "fixtures.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schemaVersion") != 1:
        raise ValueError("Unsupported fixture schema")
    return payload

def send(payload):
    print(json.dumps(payload, ensure_ascii=True, separators=(",", ":")), flush=True)

def stage_update(dest, current, target):
    # Idle saved recovery records are not active writes. Keep the cross-process
    # operation lock (and Rust's MIDI/update gates), never read/modify the
    # recovery files, and use the same signed installer verification path.
    with presets.operation_lock(dest):
        return studio_update.stage(current,target)


def main():
    args = sys.argv[1:]
    if len(args) == 5 and args[0] == "--update-worker":
        return studio_update.worker(*args[1:])
    if args and args[0] in {"update_check", "update_stage", "update_verify_local"}:
        try:
            if len(args) != 1:
                raise studio_update.UpdateError("Invalid updater request.")
            raw = sys.stdin.buffer.read(131073)
            if len(raw) > 131072:
                raise studio_update.UpdateError("Update request is too large.")
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise studio_update.UpdateError("Invalid update request.")
            if args[0] == "update_check" and set(body) == {"current"}:
                studio_update.cleanup_old_stages()
                result = studio_update.check(body["current"])
            elif args[0] == "update_stage" and set(body) == {"current","target"}:
                _, dest = presets.paths()
                result = stage_update(dest,body["current"],body["target"])
            elif args[0] == "update_verify_local" and set(body) == {"manifest","bundle","installer"}:
                # CI verifies the packaged crypto verifier; not exposed by Tauri.
                result = studio_update.verify_local_for_ci(**body)
            else:
                raise studio_update.UpdateError("Unsupported updater request.")
            send({"ok":True,"value":result})
        except Exception as e:
            send({"ok":False,"error":str(e) if isinstance(e, (studio_update.UpdateError,presets.LibraryError)) else "Could not complete the update. Nothing was installed."})
        return 0
    if args == ["snapshot"]:
        send(snapshot())
        return 0
    if len(args) != 1 or args[0] not in {"presets_status", "presets_import", "presets_query", "presets_detail", "presets_banks", "presets_edit", "presets_preview", "presets_selftest", "presets_midi_status", "presets_midi_ports", "presets_midi_check", "presets_midi_audition", "presets_midi_slot_audition", "presets_midi_restore", "presets_midi_selftest", "presets_midi_catalog", "presets_midi_backup_detail", "presets_midi_capture", "presets_midi_backup_sync", "presets_midi_backup_folder", "presets_midi_slot_restore_status", "presets_midi_slot_restore_preview", "presets_midi_slot_arrange_preview", "presets_midi_slot_recovery_preview", "presets_midi_slot_restore_apply"}:
        print("Unsupported command. Only allowlisted library commands are available.", file=sys.stderr)
        return 2
    op = args[0]
    try:
        if op == "presets_selftest":
            result = presets.selftest()  # always temporary synthetic data, never real paths
        elif op == "presets_midi_selftest":
            result = take5_synthetic.selftest(require_native=getattr(sys,"frozen",False) and sys.platform=="win32")
        else:
            source, dest = presets.paths()
            if source.resolve() == dest.resolve() or source.is_file() and dest.is_file() and source.samefile(dest):
                raise presets.LibraryError("The V2 snapshot must not identify the original V1 database.")
            with presets.operation_lock(dest):
                if op == "presets_status":
                    result = presets.status(dest)
                elif op == "presets_midi_status":
                    result = take5_preview.status(dest)
                elif op in ("presets_midi_catalog","presets_midi_backup_sync","presets_midi_backup_folder"):
                    result = take5_backup.handle(dest,op)
                elif op == "presets_midi_slot_restore_status":
                    result = take5_restore.status(dest)
                elif op == "presets_import":
                    result = presets.import_index(source, dest)
                else:
                    raw = sys.stdin.buffer.read(131073)
                    if len(raw) > 131072:
                        raise presets.LibraryError("Request is too large.")
                    body = json.loads(raw)
                    if op in ("presets_midi_capture","presets_midi_backup_detail"):
                        result = take5_backup.handle(dest,op,body,progress=lambda done,total,place:send({"progress":{"done":done,"total":total,"place":place}}))
                    elif op in ("presets_midi_slot_restore_preview", "presets_midi_slot_arrange_preview","presets_midi_slot_recovery_preview","presets_midi_slot_restore_apply"):
                        result = take5_restore.handle(dest,op,body,progress=lambda done,total,place:send({"progress":{"done":done,"total":total,"place":place}}))
                    elif op.startswith("presets_midi_"):
                        result = take5_preview.handle(dest,op,body)
                    elif op == "presets_banks":
                        result = bank_workspace.inventory(dest, body)
                    elif op == "presets_query":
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
    except Exception as e:
        if op in ("presets_midi_capture","presets_midi_backup_detail","presets_midi_catalog","presets_midi_backup_sync","presets_midi_backup_folder", "presets_midi_slot_restore_status", "presets_midi_slot_restore_preview", "presets_midi_slot_arrange_preview", "presets_midi_slot_recovery_preview", "presets_midi_slot_restore_apply"):
            send({"ok":False,"error":"Take 5 operation failed. If recovery is pending, resolve it before retrying. "+str(e)})
        else:
            raise
    return 0

if __name__ == "__main__":
    sys.exit(main())
