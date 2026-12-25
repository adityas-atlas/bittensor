"""Run untrusted library code with no network, no writable disk and hard resource limits."""
import json
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

RUNNER = Path(__file__).with_name("runner.py")
CPU_SECONDS = 5
MEMORY = 512 * 1024 * 1024
OUTPUT = 4 * 1024 * 1024
LIMIT = {"limit": True}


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
    with tempfile.TemporaryFile() as out:
        try:
            done = subprocess.run(
                cmd, check=False, input="".join(json.dumps(i) + "\n" for i in inputs).encode(),
                stdout=out, stderr=subprocess.PIPE, timeout=cpu * 3, preexec_fn=lambda: _limits(cpu))
            err = done.stderr[-2000:].decode(errors="replace")
        except subprocess.TimeoutExpired:
            err = "wall clock limit"
        out.seek(0)
        lines = out.read(OUTPUT).splitlines()
    if err.startswith("bwrap:"):
        raise RuntimeError(f"sandbox unavailable, refusing to judge: {err}")
    results = []
    for line in lines[:len(inputs)]:
        try:
            results.append(json.loads(line))
        except ValueError:
            break
    return results + [LIMIT] * (len(inputs) - len(results))
