"""A parsed cookie name must be the name some ';' segment actually carries, never taken from a value."""
import re


def valid(x):
    return (set(x) == {"header"} and len(x["header"]) <= 200
            and re.fullmatch(r"[a-zA-Z0-9_\-=; ]*", x["header"]) is not None)


def holds(x, result):
    if "ok" not in result:
        return True
    names = {part.partition("=")[0].strip() for part in x["header"].split(";")} - {""}
    return all(key in names for key, _ in result["ok"])
