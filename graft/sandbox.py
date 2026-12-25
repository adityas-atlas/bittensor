"""Run untrusted library code with no network, no writable disk and hard resource limits."""
import json
import resource
import subprocess
import sys
import tempfile
from contextlib import suppress
from pathlib import Path

RUNNER = Path(__file__).with_name("runner.py")
CPU_SECONDS = 3
MEMORY = 512 * 1024 * 1024
OUTPUT = 4 * 1024 * 1024
RESULT = 16 * 1024  # one result; predicates parse this outside the sandbox, so it must stay small
LIMIT = {"limit": True}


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


def _limits(cpu):
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_FSIZE, (OUTPUT, OUTPUT))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def run(slot, tree, inputs, cpu=CPU_SECONDS):
    """Return one result per input. Inputs after a crash or limit all report LIMIT."""
    python = Path(sys.executable).resolve()
    cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
           "--setenv", "PYTHONHASHSEED", "0", "--setenv", "LC_ALL", "C.UTF-8",
           "--ro-bind", "/usr", "/usr"]
    for link in ("lib", "lib64", "bin"):
        cmd += ["--symlink", f"usr/{link}", f"/{link}"]
    if not python.is_relative_to("/usr"):
        cmd += ["--ro-bind", sys.base_prefix, sys.base_prefix]
    cmd += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--ro-bind", str(tree), "/tree", "--ro-bind", str(slot.deps), "/deps",
            "--ro-bind", str(slot.dir / "probe.py"), "/slot/probe.py",
            "--ro-bind", str(RUNNER), "/runner.py", "--chdir", "/tmp",
            str(python), "-sSPB", "/runner.py"]
    # Files and not pipes: the file size limit bounds them, and nothing is buffered in our memory.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as log:
        # The CPU limit decides. The wall clock only stops sleepers, with room for a loaded machine.
        with suppress(subprocess.TimeoutExpired):
            subprocess.run(cmd, check=False, input="".join(json.dumps(i) + "\n" for i in inputs).encode(),
                           stdout=out, stderr=log, timeout=cpu * 12, preexec_fn=lambda: _limits(cpu))
        log.seek(0)
        if log.read(6) == b"bwrap:":
            raise RuntimeError(f"sandbox unavailable, refusing to judge: {log.read(500).decode(errors='replace')}")
        out.seek(0)
        lines = out.read(OUTPUT).splitlines()
    results = [_parse(line) for line in lines[:len(inputs)]]
    return results + [LIMIT] * (len(inputs) - len(results))
