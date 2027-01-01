"""Device-addressed preset inventory. Read-only projection, never opens MIDI.

V1 snapshot slot_state is historical. Verified local Take 5 captures and
completed restore readbacks supersede older observations per address, not hash.
Unknown locations remain unknown; repeated init programs retain every address.
"""
from datetime import datetime
import json
import math
import re
import time

import preset_library as lib
import take5_backup as backup
import take5_preview as t5

# Device layout is separate from the transport implementation.
LAYOUTS = {
    "take5": {"label": "Sequential Take 5", "count": 32, "programs": 16, "factory": set(range(17, 33)),
              "read": True, "restore": True, "fixedFactory": True, "init": {"basic program"}},
    "sub37": {"label": "Moog Subsequent 37", "count": 16, "programs": 16, "factory": set(range(1, 10)),
              "read": False, "restore": False, "fixedFactory": False, "init": {"init preset"}},
}
MAX_OBSERVATIONS = 512 * 1024


def sidecar(dest):
    return dest.parent / "take5-bank-readback.json"


def _valid_time(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def _valid_row(row, layout):
    return (isinstance(row, dict) and type(row.get("bank")) is int and 1 <= row["bank"] <= layout["count"]
            and type(row.get("slot")) is int and 1 <= row["slot"] <= layout["programs"]
            and isinstance(row.get("name"), str) and len(row["name"]) <= 250
            and isinstance(row.get("hash"), str) and 0 < len(row["hash"]) <= 128
            and _valid_time(row.get("at")))


def _read_observations(dest):
    path = sidecar(dest)
    if not path.exists():
        return []
    if path.is_symlink() or path.stat().st_size > MAX_OBSERVATIONS:
        raise ValueError("Invalid bank readback record")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("rows"), list) or len(data["rows"]) > 512:
        raise ValueError("Invalid bank readback record")
    if any(not _valid_row(r, LAYOUTS["take5"]) for r in data["rows"]):
        raise ValueError("Invalid bank readback row")
    return data["rows"]


def record_restore(dest, records):
    """Persist metadata from successful, independently verified restore readback.

    Do not write another preset archive, the V1 index, or any device data.
    This happens after the existing verified restore transaction completes.
    """
    try:
        old = _read_observations(dest)
    except (ValueError, OSError):
        # Do not replace an unreadable record; a new explicit read can refresh
        # the affected slots without touching it.
        raise lib.LibraryError("The local bank readback record is unreadable. Read the restored slots to refresh their display.")
    rows = {(r["bank"], r["slot"]): r for r in old}
    stamp = time.time()
    for (bank, slot), data in records.items():
        r = backup.row(data, bank, slot)
        rows[bank, slot] = {"bank": bank, "slot": slot, "name": r["name"], "hash": r["hash"], "at": stamp}
    t5.atomic_json(sidecar(dest), {"schema": 1, "rows": list(rows.values())})


def _factory_banks(con, synth, layout):
    if layout["fixedFactory"] or con is None:
        return layout["factory"]
    # Respect V1's configurable organizational bank grouping. All Sub 37
    # locations are editable on the hardware; none are enabled for writes in V2.
    v = con.execute("SELECT value FROM setting WHERE key=?", ("factory_banks_" + synth,)).fetchone()
    if not v:
        return layout["factory"]
    value = v[0]
    if not isinstance(value, str) or len(value) > 200:
        return layout["factory"]
    result = set()
    for token in re.split(r"[,;\s]+", value.strip()):
        if not token:
            continue
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", token)
        if not m:
            return layout["factory"]
        lo, hi = int(m[1]), int(m[2] or m[1])
        if not 1 <= lo <= hi <= layout["count"]:
            return layout["factory"]
        result.update(range(lo, hi + 1))
    return result


def inventory(dest, request):
    if not isinstance(request, dict) or set(request) != {"synth"} or request.get("synth") not in LAYOUTS:
        raise lib.LibraryError("Choose a supported bank-based instrument.")
    synth = request["synth"]
    layout = LAYOUTS[synth]
    known, library, warnings = {}, {}, []
    factory = layout["factory"]
    library_loaded = dest.is_file()

    def put(row, source):
        if _valid_row(row, layout):
            address = (row["bank"], row["slot"])
            old = known.get(address)
            if old is None or row["at"] >= old["at"]:
                known[address] = {**row, "source": source}

    if library_loaded:
        with lib.read_snapshot(dest) as con:
            factory = _factory_banks(con, synth, layout)
            library = {r["hash"]: bool(r["blank"]) for r in con.execute(
                "SELECT hash,blank FROM patch WHERE synth=? AND kind='sound'", (synth,))}
            for r in con.execute(
                "SELECT s.bank,s.slot,s.hash,s.read_at,COALESCE(NULLIF(s.name,''),p.name,'Unnamed preset') AS name "
                "FROM slot_state s LEFT JOIN patch p ON p.hash=s.hash AND p.synth=s.synth WHERE s.synth=?", (synth,)):
                put({"bank": r["bank"], "slot": r["slot"], "name": r["name"], "hash": r["hash"],
                     "at": r["read_at"]}, "V1 slot record")

    if synth == "take5":
        # Existing local backups are immutable, verified captures, including
        # pre-restore rollback files. Never label a historical capture as live.
        # Bound work; the most recent local archives win for each address.
        paths = sorted(backup.archive_candidates(backup.folder(dest)), key=lambda p: p.name.split("-")[2], reverse=True)
        for path in reversed(paths[:200]):
            try:
                m = backup.verify_archive(path)
                at = datetime.fromisoformat(m["capturedAt"]).timestamp()
                for r in m["rows"]:
                    put({"bank": r["bank"], "slot": r["slot"], "name": r["name"], "hash": r["hash"], "at": at}, "Verified backup")
            except (lib.LibraryError, OSError, ValueError, OverflowError):
                if "Some local backup captures could not be verified." not in warnings:
                    warnings.append("Some local backup captures could not be verified.")
        if len(paths) > 200:
            warnings.append("Showing the newest 200 verified local captures and the V1 slot record.")
        try:
            for r in _read_observations(dest):
                put(r, "Verified restore readback")
        except (OSError, ValueError):
            warnings.append("Local restore readback history is unreadable. Read the affected slots again.")
        if (t5.location(dest) / "take5-slot-recovery.json").exists():
            warnings.append("Stored-preset recovery is pending. Slot names show historical observations, not current hardware.")

    banks = [{"number": b, "label": ("U" + str(b) if b <= 16 else "F" + str(b-16)) if synth == "take5" else str(b),
              "group": "factory" if b in factory else "user",
              "writeProtected": layout["fixedFactory"] and b in factory, "programs": layout["programs"]}
             for b in range(1, layout["count"] + 1)]
    rows = []
    for (bank, slot), r in sorted(known.items()):
        key = r["hash"] if r["hash"] in library else None
        rows.append({"bank": bank, "slot": slot, "name": r["name"], "key": key,
                     "init": r["name"].strip().casefold() in layout["init"] or (key is not None and library[key]),
                     "inLibrary": key is not None if library_loaded else None,
                     "at": r["at"], "source": r["source"]})
    return {"synth": synth, "label": layout["label"], "banks": banks, "rows": rows,
            "canRead": layout["read"], "canRestore": layout["restore"],
            "warnings": warnings, "libraryLoaded": library_loaded}
