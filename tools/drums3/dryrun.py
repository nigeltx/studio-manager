"""DRUMS-3 dry run: plan every kit, trial-write each one to a scratch folder (so the proof runs), write nothing
to the card. Usage:

    python dryrun.py <kit list json> <staged root> <scratch dir> <report json> [sample-types.json]

The kit list is a JSON array of card paths (F:\\Expansions\\...); <staged root> is where those files were
copied, with the drive letter dropped. Classification uses Nigel's own sample-type list when it is given,
which is what Studio Manager itself classifies with.
"""
from __future__ import annotations

import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import drums3                                       # noqa: E402
from sm.kits.library import mpcnorm                 # noqa: E402
from sm.samples.library import typereg              # noqa: E402


def run(paths, staged, scratch, types_path=""):
    table = typereg.read(types_path) if types_path else None
    typereg.apply(table)
    rows = []
    for dp in paths:
        rel = dp.split(":", 1)[1].lstrip("\\/").replace("\\", "/")
        f = os.path.join(staged, rel)
        r = {"path": dp, "pack": rel.split("/")[1], "name": os.path.basename(f)}
        try:
            p = drums3.MovePlan(f)
        except Exception as e:                       # a crash is a finding, not the end of the run
            r["problem"] = f"crash: {e!r}"
            rows.append(r)
            continue
        if not p.ok:
            r["problem"] = p.problem
            rows.append(r)
            continue
        try:
            p.write(os.path.join(scratch, rel))
        except Exception as e:
            r["problem"] = f"proof failed: {e}"
            rows.append(r)
            continue
        r.update(xml=p.is_xml, voices=[v for v in drums3.VOICES if v in p.by_voice],
                 a=sum(v in p.by_voice for v in drums3.VOICES), b=len(p.second), left=len(p.leftover),
                 bank_c=sum(1 for a in p.leftover_at if a >= 32), stop=len(p.stop_pads),
                 rs="RS taken as the rimshot" in p.why, report=p.report())
        rows.append(r)
    return rows


def summary(rows) -> list[str]:
    ok = [r for r in rows if "problem" not in r]
    bad = [r for r in rows if "problem" in r]
    out = [f"{len(rows)} kits: {len(ok)} convert and pass the proof, {len(bad)} refused", ""]
    by = collections.defaultdict(list)
    for r in ok:
        by[r["pack"]].append(r)
    out.append(f"{'pack':34} kits  avg A  min A  stop pads  into bank C")
    for k, v in sorted(by.items()):
        out.append(f"{k:34} {len(v):4} {sum(r['a'] for r in v) / len(v):6.1f} {min(r['a'] for r in v):6} "
                   f"{sum(r['stop'] for r in v):10} {sum(r['bank_c'] for r in v):12}")
    if bad:
        out += ["", "Refused:"] + [f"  {r['pack']} | {r['name']} | {r['problem']}" for r in bad]
    return out


if __name__ == "__main__":
    kits, staged, scratch, report = sys.argv[1:5]
    types = sys.argv[5] if len(sys.argv) > 5 else ""
    rows = run(json.load(open(kits)), staged, scratch, types)
    json.dump(rows, open(report, "w"), indent=1)
    print("\n".join(summary(rows)))
