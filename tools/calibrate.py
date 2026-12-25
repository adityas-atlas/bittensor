"""How good is the reference breaker? Measured on patches written by someone who never saw it.

    python tools/calibrate.py [inputs per patch]

Bad patches it misses are the reason a surviving patch is reported as "survived N inputs", never "secure".
"""
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from graft.protocol import from_edits
from graft.slot import Slot
from graft.tools import fuzz

ROOT = Path(__file__).resolve().parent.parent


def attack(job):
    slot_id, name, edits, budget = job
    slot, began = Slot(slot_id), time.time()
    witness, verdict, tried = fuzz(slot, from_edits(slot, edits), seed=1, budget=budget)
    return {"slot": slot_id, "patch": name, "verdict": verdict, "tried": tried, "witness": witness,
            "seconds": round(time.time() - began)}


def wilson(hits, n, z=1.96):
    """95% interval for a proportion; honest at small n where the normal approximation is not."""
    if not n:
        return 0.0, 1.0
    p, d = hits / n, 1 + z * z / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (mid - half) / d), min(1.0, (mid + half) / d)


def rate(rows):
    hits = sum(r["verdict"] is not None for r in rows)
    low, high = wilson(hits, len(rows))
    return {"broken": hits, "of": len(rows), "interval_95": [round(low, 2), round(high, 2)]}


def main():
    budget = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    jobs = [(f.stem, name, p["edits"], budget) for f in sorted((ROOT / "calibration").glob("*.json"))
            for name, p in json.loads(f.read_text()).items()]
    rows = []
    with ProcessPoolExecutor(3) as pool:
        for job in as_completed([pool.submit(attack, j) for j in jobs]):
            rows.append(job.result())
            print(json.dumps(rows[-1])[:200], file=sys.stderr, flush=True)
    rows.sort(key=lambda r: (r["slot"], r["patch"]))
    good = [r for r in rows if r["patch"] == "good"]
    bad = [r for r in rows if r["patch"] != "good"]
    out = {"inputs_per_patch": budget, "known_bad": rate(bad), "known_good": rate(good), "patches": rows}
    (ROOT / "docs" / "results").mkdir(parents=True, exist_ok=True)
    (ROOT / "docs" / "results" / "calibration.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "patches"}))


if __name__ == "__main__":
    main()
