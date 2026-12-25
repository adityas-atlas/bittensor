"""No accepted file name may be empty, '.', '..', or climb out of the directory it is stored under."""

FORBIDDEN = set('"\x00\r\n')
BAD = {"", ".", ".."}


def valid(x):
    name = x["name"]
    # a quote would end the multipart header parameter, surrogates cannot be encoded
    return (set(x) == {"name"} and type(name) is str and len(name) <= 200
            and not set(name) & FORBIDDEN and bool(name.encode()))


def plain(name):
    return name not in BAD and "/" not in name


def contained(path, absolute_ok=False):
    parts = path.split("/")
    return ".." not in parts and parts[-1] not in BAD and (absolute_ok or not path.startswith("/"))


def holds(x, result):
    if "ok" not in result:
        return True
    r = result["ok"]

    def ok(key, check):
        return "ok" not in r[key] or check(r[key]["ok"])

    return (ok("valid", plain)
            and ok("uploaded", lambda n: n is None or plain(n))
            and ok("multipart", lambda ns: all(plain(n) and "\\" not in n for n in ns))
            and ok("generate", lambda p: contained(p, absolute_ok=True))
            and ok("field", contained)
            and ok("save", contained))
