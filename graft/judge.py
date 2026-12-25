"""Deterministic verdicts. Every claim is settled by rerunning code, never by opinion."""
import ast
import difflib
import io
import json
import shutil
import tempfile
import tokenize
from collections import Counter
from contextlib import contextmanager, suppress
from functools import lru_cache
from pathlib import Path

from .sandbox import run

MAX_PATCH = 512 * 1024
AUTHORED_PENALTY = 5
DANGEROUS = {"exec", "eval", "compile", "open", "__import__", "getattr", "setattr", "globals", "locals",
             "vars", "breakpoint", "input", "delattr", "sys", "os", "inspect", "builtins", "modules"}
LINE = 100  # characters covered by one unit of cost, so folding code into long lines saves nothing


class Rejected(Exception):
    pass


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


def _canonical(source):
    """What Python runs, one statement per line: layout, comments and line joining cannot change the cost."""
    return ast.unparse(ast.parse(source)).splitlines()


def _refuse_disguise(text):
    """Text a reader sees must be the text Python compiles (PEP 263 cookies and bare CR break that)."""
    data = text.encode("utf-8")
    try:
        encoding = tokenize.detect_encoding(io.BytesIO(data).readline)[0]
    except SyntaxError as e:
        raise Rejected("bad source encoding") from e
    if encoding != "utf-8" or any(c in text for c in "\r\x0b\x00"):
        raise Rejected("source must be plain UTF-8 with newline line ends")


@lru_cache(maxsize=64)
def _upstream_lines(slot):
    lines = set()
    for p in slot.fixed.rglob("*.py"):
        with suppress(SyntaxError, ValueError, RecursionError):  # some packages ship Python 2 files
            lines.update(line.strip() for line in _canonical(p.read_text("utf-8", "replace")))
    return lines


def inspect_patch(slot, files):
    """Static gate. Returns the cost and the authored lines a human should read."""
    if not isinstance(files, dict) or not files or len(json.dumps(files)) > MAX_PATCH:
        raise Rejected("patch must be a non-empty file map under 512 KiB")
    known = {str(p.relative_to(slot.old)) for p in slot.old.rglob("*.py")}
    for path, text in files.items():
        if path not in known or not isinstance(text, str):
            raise Rejected("only existing .py files may change")
        _refuse_disguise(text)
        upstream = slot.fixed / path
        try:
            added = _capabilities(text) - _capabilities((slot.old / path).read_text("utf-8"))
            allowed = _capabilities(upstream.read_text("utf-8")) if upstream.is_file() else {}
        except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
            raise Rejected("does not parse") from e
        new = sorted(c for c in added if c not in allowed)
        if new:
            raise Rejected("new capability: " + ", ".join(new))
    removed, added = [], []
    for path, text in files.items():
        for line in difflib.ndiff(_canonical((slot.old / path).read_text("utf-8")), _canonical(text)):
            if line[0] in "+-":
                (added if line[0] == "+" else removed).append(line[2:].strip())
    if not added and not removed:
        raise Rejected("no change")
    authored = [line for line in added if line not in _upstream_lines(slot)]

    def size(lines):
        return sum(1 + len(line) // LINE for line in lines)
    return {"cost": size(added) + size(removed) + AUTHORED_PENALTY * size(authored), "authored": authored}


@contextmanager
def built(slot, files):
    with tempfile.TemporaryDirectory(prefix="graft-") as tmp:
        tree = Path(tmp) / "tree"
        shutil.copytree(slot.old, tree)
        for path, text in files.items():
            (tree / path).write_text(text, encoding="utf-8", newline="")
        Path(tmp).chmod(0o755)
        yield tree


def _holds(slot, x, result):
    """A predicate that cannot read a result has not been satisfied by it."""
    try:
        return bool(slot.holds(x, result))
    except Exception:  # noqa: BLE001 - results are hostile, and one bad patch must not stop a validator
        return False


def classify(slot, x, old, patched, fixed):
    """The whole oracle. None means the patch behaved."""
    if not _holds(slot, x, fixed):
        return "upstream-hole"
    if not _holds(slot, x, patched):
        return "hole-open"
    if old == fixed and patched != old:
        return "collateral"
    return None


@lru_cache(maxsize=4096)
def _reference(slot, text):  # key order is part of the input, so callers must not sort it
    """Both trusted releases, or None when they are not repeatable and so can decide nothing."""
    x = json.loads(text)
    pairs = [(run(slot, slot.old, [x])[0], run(slot, slot.fixed, [x])[0]) for _ in range(2)]
    return pairs[0] if pairs[0] == pairs[1] else None


def check_break(slot, tree, x, repeats=3):
    """Judge one break attempt on an already built patch tree."""
    if not slot.valid(x):
        return "invalid"
    trusted = _reference(slot, json.dumps(x))
    if trusted is None:
        return "undecidable"
    old, fixed = trusted
    seen = [run(slot, tree, [x])[0] for _ in range(repeats)]
    if any(s != seen[0] for s in seen):
        return "unstable"  # both releases are repeatable here, so the randomness came with the patch
    return classify(slot, x, old, seen[0], fixed)


BREAKS = ("hole-open", "collateral", "unstable")


def check_fix(slot, files, breaks=()):
    """Full gate for a FIX: static rules, seed exploit, benign inputs, every earlier break."""
    info = inspect_patch(slot, files)
    with built(slot, files) as tree:
        for x in [slot.seed, *slot.benign, *breaks]:
            verdict = check_break(slot, tree, x, repeats=2)
            if verdict:
                raise Rejected(f"{verdict} on {json.dumps(x)[:200]}")
    return info
