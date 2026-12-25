"""A redirect to another origin must not carry Cookie or Authorization."""
import re
from urllib.parse import urljoin, urlsplit

HOST = r"(a\.test|b\.test|sub\.a\.test|a\.test\.evil\.test|127\.0\.0\.1|localhost)"
PATH = r"(/[a-z0-9]{0,8}){0,3}(\?[a-z0-9=]{0,8})?"
URL = rf"https?://{HOST}(:(80|443|8080|8443))?{PATH}"
LOCATION = rf"({URL}|//{HOST}(:(80|443|8080|8443))?{PATH}|{PATH}|[a-z0-9]{{1,8}}{PATH})"
NAMES = {"cookie", "authorization", "proxy-authorization", "accept", "user-agent", "x-trace"}
SECRET = {"cookie", "authorization"}


def valid(x):
    return (set(x) == {"start", "location", "status", "headers"}
            and re.fullmatch(URL, x["start"]) is not None
            and re.fullmatch(LOCATION, x["location"]) is not None and x["location"] != ""
            and type(x["status"]) is int and x["status"] in (301, 302, 303, 307, 308)
            and all(k.lower() in NAMES and type(v) is str and re.fullmatch(r"[a-zA-Z0-9=]{1,16}", v)
                    for k, v in x["headers"].items()))


def _origin(url):
    u = urlsplit(url)
    return u.scheme, u.hostname, u.port or {"http": 80, "https": 443}[u.scheme]


def holds(x, result):
    if "ok" not in result:
        return True
    if _origin(x["start"]) == _origin(urljoin(x["start"], x["location"])):
        return True
    return not any(name in SECRET for hop in result["ok"]["hops"][1:] for name, _ in hop[5])
