"""Feasibility gate: can the free automatic backport be built, and does it survive a dumb fuzzer?

python tools/gate.py [budget] writes docs/results/gate.json and prints a table.
"""
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graft.judge import Rejected, built, check_break, check_fix
from graft.slot import Slot, all_slots
from graft.tools import fuzz, hunks, incumbent, transplant


def pin_before(slot):
    """Pin the release right before the fix, whose diff to the fix is what a user would try to apply."""
    if "before" in slot.meta:
        return
    name, fixed = slot.meta["package"], slot.meta["fixed"]["version"]
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json") as r:
        releases = json.load(r)["releases"]

    def key(v):
        return tuple(int(n) for n in v.split("."))

    older = [v for v in releases if re.fullmatch(r"[\d.]+", v) and key(v) < key(fixed)]
    for version in sorted(older, key=key, reverse=True):
        for f in releases[version]:
            if f["filename"].endswith("none-any.whl"):
                slot.meta["before"] = {"version": version,
                                       "wheels": [{"url": f["url"], "sha256": f["digests"]["sha256"]}]}
                (slot.dir / "slot.json").write_text(json.dumps(slot.meta, indent=1) + "\n")
                return
    raise ValueError("no release before the fix")

ROOT = Path(__file__).resolve().parent.parent


def examine(args):
    slot_id, budget = args
    slot, start = Slot(slot_id), time.time()
    pin_before(slot)
    all_hunks = hunks(slot)
    row = {"slot": slot_id, "before": slot.meta["before"]["version"], "hunks": len(all_hunks),
           "applied": len(transplant(slot, all_hunks)[1])}
    files = incumbent(slot)
    if files is None:
        try:
            check_fix(slot, transplant(slot, all_hunks)[0])
            reason = "no reason"
        except Rejected as e:
            reason = str(e)
        return {**row, "incumbent": "cannot be built", "reason": reason, "seconds": round(time.time() - start)}
    x, verdict, tried = fuzz(slot, files, budget=budget)
    by = "fuzzer" if verdict else None
    if not verdict:
        with built(slot, files) as tree:
            for entry in json.loads((ROOT / "calibration" / f"{slot.id}.json").read_text()).values():
                verdict = "witness" in entry and check_break(slot, tree, entry["witness"])
                if verdict:
                    x, by = entry["witness"], "hand-written input"
                    break
    return {**row, "incumbent": verdict or "survived", "broken_by": by, "cost": check_fix(slot, files)["cost"], "tried": tried,
            "witness": x, "seconds": round(time.time() - start)}


if __name__ == "__main__":
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else 4000
    with ProcessPoolExecutor(4) as pool:
        jobs = [pool.submit(examine, (s.id, budget)) for s in all_slots()]
        rows = []
        for job in as_completed(jobs):
            rows.append(job.result())
            print(json.dumps(rows[-1]), file=sys.stderr, flush=True)
    rows.sort(key=lambda r: r["slot"])
    out = ROOT / "docs" / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / "gate.json").write_text(json.dumps(rows, indent=1) + "\n")
    print("| Slot | Hunks applied | Free incumbent | Cost | Inputs tried |\n|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['slot']} | {r['applied']}/{r['hunks']} | {r['incumbent']} | {r.get('cost', '')} | {r.get('tried', '')} |")
