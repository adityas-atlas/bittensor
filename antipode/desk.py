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
        self.book = log.Book(self.entries)
        # `draft` is the book plus what waits for the next commitment.
        self.waiting, self.draft, self.block, self.lock = [], self.book.copy(), 0, threading.Lock()

    def _plan(self, owner):
        return {"bytes": 0, "until": 0} | json.loads(self.customers.read_text()).get(owner, {})

    def _entry(self, ask, block):
        return {"block": block, "ask": ask} | ({"until": self._plan(ask["owner"])["until"]} if ask["op"] == "store" else {})

    def request(self, ask):
        """Raises BadLog, KeyError or TypeError for anything that must not enter the log."""
        if ask["op"] == "renew":
            raise log.BadLog("renewals come from the operator")
        with self.lock:
            block = max(self.block, self.draft.last)
            entry = self._entry(ask, block)
            log.shape(entry)
            if ask["op"] == "store":
                used = sum(f.size for f in self.draft.files.values() if f.owner == ask["owner"] and f.alive(block))
                if used + ask["size"] > self._plan(ask["owner"])["bytes"]:
                    raise log.BadLog("not within a paid plan")
            self.draft.add(entry)
            self.waiting.append(ask)

    def _renewals(self, block):
        """A customer who paid for longer gets every living file extended."""
        return [{"block": block, "ask": {"op": "renew", "id": f.id}, "until": until}
                for f in self.book.files.values()
                if f.alive(block) and (until := self._plan(f.owner)["until"]) > f.until]

    async def publish(self, chain, wallet):
        """Move waiting requests into the log and commit the new head. Safe to repeat after a crash."""
        view = await chain.client.at(await chain.client.block())
        graph = await view.subnets.metagraph(chain.net.netuid, commitments=False)
        count, _, seen = await chain.head(view, graph)
        if count > len(self.entries):
            raise RuntimeError(f"{self.path} is older than the chain. Copy the first part of any miner's log.json over it")
        block = await chain.wait(seen + 1)
        with self.lock:
            self.block = block
            if self.entries[count:] and self.entries[count]["block"] + log.SLACK // 2 < block:
                # Written but never committed, long ago. Readers would treat such old dates as late news.
                self.waiting = [e["ask"] for e in self.entries[count:] if e["ask"]["op"] != "renew"] + self.waiting
                self.entries = self.entries[:count]
                self.book = log.Book(self.entries)
            fresh = self._renewals(block)
            for entry in fresh:
                self.book.add(entry)
            for ask in self.waiting:
                try:  # what was right on arrival may be too late now, and one bad entry would stop every reader
                    self.book.add(entry := self._entry(ask, block))
                    fresh.append(entry)
                except log.BadLog as e:
                    print(f"dropped a request that came too late: {e}")
            self.waiting, self.draft, self.entries = [], self.book.copy(), self.entries + fresh
            if count == len(self.entries):
                return
            log.write(self.path, self.entries)
        await chain.commit(wallet, f"{TAG} {len(self.entries)} {log.head(self.entries)}")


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
