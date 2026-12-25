"""What miners say on chain, and how a round of statements becomes verdicts.

A submission is hashed in the first half of a round and published in the second half, in 512 byte
channel commitments. No miner runs a server and no validator fetches a miner's URL.
"""
import base64
import difflib
import hashlib
import json
import zlib
from collections import Counter
from dataclasses import dataclass, field

from . import ledger
from .judge import OfficialReject, Rejected, prove

CHUNK = 500
CHUNKS = 8
MAX_PLAIN = 64 * 1024
MAX_CLAIMS = 16  # runs of one job's official suite per round, earliest commitments first


def encode(payload):
    raw = zlib.compress(json.dumps(payload, separators=(",", ":")).encode(), 9)
    text = base64.b85encode(raw).decode()
    parts = [text[i:i + CHUNK] for i in range(0, len(text), CHUNK)]
    if len(parts) > CHUNKS:
        raise ValueError(f"submission needs {len(text)} characters, limit is {CHUNK * CHUNKS}")
    return parts


def decode(parts):
    """Hostile input: bounded decompression, any failure is a ValueError."""
    try:
        d = zlib.decompressobj()
        raw = d.decompress(base64.b85decode("".join(parts)), MAX_PLAIN)
        if not d.eof:
            raise ValueError("too large or truncated")
        payload = json.loads(raw)
    except (zlib.error, UnicodeDecodeError, RecursionError) as e:
        raise ValueError("undecodable") from e
    if not isinstance(payload, dict):
        raise ValueError("not an object")  # noqa: TRY004 - callers catch one hostile-input type
    return payload


def commitment(hotkey, parts):
    """Bound to the hotkey, so a copied commitment cannot be opened by the copier."""
    return hashlib.sha256((hotkey + "\n" + "".join(parts)).encode()).hexdigest()


def to_edits(job, files):
    """Compact form of a patch: per file, [start, removed, added lines]."""
    out = {}
    for path, text in files.items():
        old, new = (job.old / path).read_text("utf-8").splitlines(True), text.splitlines(True)
        ops = difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
        out[path] = [[i1, i2 - i1, new[j1:j2]] for tag, i1, i2, j1, j2 in ops if tag != "equal"]
    return out


def from_edits(job, edits):
    known = {str(p.relative_to(job.old)) for p in job.old.rglob("*.py")}
    files = {}
    if not isinstance(edits, dict):
        raise Rejected("edits must be an object")
    for path, changes in edits.items():
        if path not in known:
            raise Rejected("only existing .py files may change")
        lines, floor = (job.old / path).read_text("utf-8").splitlines(True), 0
        out = []
        try:
            for start, removed, added in changes:
                if type(start) is not int or type(removed) is not int or removed < 0 \
                        or not floor <= start <= start + removed <= len(lines):
                    raise Rejected("edits must be ordered and in range")
                out += lines[floor:start] + [str(a) for a in added]
                floor = start + removed
        except (TypeError, ValueError) as e:
            raise Rejected("malformed edit") from e
        files[path] = "".join(out + lines[floor:])
    return files


@dataclass(frozen=True)
class Submission:
    """One opened commitment, exactly as every validator reads it from chain."""
    round: int
    hotkey: str
    order: int
    parts: tuple

    @property
    def id(self):
        return commitment(self.hotkey, self.parts)[:16]


@dataclass
class State:
    """Everything is derived by replaying submissions, so two honest validators cannot disagree."""
    jobs: dict  # id -> Job
    terms: list  # ledger.Term
    proofs: list = field(default_factory=list)
    found: dict = field(default_factory=dict)  # job id -> [{"edits", "x", "verdict", "hotkey", "round"}]
    notes: list = field(default_factory=list)  # public reasons, one per submission
    strikes: Counter = field(default_factory=Counter)  # hotkey -> claims the official tests refused

    def play(self, number, submissions):
        """Judge one round in commitment order. Each proof is a check for every later claim, in this round too.

        Anyone can run the official tests at home, so a refusal there is careless or hostile. Such hotkeys
        go last from then on, and cannot keep using up the limited official runs before honest miners.
        """
        judged = Counter()
        for s in sorted(submissions, key=lambda s: (self.strikes[s.hotkey], s.order, s.hotkey)):
            try:
                job_id, verdict = self._claim(s, decode(s.parts), judged)
                self._note(s, "proven", f"{verdict} in {job_id}")
            except (Rejected, ValueError) as e:
                self._note(s, "refused", str(e))

    def checks(self, job_id):
        term = next(t for t in self.terms if t.id == job_id)
        return [*self.jobs[job_id].checks(term.free_checks), *(f["x"] for f in self.found.get(job_id, []))]

    def weights(self, number):
        return ledger.settle(self.terms, self.proofs, number)

    def open(self, number):
        return [t.id for t in self.terms if t.opened <= number < t.opened + t.rounds
                and len(self.found.get(t.id, [])) < ledger.MAX_PROOFS]

    def _note(self, s, outcome, detail):
        self.notes.append({"round": s.round, "hotkey": s.hotkey, "id": s.id, "outcome": outcome, "detail": detail})

    def _claim(self, s, payload, judged):
        job_id, x = payload.get("j"), payload.get("x")
        if job_id not in self.open(s.round):
            raise Rejected("job is not open")
        if judged[job_id] >= MAX_CLAIMS:
            raise Rejected("this job already has its maximum of official runs this round")
        job = self.jobs[job_id]
        try:
            verdict = prove(job, from_edits(job, payload.get("e")), x, self.checks(job_id))
        except OfficialReject:
            judged[job_id] += 1
            self.strikes[s.hotkey] += 1
            raise
        judged[job_id] += 1
        self.proofs.append(ledger.Proof(s.id, job_id, s.hotkey, s.round))
        self.found.setdefault(job_id, []).append(
            {"edits": payload["e"], "x": x, "verdict": verdict, "hotkey": s.hotkey, "round": s.round})
        return job_id, verdict
