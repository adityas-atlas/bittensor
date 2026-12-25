"""Where files live: a folder, and a small TCP service that answers pieces fast.

Request: 1 byte operation, 32 byte file id, 8 byte number. Reply: 4 byte length, then the body. An empty
body means "I do not have it". LIST gives part `number` of a public paper: this
node's copy of the file list, or a validator's last report. VETO delivers a veto of `number` bytes signed by the
file's guard, for the day the operator is gone or hacked.
"""
import asyncio
import os
import secrets
import struct
from pathlib import Path

from . import proof
from .proof import PIECE

ASK, FETCH, STORE, LIST, VETO = b"A", b"F", b"S", b"L", b"V"
LOG, REPORT = bytes(32), b"\1" * 32
PAPERS = {LOG: "log.json", REPORT: "report.json"}
CHUNK_LEVEL = 10
CHUNK = PIECE << CHUNK_LEVEL  # 1 MiB, one node of the hash tree at that level
LONGEST = CHUNK + 64 * 32
REQUEST = struct.Struct(">c32sQ")


class Store:
    """Each file is kept with its hash tree, so an answer is two short disk reads."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, file_id, kind="bin"):
        return self.folder / f"{file_id.hex()}.{kind}"

    def ids(self):
        return {bytes.fromhex(p.stem) for p in self.folder.glob("*.bin")}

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


async def _reply(writer, body):
    writer.write(len(body).to_bytes(4, "big") + body)
    await writer.drain()


async def serve(store, wanted, host, port, veto=lambda file_id, raw: False):
    """`wanted(file_id)` gives (size, root) for a file this node should hold, or None. Nothing else is accepted.
    `veto(file_id, raw)` keeps a veto if its signature is right."""
    async def handle(reader, writer):
        try:
            while True:
                operation, file_id, number = REQUEST.unpack(await reader.readexactly(REQUEST.size))
                if operation == ASK:
                    await _reply(writer, store.answer(file_id, min(number, 1 << 40)))
                elif operation == FETCH:
                    await _reply(writer, store.answer(file_id, min(number, 1 << 40), CHUNK_LEVEL))
                elif operation == LIST:
                    await _reply(writer, store.paper(file_id, min(number, 1 << 40)))
                elif operation == VETO and number <= 1024:
                    await _reply(writer, b"ok" if veto(file_id, await reader.readexactly(number)) else b"")
                elif operation == STORE and (want := wanted(file_id)) and want[0] == number:
                    data = await asyncio.wait_for(reader.readexactly(number), 600)
                    kept = await asyncio.to_thread(store.put, file_id, data, want[1])
                    await _reply(writer, b"ok" if kept else b"")
                else:
                    return  # refuse by hanging up, before reading any upload
        except (asyncio.IncompleteReadError, ConnectionError, TimeoutError):
            pass
        finally:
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


async def chunk(link, file_id, size, root, number):
    """One verified chunk, or None if this node sent anything else."""
    length = min(CHUNK, size - number * CHUNK)
    content, path = proof.split(await link.call(FETCH, file_id, number), length)
    if len(content) != length:
        return None
    node = proof.root_of(content)[-1][0]
    return content if proof.climb(node, number, -(-size // CHUNK), path) == root else None


async def fetch(addresses, file_id, size, root):
    """The whole file, or None. Each chunk is checked alone, so damaged copies can still add up to a good one."""
    found = [None] * -(-size // CHUNK)
    for address in addresses:
        missing = [i for i, c in enumerate(found) if c is None]
        if not missing:
            break
        try:
            async with Link(address) as link:
                for i in missing:
                    found[i] = await chunk(link, file_id, size, root, i)
        except GONE:
            continue
    return None if None in found else b"".join(found)


async def paper(address, which):
    """A public paper as bytes, unchecked, or None."""
    parts = []
    try:
        async with Link(address) as link:
            while len(parts) < 256 and (part := await link.call(LIST, which, len(parts))):
                parts.append(part)
        return b"".join(parts)
    except GONE:
        return None


async def send(address, operation, file_id, data):
    """STORE or VETO. True if the node took it."""
    try:
        async with Link(address) as link:
            return await link.call(operation, file_id, len(data), data) == b"ok"
    except GONE:
        return False
