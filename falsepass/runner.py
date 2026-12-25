"""Runs inside the sandbox: feed JSON inputs to a job's probe, write canonical JSON results.

Only the exception type is reported, because messages differ harmlessly between releases.
"""
import json
import os
import sys
import threading

depth = None  # a probe may lower the recursion limit; it must not stay lowered around it


def claim_output():
    """Keep the result stream private. What a library prints goes nowhere, least of all to the sandbox's log."""
    out = os.fdopen(os.dup(1), "w")
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)
    return out


def answer(x):
    """One result as JSON text. A new thread gives the same stack depth here and inside a test suite."""
    box = []

    def work():
        global depth
        outside = sys.getrecursionlimit()
        try:
            import probe
            depth = depth or sys.getrecursionlimit()
            sys.setrecursionlimit(depth)
            box.append(json.dumps({"ok": probe.run(x)}, sort_keys=True))
        except Exception as e:  # noqa: BLE001 - any library exception is a result
            box.append(json.dumps({"raise": type(e).__name__}))
        finally:
            sys.setrecursionlimit(outside)
    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    return box[0] if box else None


if __name__ == "__main__":
    out = claim_output()
    sys.path[:0] = ["/job", "/tree", "/deps"]
    for line in sys.stdin:
        text = answer(json.loads(line))
        if text is None:
            break
        out.write(text + "\n")
        out.flush()
    out.flush()
    os._exit(0)
