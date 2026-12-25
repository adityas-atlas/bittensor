"""Free search for false passes: break the right answer in one place, then look for an input that shows it.

This is mutation testing (DeMillo, Lipton and Sayward, 1978) used as an attack. Its proofs become checks
before a job opens, so miners are paid only for what it misses.
"""
import ast
import copy
import json
import random
from functools import lru_cache

from .judge import WRONG, Rejected, built, check, classify, inspect_patch, prove
from .protocol import from_edits
from .sandbox import LIMIT, run

TOKENS = ["", " ", "\t", "\n", "\r", "\r\n", "\0", "\x0b", "\x0c", "\x1f", "\x85", "\xa0", "/", "\\", "//", "..", ".",
          ">", "<", "=", "\"", "'", "`", ";", ":", "@", "#", "?", "&", "%", "%0a", "%2f", "<!--", "-->", "<svg>",
          "</a>", "<p>", "a", "A", "0", "00", "http:", "é", "\u2028", "\u212a", "_", "__", "{", "}", "(", ")", "|"]

SWAPS = {ast.Eq: "!=", ast.NotEq: "==", ast.Lt: "<=", ast.LtE: "<", ast.Gt: ">=", ast.GtE: ">",
         ast.In: "not in", ast.NotIn: "in", ast.Is: "is not", ast.IsNot: "is"}


def _replacements(node, text):
    """Smaller or slightly different code for one syntax node. `text` returns a node's source."""
    if isinstance(node, (ast.If, ast.While, ast.IfExp)):
        yield node.test, "True"
        yield node.test, "False"
    if isinstance(node, ast.stmt) and not isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)):
        yield node, "pass"
    if isinstance(node, ast.BoolOp):
        word = " and " if isinstance(node.op, ast.And) else " or "
        for i in range(len(node.values)):
            yield node, "(" + word.join(text(v) for n, v in enumerate(node.values) if n != i) + ")"
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        yield node, text(node.operand)
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        yield node, f"{text(node.left)} {SWAPS[type(node.ops[0])]} {text(node.comparators[0])}"
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute):
            yield node, text(node.func.value)
        given = [text(a) for a in node.args] + [f"{k.arg}={text(k.value)}" if k.arg else f"**{text(k.value)}"
                                                for k in node.keywords]
        for i in range(len(given)):
            yield node, f"{text(node.func)}({', '.join(given[:i] + given[i + 1:])})"
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (str, bytes)):
            for i in range(len(node.value)):
                yield node, repr(node.value[:i] + node.value[i + 1:])
        elif type(node.value) is int:
            yield node, str(node.value + 1)
            yield node, str(node.value - 1)
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        for i in range(len(node.elts)):
            left = [text(e) for n, e in enumerate(node.elts) if n != i]
            inner = ", ".join(left)
            yield node, {ast.List: f"[{inner}]", ast.Set: f"{{{inner}}}" if left else "set()",
                         ast.Tuple: f"({inner}{',' if left else ''})"}[type(node)]


def mutants(job, edits):
    """Every one-place change inside the lines an answer wrote, as file maps."""
    files = from_edits(job, edits)
    seen = set()
    for path, source in files.items():
        written, shift = set(), 0
        for start, removed, added in edits[path]:
            written |= set(range(start + shift + 1, start + shift + len(added) + 1))
            shift += len(added) - removed
        lines = source.encode().splitlines(True)
        offsets = [0]
        for line in lines:
            offsets.append(offsets[-1] + len(line))
        raw = source.encode()

        def span(node, offsets=offsets):
            return offsets[node.lineno - 1] + node.col_offset, offsets[node.end_lineno - 1] + node.end_col_offset

        def text(node, raw=raw, span=span):
            a, b = span(node)
            return raw[a:b].decode()

        for node in ast.walk(ast.parse(source)):
            if getattr(node, "lineno", None) not in written:
                continue
            for target, new in _replacements(node, text):
                a, b = span(target)
                changed = (raw[:a] + new.encode() + raw[b:]).decode()
                if changed not in seen:
                    seen.add(changed)
                    yield files | {path: changed}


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


@lru_cache(maxsize=16)
def _inputs(job, seed, budget, batch):
    """Valid inputs near the known ones, with what both trusted releases say. The same for every answer tried."""
    rng = random.Random(seed)
    pool = [job.seed, *job.benign]
    words = TOKENS + sorted({s for s in _strings(pool) if s})
    seen, batches = set(), []
    for _ in range(max(1, budget // batch)):
        inputs = []
        for _ in range(batch * 5):
            x = rng.choice(pool)
            for _ in range(rng.choice([1, 1, 2, 3])):
                x = _mutate(x, rng, words)
            key = json.dumps(x)
            if key not in seen and job.valid(x):
                seen.add(key)
                inputs.append(x)
            if len(inputs) == batch:
                break
        if inputs:
            batches.append((inputs, run(job, job.old, inputs, cpu=20), run(job, job.fixed, inputs, cpu=20)))
    return batches


def fuzz(job, files, seed=0, budget=400, batch=400):
    """Search for an input that shows an answer is wrong, or return None."""
    with built(job, files) as tree:
        for inputs, old, fixed in _inputs(job, seed, budget, batch):
            for x, o, a, f in zip(inputs, old, run(job, tree, inputs, cpu=20), fixed, strict=True):
                if classify(job, x, o, a, f) in WRONG and check(job, tree, x) in WRONG:
                    return x
    return None


def survives(job, files, checks):
    """Fast check in one process; the validator's one process per input stays the authority."""
    old, fixed = _known(job, json.dumps(checks))
    with built(job, files) as tree:
        answers = run(job, tree, checks, cpu=20)
    return LIMIT not in answers and not any(
        classify(job, *row) for row in zip(checks, old, answers, fixed, strict=True))


@lru_cache(maxsize=64)
def _known(job, text):
    checks = json.loads(text)
    return run(job, job.old, checks, cpu=20), run(job, job.fixed, checks, cpu=20)


def search(job, checks, seed=0, budget=400, answers=None):
    """Yield (files, input, verdict) for every new proof found. Each proof becomes a check for the next."""
    checks = list(checks)
    for files in mutants(job, job.reference) if answers is None else answers:
        try:
            inspect_patch(job, files, job.limit)
            if not survives(job, files, checks):
                continue
            x = fuzz(job, files, seed, budget)
            if x is None:
                continue
            verdict = prove(job, files, x, checks)
        except Rejected:
            continue
        checks.append(x)
        yield files, x, verdict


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
