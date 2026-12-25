"""Reference miners. Each looks at public state and returns a claim to submit, or None."""
import json
import zlib
from pathlib import Path

from .protocol import from_edits, to_edits
from .tools import search


def _claim(job, files, x):
    return {"j": job.id, "e": to_edits(job, files), "x": x}


def prepared(paths):
    """Submit claims found elsewhere, for example by a person or a model, once no open check covers them."""
    offers = [json.loads(Path(p).read_text()) for p in paths]

    def decide(state, number, hotkey):
        return _first(state, number, lambda job: [(from_edits(job, o["edits"]), o["x"])
                                                  for o in offers if o["job"] == job.id])
    return decide


def _first(state, number, offers):
    from .judge import Rejected, prove
    for job_id in state.open(number):
        job = state.jobs[job_id]
        for files, x in offers(job):
            try:
                prove(job, files, x, state.checks(job_id))
            except Rejected:
                continue
            return _claim(job, files, x)
    return None


def mutator(budget=400):
    """The free search with a fresh seed each round. The baseline already holds what seed 0 finds."""
    def decide(state, number, hotkey):
        seed = zlib.crc32(f"{hotkey}{number}".encode())
        for job_id in state.open(number):
            job = state.jobs[job_id]
            for files, x, _ in search(job, state.checks(job_id), seed, budget):
                return _claim(job, files, x)
        return None
    return decide
