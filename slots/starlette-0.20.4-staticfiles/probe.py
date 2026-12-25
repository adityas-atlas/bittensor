import asyncio
import os

from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

# Every file says whether it is inside the served directory.
for rel in ("static/a.txt", "static/sub/b.txt", "static/static1.txt", "static1.txt", "static.txt",
            "static_private/a.txt", "statics/a.txt", "staticsub/b.txt", "other/a.txt", "a.txt"):
    full = os.path.join("/tmp/site", rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w") as f:
        f.write(("IN " if rel.startswith("static/") else "OUT ") + rel)

app = StaticFiles(directory="/tmp/site/static")


async def get(path):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "GET", "path": path, "root_path": "", "query_string": b"", "headers": []}
    try:
        await app(scope, receive, send)
    except HTTPException as e:
        return {"status": e.status_code, "body": ""}
    body = b"".join(m.get("body", b"") for m in sent[1:])
    return {"status": sent[0]["status"], "body": body.decode("latin-1")}


def run(x):
    return asyncio.run(get(x["path"]))
