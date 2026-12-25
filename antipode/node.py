"""Where files live: a folder, and a small TCP service that answers pieces fast.

Request: 1 byte operation, 32 byte file id, 8 byte number. Reply: 4 byte length, then the body. An empty
body means "I do not have it".

ASK and FETCH give a piece and a chunk with their hash paths. STORE uploads. HELLO signs the 32 bytes with the
miner's hotkey, so nobody is paid for someone else's address. LIST gives part `number` of a public paper: this
node's copy of the file list, or a validator's last report. VETO delivers a veto signed by the file's guard, for
the day the operator is gone or hacked.
"""
import asyncio
import os
import secrets
import struct
from collections import Counter
from pathlib import Path

from . import log, proof
from .proof import PIECE

ASK, FETCH, STORE, LIST, VETO, HELLO = b"A", b"F", b"S", b"L", b"V", b"H"
LOG, REPORT = bytes(32), b"\1" * 32
PAPERS = {LOG: "log.json", REPORT: "report.json"}
CHUNK_LEVEL = 10
CHUNK = PIECE << CHUNK_LEVEL  # 1 MiB, one node of the hash tree at that level
LONGEST = CHUNK + 64 * 32
REQUEST = struct.Struct(">c32sQ")
IDLE, SLOWEST = 60, 1e5  # seconds without progress; bytes per second of the slowest upload we wait for
GUESTS, PER_GUEST = 500, 64  # connections at once, in total and from one address


