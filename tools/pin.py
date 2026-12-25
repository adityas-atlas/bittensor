"""Print a hash-pinned archive entry: python tools/pin.py jinja2==2.11.3 [cp313-tag | sdist]"""
import json
import sys
import urllib.request


def pin(requirement, tag="none-any"):
    name, version = requirement.split("==")
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as r:
        files = json.load(r)["urls"]
    kind, tag = ("sdist", ".tar.gz") if tag == "sdist" else ("bdist_wheel", tag)
    return next({"url": f["url"], "sha256": f["digests"]["sha256"]} for f in files
                if f["packagetype"] == kind and tag in f["filename"])


if __name__ == "__main__":
    print(json.dumps(pin(*sys.argv[1:])))
