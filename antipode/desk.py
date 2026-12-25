"""The shop front: admits paid files, orders the log, commits its head. It can refuse, and it cannot forge."""
import asyncio
import json
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import log
from .chain import TAG

LONGEST_ASK = 4096


class Desk:
    """`customers`: {owner public key: {"bytes": bought, "until": block}}, read again for every request."""

    def __init__(self, folder, customers):
        self.path, self.customers = Path(folder) / "log.json", Path(customers)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.entries = json.loads(self.path.read_text()) if self.path.exists() else []
        self.waiting, self.block, self.lock = [], 0, threading.Lock()

    def _entry(self, ask, block):
        entry = {"block": block, "ask": ask}
        if ask["op"] == "store":
            entry["until"] = json.loads(self.customers.read_text()).get(ask["owner"], {}).get("until", 0)
        return entry

    def request(self, ask):
        """Raises BadLog, KeyError or TypeError for anything that must not enter the log."""
        if ask["op"] == "renew":
            raise log.BadLog("renewals come from the operator")
        with self.lock:
            draft = self.entries + [self._entry(a, self.block) for a in [*self.waiting, ask]]
            files = log.replay(draft)
            if ask["op"] == "store":
                bought = json.loads(self.customers.read_text()).get(ask["owner"], {"bytes": 0})["bytes"]
                used = sum(f.size for f in files.values() if f.owner == ask["owner"] and f.alive(self.block))
                sane = type(ask["size"]) is int and type(ask["hold"]) is int and ask["size"] > 0 <= ask["hold"]
                if not sane or used > bought:
                    raise log.BadLog("not within a paid plan")
            self.waiting.append(ask)

    def _renewals(self, block):
        """A customer who paid for longer gets every living file extended."""
        customers = json.loads(self.customers.read_text())
        return [{"block": block, "ask": {"op": "renew", "id": f.id}, "until": until}
                for f in log.replay(self.entries).values()
                if f.alive(block) and (until := customers.get(f.owner, {}).get("until", 0)) > f.until]

    async def publish(self, chain, wallet):
        """Move waiting requests into the log and commit the new head. Safe to repeat after a crash."""
        view = await chain.client.at(await chain.client.block())
        graph = await view.subnets.metagraph(chain.net.netuid, commitments=False)
        count, _, seen = await chain.head(view, graph)
        block = await chain.wait(seen + 1)
        with self.lock:
            self.block = block
            entries = self.entries + self._renewals(block)
            for ask in self.waiting:
                try:  # what was right on arrival may be too late now, and one bad entry would stop every reader
                    log.replay([*entries, self._entry(ask, block)])
                    entries = [*entries, self._entry(ask, block)]
                except log.BadLog as e:
                    print(f"dropped a request that came too late: {e}")
            self.waiting = []
            if count == len(entries):
                return
            log.write(self.path, entries)
            self.entries = entries
        await chain.commit(wallet, f"{TAG} {len(entries)} {log.head(entries)}")


def serve(desk, host, port):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, value):
            body = json.dumps(value).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._send(200, desk.entries) if self.path == "/log" else self._send(404, None)

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", 0))
                if self.path != "/ask" or not 0 < size <= LONGEST_ASK:
                    raise log.BadLog("bad request")
                desk.request(json.loads(self.rfile.read(size)))
                self._send(200, {"accepted": True})
            except (log.BadLog, KeyError, TypeError, ValueError, AttributeError) as e:
                self._send(400, {"accepted": False, "why": str(e)})

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


async def run(chain, wallet, desk, every=2):
    while True:
        try:
            await desk.publish(chain, wallet)
            await chain.wait(await chain.client.block() + every)
        except Exception:  # noqa: BLE001  publishing is safe to repeat
            traceback.print_exc()
            await asyncio.sleep(every)
