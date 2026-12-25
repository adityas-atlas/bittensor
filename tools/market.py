"""Play recorded claims through the real protocol, one claim per miner and round, and see who gets paid.

    python tools/market.py docs/results/model-claims.json docs/results/market.json
"""
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from falsepass.job import Job
from falsepass.ledger import Term
from falsepass.protocol import State, Submission, encode

claims = json.loads(Path(sys.argv[1]).read_text())


def play(job_id):
    queues = {}
    for c in claims:
        if c["job"] == job_id:
            queues.setdefault(c["miner"], []).append(c)
    state = State({job_id: Job(job_id)}, [Term(job_id, 0, 99, 1)])
    for number in range(max(map(len, queues.values()), default=0)):
        state.play(number, [Submission(number, m, 0, tuple(encode({"j": job_id, "e": q[number]["edits"], "x": q[number]["x"]})))
                            for m, q in queues.items() if number < len(q)])
    return Counter(n["hotkey"] for n in state.notes if n["outcome"] == "proven")


jobs = sorted({c["job"] for c in claims})
with ThreadPoolExecutor(4) as pool:
    rows = dict(zip(jobs, pool.map(play, jobs), strict=True))
result = {"claims": Counter(c["miner"] for c in claims), "paid_in_open_market": sum(rows.values(), Counter()),
          "distinct_per_job": {j: sum(r.values()) for j, r in rows.items()},
          "free_search_per_job": {j: len(Job(j).baseline) for j in jobs}, "distinct": sum(sum(r.values()) for r in rows.values())}
Path(sys.argv[2]).write_text(json.dumps(result, indent=1) + "\n")
print(json.dumps(result, indent=1))
