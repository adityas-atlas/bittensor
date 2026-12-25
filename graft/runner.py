"""Runs inside the sandbox: feed JSON inputs to a slot's probe, write canonical JSON results.

Only the exception type is reported, because messages differ harmlessly between releases.
"""
import json
import os
import sys

out = os.fdopen(os.dup(1), "w")
os.dup2(2, 1)  # library prints must not corrupt the result stream
sys.path[:0] = ["/slot", "/tree", "/deps"]

import probe

for line in sys.stdin:
    try:
        result = {"ok": probe.run(json.loads(line))}
        text = json.dumps(result, sort_keys=True)
    except Exception as e:  # noqa: BLE001 - any library exception is a result
        text = json.dumps({"raise": type(e).__name__})
    out.write(text + "\n")
    out.flush()
