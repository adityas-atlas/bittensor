"""Credentials may only be returned for the machine that the URL actually names as its host."""
import re

# No backslash, percent, brackets or upper case, so the host of a URL is unambiguous.
URL = re.compile(r"https?://([a-z0-9._\-:@]*)([/?#][a-z0-9._\-:@/?#=]*)?")
OWNER = {"alice": "example.com", "bob": "api.test"}


def valid(x):
    return set(x) == {"url"} and len(x["url"]) <= 200 and URL.fullmatch(x["url"]) is not None


def holds(x, result):
    if "ok" not in result or result["ok"] is None:
        return True
    host = URL.fullmatch(x["url"]).group(1).rpartition("@")[2].partition(":")[0]
    return OWNER.get(result["ok"][0]) == host
