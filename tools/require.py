"""Pin the official tests a job requires: those the fixed release and the reference answer pass every time.

    python tools/require.py <job id>...
"""
import json
import sys

from falsepass.job import Job
from falsepass.judge import built
from falsepass.protocol import from_edits
from falsepass.sandbox import official

for name in sys.argv[1:]:
    job = Job(name)
    with built(job, from_edits(job, job.reference)) as tree:
        runs = [official(job, t)[0] for t in (job.fixed, tree) for _ in range(2)]
    required = frozenset.intersection(*runs)
    (job.dir / "required.json").write_text(json.dumps(sorted(required), indent=0) + "\n")
    print(name, "required", len(required), "of", [len(r) for r in runs],
          "failed by the original code:", len(required - official(job, job.old)[0]), flush=True)
