"""An accepted request is framed exactly as a strict RFC 7230 front end would frame it."""
import re

TOKEN = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")

def valid(x):
    raw = x["request"]
    return (set(x) == {"request"} and type(raw) is str and len(raw) <= 700
            and all(" " <= c <= "~" or c in "\r\n\t" for c in raw))


def holds(x, result):
    if "ok" not in result or result["ok"]["state"] != "accepted":
        return True
    r = result["ok"]
    head, end, _ = x["request"].lstrip(" \t\r\n").partition("\r\n\r\n")
    if not end:
        return False  # only CRLF CRLF ends the header section
    first, *lines = head.split("\r\n")
    if any("\r" in line or "\n" in line for line in [first.rstrip(), *lines]):
        return False  # a bare CR or LF must be refused
    fields = []
    for line in lines:
        if line[:1] in (" ", "\t"):
            if not fields:
                return False
            fields[-1] += line
        else:
            fields.append(line)
    headers = {}
    for field in fields:
        name, colon, value = field.partition(":")
        if not colon or not TOKEN.fullmatch(name):
            return False
        headers.setdefault(name.lower(), []).append(value.strip(" \t"))
    if r["version"] == "1.1":
        codings = [t.strip(" \t").lower() for v in headers.get("transfer-encoding", []) for t in v.split(",")]
        codings = [t for t in codings if t]
        if any(t != "chunked" for t in codings) or bool(codings) != r["chunked"]:
            return False
    lengths = headers.get("content-length", [])
    if r["chunked"]:
        return True
    if not lengths:
        return r["body"] == ""
    try:
        length = int(lengths[0])
    except ValueError:
        return False
    return len(lengths) == 1 and len(r["body"]) == max(length, 0)
