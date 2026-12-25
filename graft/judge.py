"""Deterministic verdicts. Every claim is settled by rerunning code, never by opinion."""
import ast
import json
import shutil
import subprocess
import tempfile
from collections import Counter
from contextlib import contextmanager
from functools import cache
from pathlib import Path

from .sandbox import run

MAX_PATCH = 512 * 1024
AUTHORED_PENALTY = 5
DANGEROUS = {"exec", "eval", "compile", "open", "__import__", "getattr", "setattr", "globals", "locals",
             "vars", "breakpoint", "input", "delattr", "sys", "os", "inspect", "builtins"}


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
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            found["." + node.attr] += 1
    return found


def diff(slot, files):
    """Unified diff computed by us from full file texts, so no hostile diff is ever parsed."""
    out = []
    for path in sorted(files):
        with tempfile.NamedTemporaryFile("w", suffix=".py", encoding="utf-8", newline="") as new:
            new.write(files[path])
            new.flush()
            done = subprocess.run(["diff", "-U3", "--label", "a/" + path, "--label", "b/" + path,
                                   str(slot.old / path), new.name], check=False, capture_output=True,
                                  timeout=20)
        if done.returncode > 1:
            raise Rejected("cannot diff " + path)
        out.append(done.stdout.decode("utf-8", "replace"))
    return "".join(out)


def _upstream_lines(slot):
    return {" ".join(line.split()) for p in slot.fixed.rglob("*.py")
            for line in p.read_text("utf-8", "replace").splitlines()}


def inspect_patch(slot, files):
    """Static gate. Returns diff, cost and the authored lines a human should read."""
    if not isinstance(files, dict) or not files or len(json.dumps(files)) > MAX_PATCH:
        raise Rejected("patch must be a non-empty file map under 512 KiB")
    known = {str(p.relative_to(slot.old)) for p in slot.old.rglob("*.py")}
    for path, text in files.items():
        if path not in known or not isinstance(text, str):
            raise Rejected("only existing .py files may change")
        upstream = slot.fixed / path
        try:
            added = _capabilities(text) - _capabilities((slot.old / path).read_text("utf-8"))
            allowed = _capabilities(upstream.read_text("utf-8")) if upstream.is_file() else {}
        except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
            raise Rejected("does not parse") from e
        new = sorted(c for c in added if c not in allowed)
        if new:
            raise Rejected("new capability: " + ", ".join(new))
    text = diff(slot, files)
    body = [ln for ln in text.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
    if not body:
        raise Rejected("no change")
    upstream = _upstream_lines(slot)
    authored = [ln[1:] for ln in body if ln[0] == "+" and " ".join(ln[1:].split()) not in upstream]
    if any(len(ln) > 120 or ";" in ln for ln in authored):
        raise Rejected("authored lines must be under 120 characters with no semicolon")
    return {"diff": text, "cost": len(body) + AUTHORED_PENALTY * len(authored), "authored": authored}


@contextmanager
def built(slot, files):
    with tempfile.TemporaryDirectory(prefix="graft-") as tmp:
        tree = Path(tmp) / "tree"
        shutil.copytree(slot.old, tree)
        for path, text in files.items():
            (tree / path).write_text(text, encoding="utf-8", newline="")
        Path(tmp).chmod(0o755)
        yield tree


def classify(slot, x, old, patched, fixed):
    """The whole oracle. None means the patch behaved."""
    if not slot.holds(x, fixed):
        return "upstream-hole"
    if not slot.holds(x, patched):
        return "hole-open"
    if old == fixed and patched != old:
        return "collateral"
    return None


@cache
def _reference(slot, text):  # key order is part of the input, so callers must not sort it
    x = json.loads(text)
    return run(slot, slot.old, [x])[0], run(slot, slot.fixed, [x])[0]


def check_break(slot, tree, x, repeats=3):
    """Judge one break attempt on an already built patch tree."""
    if not slot.valid(x):
        return "invalid"
    old, fixed = _reference(slot, json.dumps(x))
    seen = [run(slot, tree, [x])[0] for _ in range(repeats)]
    if any(s != seen[0] for s in seen):
        return "flaky"
    return classify(slot, x, old, seen[0], fixed)


def check_fix(slot, files, breaks=()):
    """Full gate for a FIX: static rules, seed exploit, benign inputs, every earlier break."""
    info = inspect_patch(slot, files)
    with built(slot, files) as tree:
        for x in [slot.seed, *slot.benign, *breaks]:
            verdict = check_break(slot, tree, x, repeats=1)
            if verdict:
                raise Rejected(f"{verdict} on {json.dumps(x)[:200]}")
    return info
