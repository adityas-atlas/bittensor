"""A request reported complete must be a correctly framed chunked body, with exactly its data."""
import re

SIZE = re.compile(r"([0-9A-Fa-f]{1,20})([ \t]*|;[^\n]*)")


def valid(x):
    return (set(x) == {"body", "cut"} and type(x["cut"]) is int and 0 <= x["cut"] <= 200
            and type(x["body"]) is str and len(x["body"]) <= 200
            and re.fullmatch(r"[0-9a-zA-Z;=:\- \r\n]*", x["body"]) is not None)


def _decode(body):
    """Return (data, bytes after the message), or None when the framing is wrong."""
    data = ""
    while True:
        line, sep, body = body.partition("\r\n")
        m = SIZE.fullmatch(line)
        if not sep or not m:
            return None
        size = int(m.group(1), 16)
        if not size:
            break
        if body[size:size + 2] != "\r\n":
            return None
        data, body = data + body[:size], body[size + 2:]
    while True:  # trailer lines up to the first empty one
        line, sep, body = body.partition("\n")
        if not sep:
            return None
        if line in ("", "\r"):
            return data, body


def holds(x, result):
    if "ok" not in result:
        return True
    got = result["ok"]
    if not got["end"]:
        return True
    want = _decode(x["body"])
    return want is not None and (got["data"], got["rest"]) == want
