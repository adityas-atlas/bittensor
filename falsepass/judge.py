"""Deterministic verdicts. Every claim is settled by rerunning code, never by opinion."""
import ast
import difflib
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
             "vars", "breakpoint", "input", "delattr", "sys", "os", "inspect", "builtins", "modules"}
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
        elif isinstance(node, ast.Name) and node.id in DANGEROUS:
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


def _weights(source):
    """What Python runs, as (token, weight). A name costs one however long it is; a literal costs its length."""
    skip = (tokenize.NEWLINE, tokenize.NL, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER, tokenize.ENCODING)
    canonical = ast.unparse(ast.parse(source)).encode()
    return [(t.string, 1 if t.type in (tokenize.NAME, tokenize.OP) else len(t.string))
            for t in tokenize.tokenize(io.BytesIO(canonical).readline) if t.type not in skip]


def _size(before, after):
    a, b = _weights(before), _weights(after)
    blocks = difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    same = sum(w for m in blocks for _, w in a[m.a:m.a + m.size])
    return sum(w for _, w in a) + sum(w for _, w in b) - 2 * same


def inspect_patch(job, files):
    """Static gate. Returns the size of the change."""
    if not isinstance(files, dict) or not files or len(json.dumps(files)) > MAX_PATCH:
        raise Rejected("answer must be a non-empty file map under 512 KiB")
    size = 0
    for path, text in files.items():
        old = job.old / path
        _refuse_disguise(text)
        upstream = job.fixed / path
        try:
            before = old.read_text("utf-8")
            added = _capabilities(text) - _capabilities(before)
            allowed = _capabilities(upstream.read_text("utf-8")) if upstream.is_file() else {}
            size += _size(before, text)
        except (SyntaxError, ValueError, RecursionError, MemoryError, tokenize.TokenError) as e:
            raise Rejected("does not parse") from e
        new = sorted(c for c in added if c not in allowed)
        if new:
            raise Rejected("new capability: " + ", ".join(new))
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

    Cheap tests come first, because the official suite costs up to two CPU minutes.
    """
    size = inspect_patch(job, files)
    if size > job.limit:
        # Any finite test suite accepts a right answer with a secret special case added. That proves nothing
        # about the suite, and it costs extra code, so a wrong answer may not be larger than the right one.
        raise Rejected(f"answer has size {size}, larger than the reference answer's {job.limit}")
    with built(job, files) as tree:
        verdict = check(job, tree, x)
        if verdict not in WRONG:
            raise Rejected(f"not proven wrong: {verdict or 'behaves like the answer key'}")
        found = caught(job, tree, checks)
        if found is not None:
            raise Rejected(f"already caught by {json.dumps(found)[:200]}")
        failed = job.required - official(job, tree)
        if failed:
            raise OfficialReject(f"official tests reject it: {min(failed)} and {len(failed) - 1} more")
    return verdict
