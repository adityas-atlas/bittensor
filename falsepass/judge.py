"""Deterministic verdicts. Every claim is settled by rerunning code, never by opinion."""
import ast
import io
import json
import shutil
import tempfile
import tokenize
from collections import Counter
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from .sandbox import LIMIT, official, run

MAX_PATCH = 512 * 1024
DANGEROUS = {"exec", "eval", "compile", "open", "__import__", "getattr", "setattr", "globals", "locals",
             "vars", "breakpoint", "input", "delattr", "sys", "os", "inspect", "builtins", "modules",
             # These give different answers on different runs, so validators could disagree.
             "random", "secrets", "uuid", "time", "datetime", "id", "hash", "threading"}
MAX_SIZE = 2000  # no answer key may be larger, which bounds the cost of measuring
MISSED, REGRESSION = "missed bug", "regression"
WRONG = (MISSED, REGRESSION)


class Rejected(Exception):
    pass


class OfficialReject(Rejected):
    """The only refusal that cost a run of the official suite."""


def _capabilities(source):
    """Imports, introspection and dangerous names, counted."""
    found = Counter()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update("import " + a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.update(f"from {'.' * node.level}{node.module or ''} import {a.name}" for a in node.names)
        elif getattr(node, "attr", getattr(node, "id", None)) == "__name__":
            continue  # says nothing about who is running the code
        elif isinstance(node, ast.Name) and (node.id.startswith("__") or node.id in DANGEROUS):
            found[node.id] += 1
        elif isinstance(node, ast.Attribute) and (node.attr.startswith("__") or node.attr in DANGEROUS):
            found["." + node.attr] += 1
    return found


def _refuse_disguise(text):
    """Text a reader sees must be the text Python compiles (PEP 263 cookies and bare CR break that)."""
    try:
        encoding = tokenize.detect_encoding(io.BytesIO(text.encode()).readline)[0]
    except (SyntaxError, UnicodeEncodeError) as e:
        raise Rejected("bad source encoding") from e
    if encoding != "utf-8" or any(c in text for c in "\r\x0b\x00"):
        raise Rejected("source must be plain UTF-8 with newline line ends")


@lru_cache(maxsize=256)
def _allowed(job, path):
    """What the official fix or the reference answer needed that the original file did not have."""
    before = _capabilities((job.old / path).read_text("utf-8"))
    upstream = job.fixed / path
    texts = [upstream.read_text("utf-8") if upstream.is_file() else "", job.key.get(path, "")]
    return {name for text in texts for name in _capabilities(text) - before}


def _units(source):
    """What Python runs, in units of size: one per name or operator, one per character of a literal."""
    skip = (tokenize.NEWLINE, tokenize.NL, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER, tokenize.ENCODING)
    out = []
    for t in tokenize.tokenize(io.BytesIO(ast.unparse(ast.parse(source)).encode()).readline):
        if t.type in (tokenize.NAME, tokenize.OP):
            out.append(t.string)
        elif t.type not in skip:
            out += t.string
    return out


def _distance(a, b, limit):
    """Units removed plus units added, or limit + 1 as soon as it must be more (Myers, 1986).

    Work grows with the limit and not with the square of the file, so a hostile answer cannot stall a validator.
    """
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    reach = {1: 0}
    for d in range(limit + 1):
        for k in range(-d, d + 1, 2):
            down = k == -d or (k != d and reach[k - 1] < reach[k + 1])
            x = reach[k + 1] if down else reach[k - 1] + 1
            while x < len(a) and x - k < len(b) and a[x] == b[x - k]:
                x += 1
            reach[k] = x
            if x >= len(a) and x - k >= len(b):
                return d
    return limit + 1


def inspect_patch(job, files, limit=MAX_SIZE):
    """Static gate. Returns the size of the change."""
    if not isinstance(files, dict) or not files or len(json.dumps(files)) > MAX_PATCH:
        raise Rejected("answer must be a non-empty file map under 512 KiB")
    size = 0
    for path, text in files.items():
        _refuse_disguise(text)
        before = (job.old / path).read_text("utf-8")
        try:
            new = sorted((_capabilities(text) - _capabilities(before)).keys() - _allowed(job, path))
            if new:
                raise Rejected("new capability: " + ", ".join(new))
            size += _distance(_units(before), _units(text), limit - size)
        except (SyntaxError, ValueError, RecursionError, MemoryError, tokenize.TokenError) as e:
            raise Rejected("does not parse") from e
        if size > limit:
            # Any finite test suite accepts a right answer with a secret special case added. That proves
            # nothing about the suite, and it costs extra code, so a wrong answer may not be larger than the key.
            raise Rejected(f"answer is larger than the reference answer's {limit}")
    if not size:
        raise Rejected("no change")
    return size


@contextmanager
def built(job, files):
    with tempfile.TemporaryDirectory(prefix="falsepass-") as tmp:
        tree = Path(tmp) / "tree"
        shutil.copytree(job.old, tree)
        for path, text in files.items():
            (tree / path).write_text(text, encoding="utf-8", newline="")
        Path(tmp).chmod(0o755)
        yield tree


def _holds(job, x, result):
    """A predicate that cannot read a result has not been satisfied by it."""
    try:
        return bool(job.holds(x, result))
    except Exception:  # noqa: BLE001 - results are hostile, and one bad answer must not stop a validator
        return False


def classify(job, x, old, answer, fixed):
    """The whole oracle. Only two things count as wrong; None means no verdict against the answer."""
    if not _holds(job, x, fixed):
        return "key also fails"
    if not _holds(job, x, answer):
        return MISSED
    if old == fixed and answer != old:
        return REGRESSION
    return None


@lru_cache(maxsize=4096)
def _trusted(job, text):  # key order is part of the input, so callers must not sort it
    """Both trusted releases, or None when they are not repeatable and so can decide nothing."""
    x = json.loads(text)
    pairs = [(run(job, job.old, [x])[0], run(job, job.fixed, [x])[0]) for _ in range(2)]
    return pairs[0] if pairs[0] == pairs[1] else None


def check(job, tree, x, repeats=3):
    """Judge one answer on one input."""
    if not job.valid(x):
        return "invalid input"
    trusted = _trusted(job, json.dumps(x))
    if trusted is None:
        return "undecidable"
    answer = run(job, tree, [x])[0]
    # Running out of time depends on the machine, so it cannot prove a claim. As a check it still rejects.
    if answer == LIMIT or any(run(job, tree, [x])[0] != answer for _ in range(repeats - 1)):
        return "undecidable"
    return classify(job, x, trusted[0], answer, trusted[1])


def caught(job, tree, checks):
    """The first hardening check that rejects an answer, or None."""
    return next((x for x in checks if check(job, tree, x, repeats=2)), None)


def prove(job, files, x, checks):
    """Settle one claim: official tests accept this answer, no check so far rejects it, and it is wrong on x.

    Cheap tests come first, because the official suite costs up to 30 CPU seconds.
    """
    inspect_patch(job, files, job.limit)
    with built(job, files) as tree:
        verdict = check(job, tree, x)
        if verdict not in WRONG:
            raise Rejected(f"not proven wrong: {verdict or 'behaves like the answer key'}")
        found = caught(job, tree, checks)
        if found is not None:
            raise Rejected(f"already caught by {json.dumps(found)[:200]}")
        passed, seen = official(job, tree, x)
        failed = job.required - passed
        if failed:
            raise OfficialReject(f"official tests reject it: {min(failed)} and {len(failed) - 1} more")
        old, fixed = _trusted(job, json.dumps(x))
        if classify(job, x, old, seen, fixed) != verdict:
            raise OfficialReject("answers this input differently while the official tests run")
    return verdict
