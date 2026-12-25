"""Print a hash-pinned wheel entry: python tools/pin.py jinja2==2.11.3 [cp313-tag]"""
import json
import sys
import urllib.request

name, version = sys.argv[1].split("==")
tag = sys.argv[2] if len(sys.argv) > 2 else "none-any"
with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json") as r:
    files = json.load(r)["urls"]
for f in files:
    if f["packagetype"] == "bdist_wheel" and tag in f["filename"]:
        print(json.dumps({"url": f["url"], "sha256": f["digests"]["sha256"]}))