class Store:
    """Each file is kept with its hash tree, so an answer is two short disk reads."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, file_id, kind="bin"):
        return self.folder / f"{file_id.hex()}.{kind}"

    def ids(self):
        return {bytes.fromhex(p.stem) for p in self.folder.glob("*.bin")}

    def has(self, file_id):
        return self._path(file_id).exists()

    def put(self, file_id, data, root):
        """Keep `data` only if it is exactly the file that hashes to `root`."""
        levels = proof.root_of(data)
        if not data or len(data) % PIECE or levels[-1][0] != root:
            return False
        for kind, content in (("tree", b"".join(b"".join(level) for level in levels)), ("bin", data)):
            temporary = self._path(file_id, f"{secrets.token_hex(4)}.part")
            temporary.write_bytes(content)
            temporary.replace(self._path(file_id, kind))  # the .bin appears last, and only complete
        return True

    def drop(self, file_id):
        for kind in ("bin", "tree"):
            self._path(file_id, kind).unlink(missing_ok=True)

    def read(self, file_id, start, length, kind="bin"):
        try:
            handle = os.open(self._path(file_id, kind), os.O_RDONLY)
        except FileNotFoundError:
            return b""
        try:
            return os.pread(handle, length, start)
        finally:
            os.close(handle)

    def paper(self, which, number):
        try:
            with open(self.folder / PAPERS[which], "rb") as f:
                f.seek(number * CHUNK)
                return f.read(CHUNK)
        except (FileNotFoundError, KeyError):
            return b""

    def answer(self, file_id, index, level=0):
        """The piece (level 0) or chunk at `index`, and the hashes that tie it to the root."""
        width = PIECE << level
        content = self.read(file_id, index * width, width)
        if not content:
            return b""
        count = os.stat(self._path(file_id)).st_size // PIECE
        starts, size = [0], count
        while size > 1:
            starts.append(starts[-1] + size)
            size = (size + 1) // 2
        return content + b"".join(self.read(file_id, (starts[up] + at) * 32, 32, "tree")
                                  for up, at in proof.partners(index, -(-count >> level), level))


def greeting(nonce):
    return b"antipode node\0" + nonce


async def _reply(writer, body):
    writer.write(len(body).to_bytes(4, "big") + body)
    async with asyncio.timeout(IDLE):  # someone who asks and never reads must not hold the connection
        await writer.drain()


async def serve(store, wanted, host, port, veto=lambda file_id, raw: False, key=None):
    """`wanted(file_id)` gives (size, root, owner) for a file this node should hold, or None. Nothing else is
    accepted, and only from the owner. `veto(file_id, raw)` keeps a veto if its signature is right. `key`: the
    hotkey that proves whose node this is."""
    busy, guests = set(), Counter()

    async def upload(reader, file_id, number):
        want = wanted(file_id)
        if not want or want[0] != number or file_id in busy or store.has(file_id):
            raise ConnectionError("not wanted")  # hang up before reading any of it
        busy.add(file_id)
        try:
            async with asyncio.timeout(IDLE + number / SLOWEST):
                log.check({"op": "upload", "id": file_id.hex(), "sig": (await reader.readexactly(64)).hex()}, want[2])
                data = await reader.readexactly(number)
            return b"ok" if await asyncio.to_thread(store.put, file_id, data, want[1]) else b""
        finally:
            busy.discard(file_id)

    async def handle(reader, writer):
        guest = writer.get_extra_info("peername")[0]
        guests[guest] += 1
        try:
            while guests[guest] <= PER_GUEST and guests.total() <= GUESTS:
                async with asyncio.timeout(IDLE):
                    operation, file_id, number = REQUEST.unpack(await reader.readexactly(REQUEST.size))
                    vetoed = await reader.readexactly(number) if operation == VETO and number <= 1024 else b""
                if operation == ASK:
                    body = store.answer(file_id, min(number, 1 << 40))
                elif operation == FETCH:
                    body = store.answer(file_id, min(number, 1 << 40), CHUNK_LEVEL)
                elif operation == LIST:
                    body = store.paper(file_id, min(number, 1 << 40))
                elif operation == HELLO and key:
                    body = key.sign(greeting(file_id))
                elif vetoed:
                    body = b"ok" if veto(file_id, vetoed) else b""
                elif operation == STORE:
                    body = await upload(reader, file_id, number)
                else:
                    return
                await _reply(writer, body)
        except (asyncio.IncompleteReadError, OSError, TimeoutError, log.BadLog):
            pass
        finally:
            guests[guest] -= 1
            if not guests[guest]:
                del guests[guest]
            writer.close()
    return await asyncio.start_server(handle, host, port)


class Link:
    """One connection to a node. `Link.source` picks the outgoing IP on a machine that has several."""
    source = None

    def __init__(self, address, timeout=10):
        self.address, self.timeout = address, timeout

    async def __aenter__(self):
        self.reader, self.writer = await asyncio.wait_for(asyncio.open_connection(
            *self.address, local_addr=(self.source, 0) if self.source else None), self.timeout)
        return self

    async def __aexit__(self, *_):
        self.writer.close()

    async def call(self, operation, file_id, number, body=b""):
        self.writer.write(REQUEST.pack(operation, file_id, number) + body)

        async def reply():
            length = int.from_bytes(await self.reader.readexactly(4), "big")
            if length > LONGEST:
                raise ConnectionError("reply too long")
            return await self.reader.readexactly(length)
        return await asyncio.wait_for(reply(), self.timeout + len(body) / 1e5)


GONE = (OSError, TimeoutError, asyncio.IncompleteReadError)  # what a dead or lying node can cause


class Missing(ConnectionError):
    """The node answered: I do not have it."""


async def chunk(link, file_id, size, root, number):
    """One verified chunk, or None if it is damaged. Raises Missing if this node does not have the file."""
    length = min(CHUNK, size - number * CHUNK)
    if not (body := await link.call(FETCH, file_id, number)):
        raise Missing
    content, path = proof.split(body, length)
    if len(content) != length:
        return None
    node = proof.root_of(content)[-1][0]
    return content if proof.climb(node, number, -(-size // CHUNK), path) == root else None


async def fetch(addresses, file_id, size, root):
    """The whole file, or None. Asks everyone at once and checks each chunk alone, so damaged copies can still add
    up to a good one, and a slow node delays nobody."""
    count, found, busy = -(-size // CHUNK), {}, set()

    async def work(address):
        tried = set()
        try:
            async with Link(address) as link:
                while left := [i for i in range(count) if i not in found and i not in tried]:
                    i = next((i for i in left if i not in busy), left[0])
                    tried.add(i)
                    busy.add(i)
                    try:
                        if (content := await chunk(link, file_id, size, root, i)) and i not in found:
                            found[i] = content
                    finally:
                        busy.discard(i)
        except GONE:
            pass
    workers = {asyncio.create_task(work(a)) for a in addresses}
    while workers and len(found) < count:
        _, workers = await asyncio.wait(workers, return_when=asyncio.FIRST_COMPLETED)
    for w in workers:
        w.cancel()
    return b"".join(found[i] for i in range(count)) if len(found) == count else None


async def gives(address, file_id, size, root):
    """Does this node give back the first chunk?"""
    try:
        async with Link(address) as link:
            return await chunk(link, file_id, size, root, 0) is not None
    except GONE:
        return False


async def paper(address, which):
    """A public paper as bytes, unchecked, or None."""
    parts = []
    try:
        async with asyncio.timeout(30), Link(address) as link:
            while len(parts) < 64 and (part := await link.call(LIST, which, len(parts))):
                parts.append(part)
        return b"".join(parts)
    except GONE:
        return None


async def send(address, operation, file_id, data, signature=b""):
    """STORE, with the owner's signature, or VETO. True if the node took it."""
    try:
        async with Link(address) as link:
            return await link.call(operation, file_id, len(data), signature + data) == b"ok"
    except GONE:
        return False
