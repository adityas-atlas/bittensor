"""Slot packs: one advisory, one pinned version, artefacts verified by hash."""
import hashlib
import importlib.util
import json
import os
import shutil
import tempfile
import urllib.request
import zipfile
from functools import cached_property
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "slots"
CACHE = Path(os.environ.get("GRAFT_CACHE", Path.home() / ".cache" / "graft"))
MAX_INPUT = 1024


def fetch(wheels):
    """Unpack hash-pinned wheels into one content-addressed directory."""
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
            archive = tmp / "w.zip"
            archive.write_bytes(data)
            with zipfile.ZipFile(archive) as z:
                z.extractall(tmp)
            archive.unlink()
        tmp.chmod(0o755)
        try:
            tmp.rename(target)
        except OSError:
            if not target.is_dir():  # another process winning the race is fine
                raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return target


class Slot:
    def __init__(self, slot_id, root=ROOT):
        if not slot_id.replace("-", "").replace(".", "").replace("_", "").isalnum():
            raise ValueError("bad slot id")
        self.id, self.dir = slot_id, Path(root) / slot_id
        self.meta = json.loads((self.dir / "slot.json").read_text())
        spec = importlib.util.spec_from_file_location(f"policy_{slot_id}", self.dir / "policy.py")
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


def all_slots(root=ROOT):
    return [Slot(p.parent.name, root) for p in sorted(Path(root).glob("*/slot.json"))]
