"""A successful response may only carry a file from inside the served directory."""

SEGMENTS = {"", ".", "..", "static", "sub", "a.txt", "b.txt", "static1.txt", "static.txt",
            "static_private", "statics", "staticsub", "other", "site", "tmp", "missing.txt"}


def valid(x):
    path = x["path"]
    return (set(x) == {"path"} and type(path) is str and path.startswith("/") and len(path) <= 200
            and all(part in SEGMENTS for part in path.split("/")))


def holds(x, result):
    if "ok" not in result:
        return True
    r = result["ok"]
    return r["status"] != 200 or r["body"].startswith("IN ")
