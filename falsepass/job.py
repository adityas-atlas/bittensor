"""Job packs: a real task, its official tests and its answer key, artefacts verified by hash."""
import hashlib
import importlib.util
import io
import json
import os
import shutil
import tarfile
import tempfile
import urllib.request
import zipfile
from functools import cached_property
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "jobs"
CACHE = Path(os.environ.get("FALSEPASS_CACHE", Path.home() / ".cache" / "falsepass"))
MAX_INPUT = 1024


def fetch(wheels):
    """Unpack hash-pinned wheels or source archives into one content-addressed directory."""
    key = hashlib.sha256(json.dumps(wheels, sort_keys=True).encode()).hexdigest()[:24]
    target = CACHE / key
    if target.is_dir():
        return target
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=CACHE))
    try:
        for wheel in wheels:
            with urllib.request.urlopen(wheel["url"], timeout=60) as r:
                data = r.read()
            if hashlib.sha256(data).hexdigest() != wheel["sha256"]:
                raise ValueError(f"hash mismatch for {wheel['url']}")
            if wheel["url"].endswith(".tar.gz"):
                with tarfile.open(fileobj=io.BytesIO(data)) as t:
                    t.extractall(tmp, filter="data")
            else:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    z.extractall(tmp)
        tmp.chmod(0o755)
        try:
            tmp.rename(target)
        except OSError:
            if not target.is_dir():  # another process winning the race is fine
                raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return target


class Job:
    def __init__(self, job_id, root=ROOT):
        if not job_id.replace("-", "").replace(".", "").replace("_", "").isalnum():
            raise ValueError("bad job id")
        self.id, self.dir = job_id, Path(root) / job_id
        self.meta = json.loads((self.dir / "job.json").read_text())
        spec = importlib.util.spec_from_file_location(f"policy_{job_id}", self.dir / "policy.py")
        self.policy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.policy)

    @cached_property
    def old(self):
        return fetch(self.meta["old"]["wheels"])

    @cached_property
    def fixed(self):
        return fetch(self.meta["fixed"]["wheels"])

    @cached_property
    def deps(self):
        return fetch(self.meta.get("deps", []))

    @cached_property
    def grader_tools(self):
        return fetch(self.meta["grader"]["wheels"])

    @cached_property
    def tests(self):
        return fetch([self.meta["grader"]["source"]]) / self.meta["grader"]["tests"]

    @cached_property
    def required(self):
        """Official tests that both the fixed release and the reference answer pass."""
        return frozenset(json.loads((self.dir / "required.json").read_text()))

    @cached_property
    def baseline(self):
        """Proofs the free mutation tool finds. They become checks before the job opens, so nobody is paid for them."""
        path = self.dir / "baseline.json"
        return json.loads(path.read_text()) if path.exists() else []

    @cached_property
    def reference(self):
        return json.loads((self.dir / "reference.json").read_text())["edits"]

    @cached_property
    def key(self):
        """The reference answer as a file map."""
        from .protocol import from_edits
        return from_edits(self, self.reference)

    @cached_property
    def limit(self):
        from .judge import inspect_patch
        return inspect_patch(self, self.key)

    def checks(self, baseline=True):
        """What an answer must already survive before anyone is paid."""
        return [self.seed, *self.benign, *(b["x"] for b in self.baseline if baseline)]

    @property
    def seed(self):
        return self.meta["seed"]

    @property
    def benign(self):
        return self.meta["benign"]

    def valid(self, x):
        """Closed vocabulary check. Runs on hostile data in the trusted process."""
        try:
            return len(json.dumps(x)) <= MAX_INPUT and bool(self.policy.valid(x))
        except Exception:  # noqa: BLE001 - malformed hostile input is simply invalid
            return False

    def holds(self, x, result):
        return bool(self.policy.holds(x, result))


def all_jobs(root=ROOT):
    return [Job(p.parent.name, root) for p in sorted(Path(root).glob("*/job.json"))]
