"""Run the free search on a job and pin what it finds as unpaid checks.

    python tools/baseline.py <job id>...
"""
import json
import sys
import time

from falsepass.job import Job
from falsepass.protocol import to_edits
from falsepass.tools import mutants, search

for name in sys.argv[1:]:
    job, began = Job(name), time.time()
    checks = [job.seed, *job.benign]
    found = [{"edits": to_edits(job, files), "x": x, "verdict": verdict} for files, x, verdict in search(job, checks)]
    (job.dir / "baseline.json").write_text(json.dumps(found, indent=1) + "\n")
    print(name, "mutants", sum(1 for _ in mutants(job, job.reference)), "proofs", len(found),
          f"{time.time() - began:.0f}s", flush=True)
