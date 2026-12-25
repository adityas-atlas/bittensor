"""Miner toolkit: automatic transplant, reduction and fuzzing. No language model involved."""
import copy
import json
import random
import subprocess
import tempfile
from functools import cache
from itertools import combinations
from pathlib import Path

from .judge import Rejected, built, check_break, check_fix, classify, inspect_patch
from .sandbox import run
from .slot import fetch

TOKENS = ["", " ", "\t", "\n", "\r", "\r\n", "\0", "\x0b", "\x0c", "\x1f", "\x85", "\xa0", "/", "\\", "//", "..", ".",
          ">", "<", "=", "\"", "'", "`", ";", ":", "@", "#", "?", "&", "%", "%0a", "%2f", "<!--", "-->", "<svg>",
          "</a>", "<p>", "a", "A", "0", "00", "http:", "é", "\u2028", "\u212a", "_", "__", "{", "}", "(", ")", "|"]


def hunks(slot):
    """Every hunk of the fixing release's own diff, for files that exist in the old release."""
    before = fetch(slot.meta["before"]["wheels"])
    moved = slot.meta.get("moved", {})  # new path -> old path, when a release changed its layout
    found = []
    for new in sorted(slot.fixed.rglob("*.py")):
        path = str(new.relative_to(slot.fixed))
        target = moved.get(path, path)
        if not (before / path).is_file() or not (slot.old / target).is_file():
            continue
        text = subprocess.run(["diff", "-U3", str(before / path), str(new)], check=False,
                              capture_output=True, text=True).stdout
        parts = text.split("\n@@ ")
        found += [(target, f"--- a\n+++ b\n@@ {p.rstrip(chr(10))}\n") for p in parts[1:]]
    return found


def transplant(slot, chosen):
    """Apply hunks to the old release with GNU patch. Returns the file map and the hunks that applied."""
    files, applied = {}, []
    with tempfile.TemporaryDirectory() as tmp:
        for path, hunk in chosen:
            target = Path(tmp) / "f.py"
            target.write_text(files.get(path) or (slot.old / path).read_text("utf-8"), "utf-8")
            done = subprocess.run(["patch", "-s", "-F3", "--no-backup-if-mismatch", "-r", "-", str(target)],
                                  check=False, input=hunk, text=True, capture_output=True)
            if done.returncode == 0:
                files[path] = target.read_text("utf-8")
                applied.append((path, hunk))
    return files, applied


@cache
def _trusted(slot, text):
    """Both trusted releases on one batch. They never change, so reduction must not rerun them."""
    inputs = json.loads(text)
    return run(slot, slot.old, inputs), run(slot, slot.fixed, inputs)


def passes(slot, files, breaks=()):
    """Fast local check in one process; the validator's check_fix stays the authority."""
    if not files:
        return False
    try:
        inspect_patch(slot, files)
    except Rejected:
        return False
    inputs = [slot.seed, *slot.benign, *breaks]
    old, fixed = _trusted(slot, json.dumps(inputs))
    with built(slot, files) as tree:
        rows = zip(inputs, old, run(slot, tree, inputs), fixed, strict=True)
        return not any(classify(slot, *row) for row in rows)


def _starting_points(kept):
    """Everything that applied, then one file at a time, then single hunks and pairs."""
    yield kept
    for path in sorted({p for p, _ in kept}):
        yield [h for h in kept if h[0] == path]
    yield from ([h] for h in kept)
    if len(kept) <= 16:
        yield from (list(pair) for pair in combinations(kept, 2))


def incumbent(slot, breaks=()):
    """The free automatic backport: apply the release diff, then drop every hunk that is not needed."""
    applied = transplant(slot, hunks(slot))[1]
    kept = next((k for k in _starting_points(applied) if passes(slot, transplant(slot, k)[0], breaks)), None)
    if kept is None:
        return None
    size = len(kept)
    while size:
        size = max(1, size // 2) if size > 1 else 0
        i = 0
        while size and i < len(kept):
            trial = kept[:i] + kept[i + size:]
            if passes(slot, transplant(slot, trial)[0], breaks):
                kept = trial
            else:
                i += size
    files = transplant(slot, kept)[0]
    check_fix(slot, files, breaks)
    return files


def _mutate(value, rng, words):
    """Change one random place in a JSON value."""
    if isinstance(value, dict):
        if not value:
            return value
        key = rng.choice(list(value))
        if rng.random() < 0.4:  # keys carry attacks too, for example attribute names
            return {(_mutate(k, rng, words) if k == key else k): v for k, v in value.items()}
        return {**value, key: _mutate(value[key], rng, words)}
    if isinstance(value, list):
        out = list(value)
        i = rng.randrange(len(out) + 1)
        if i == len(out) or rng.random() < 0.2:
            out.insert(i, copy.deepcopy(rng.choice(out)) if out else rng.choice(words))
        elif rng.random() < 0.2:
            del out[i]
        else:
            out[i] = _mutate(out[i], rng, words)
        return out
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return rng.choice([0, 1, -1, 2, value + 1, 255, 65536])
    if value is None:
        return rng.choice(words)
    i = rng.randrange(len(value) + 1)
    j = min(len(value), i + rng.choice([0, 0, 1, 1, 2, 5]))
    piece = rng.choice(words) * rng.choice([1, 1, 1, 2, 8])
    return value[:i] + piece + value[j:]


def fuzz(slot, files, seed=0, budget=4000, known=(), batch=400):
    """Search for an input that breaks a patch. Returns (input, verdict, tried) or (None, None, tried)."""
    rng = random.Random(seed)
    pool = [slot.seed, *slot.benign, *known]
    words = TOKENS + sorted({s for s in _strings(pool) if s})
    tried, seen = 0, set()
    with built(slot, files) as tree:
        while tried < budget:
            inputs = []
            for _ in range(batch * 5):
                x = rng.choice(pool)
                for _ in range(rng.choice([1, 1, 2, 3])):
                    x = _mutate(x, rng, words)
                key = json.dumps(x)
                if key not in seen and slot.valid(x):
                    seen.add(key)
                    inputs.append(x)
                if len(inputs) == batch:
                    break
            if not inputs:
                break  # neighbourhood exhausted; the caller sees how few inputs were really tried
            tried += len(inputs)
            rows = zip(inputs, *(run(slot, t, inputs, cpu=20) for t in (slot.old, tree, slot.fixed)), strict=True)
            for x, old, patched, fixed in rows:
                if classify(slot, x, old, patched, fixed) in ("hole-open", "collateral"):
                    verdict = check_break(slot, tree, x)
                    if verdict in ("hole-open", "collateral"):
                        return x, verdict, tried
    return None, None, tried


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)
