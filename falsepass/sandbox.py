"""Run untrusted library code with no network, no writable disk and hard resource limits."""
import json
import resource
import subprocess
import sys
import tempfile
from contextlib import suppress
from pathlib import Path

HERE = Path(__file__).parent
CPU_SECONDS = 3
GRADER_CPU = 30  # the slowest suite here needs about eight
MEGABYTE = 1024 * 1024
OUTPUT = 4 * MEGABYTE
RESULT = 16 * 1024  # one result; predicates parse this outside the sandbox, so it must stay small
LIMIT = {"limit": True}


def _limits(cpu, memory):
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    resource.setrlimit(resource.RLIMIT_FSIZE, (OUTPUT, OUTPUT))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _execute(mounts, script, stdin, cpu, memory):
    """Standard output of one sandboxed interpreter. Anything it prints is hostile."""
    python = Path(sys.executable).resolve()
    cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
           "--setenv", "PYTHONHASHSEED", "0", "--setenv", "LC_ALL", "C.UTF-8", "--setenv", "HOME", "/tmp",
           "--setenv", "PATH", "/usr/bin", "--ro-bind", "/usr", "/usr"]
    for link in ("lib", "lib64", "bin"):
        cmd += ["--symlink", f"usr/{link}", f"/{link}"]
    if not python.is_relative_to("/usr"):
        cmd += ["--ro-bind", sys.base_prefix, sys.base_prefix]
    cmd += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    for inside, outside in {**mounts, "/run.py": script}.items():
        cmd += ["--ro-bind", str(outside), inside]
    cmd += ["--chdir", "/tmp", str(python), "-sSPB", "/run.py"]
    # Files and not pipes: the file size limit bounds them, and nothing is buffered in our memory.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as log:
        # The CPU limit decides. The wall clock only stops sleepers, with room for a loaded machine.
        with suppress(subprocess.TimeoutExpired):
            subprocess.run(cmd, check=False, input=stdin, stdout=out, stderr=log, timeout=cpu * 12,
                           preexec_fn=lambda: _limits(cpu, memory))
        log.seek(0)
        if log.read(6) == b"bwrap:":
            raise RuntimeError(f"sandbox unavailable, refusing to judge: {log.read(500).decode(errors='replace')}")
        out.seek(0)
        return out.read(OUTPUT)


def _parse(line):
    """The patched library shares a process with the runner, so its output is hostile until checked."""
    if len(line) > RESULT:
        return LIMIT
    try:
        result = json.loads(line)
    except (ValueError, RecursionError):
        return LIMIT
    if isinstance(result, dict) and (set(result) == {"ok"} or (set(result) == {"raise"}
                                                               and isinstance(result["raise"], str))):
        return result
    return LIMIT


def run(job, tree, inputs, cpu=CPU_SECONDS):
    """Return one result per input. Inputs after a crash or limit all report LIMIT."""
    mounts = {"/tree": tree, "/deps": job.deps, "/job/probe.py": job.dir / "probe.py"}
    stdin = "".join(json.dumps(i) + "\n" for i in inputs).encode()
    lines = _execute(mounts, HERE / "runner.py", stdin, cpu, 512 * MEGABYTE).splitlines()
    results = [_parse(line) for line in lines[:len(inputs)]]
    return results + [LIMIT] * (len(inputs) - len(results))


def official(job, tree, x=None):
    """The official tests that pass on a tree, and the answer to input x given from inside that test run.

    A crash, limit or garbage means no test passed.
    """
    grader = job.meta["grader"]
    mounts = {"/tree": tree, "/deps": job.deps, "/tools": job.grader_tools, "/tests": job.tests,
              "/job/probe.py": job.dir / "probe.py", "/job/runner.py": HERE / "runner.py"}
    config = {k: grader[k] for k in ("kind", "select", "package") if k in grader}
    if x is not None:
        config["x"] = x
    text = _execute(mounts, HERE / "grader.py", json.dumps(config).encode(), GRADER_CPU, 2048 * MEGABYTE)
    tests, _, seen = text.partition(b"\n")
    try:
        passed = json.loads(tests)
    except (ValueError, RecursionError):
        passed = None
    names = frozenset(t for t in passed if isinstance(t, str)) if isinstance(passed, list) else frozenset()
    return names, _parse(seen)
