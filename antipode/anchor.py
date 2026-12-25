"""The stopwatch. Runs where the validator (or the customer) knows it stands, never on a miner."""
import asyncio
import hmac
import json
import secrets
import time

from . import proof
from .node import ASK, CHUNK, GONE, Link, chunk

ASKS = 40
LINE = 1 << 22


async def measure(address, file_id, size, root, asks=ASKS):
    """Times random pieces, then restores one random chunk as a customer would.

    {"start": unix time of the first ask, "ms": [per piece, None if wrong or missing], "restore": ms or None}
    """
    pieces, result = size // proof.PIECE, {"start": time.time(), "ms": [], "restore": None}

    def since(start):
        return round((time.perf_counter_ns() - start) / 1e6, 3)
    try:
        async with Link(address, timeout=5) as link:
            for _ in range(asks):
                index = secrets.randbelow(pieces)  # chosen here and now, so nobody can fetch it in advance
                start = time.perf_counter_ns()
                body = await link.call(ASK, file_id, index)
                spent = since(start)
                piece, path = proof.split(body, proof.PIECE)
                right = len(piece) == proof.PIECE and proof.climb(proof.leaf(piece), index, pieces, path) == root
                result["ms"].append(spent if right else None)
            start = time.perf_counter_ns()
            if await chunk(link, file_id, size, root, secrets.randbelow(-(-size // CHUNK))):
                result["restore"] = since(start)
    except GONE:
        pass
    result["ms"] += [None] * (asks - len(result["ms"]))
    return result


def _mac(secret, *parts):
    return hmac.new(secret, b"\0".join(parts), "sha256").hexdigest().encode()


async def serve(secret, host, port, together=16):
    """Measures for whoever knows the secret. Replies are bound to the request, so they cannot be replayed."""
    gate = asyncio.Semaphore(together)  # more at once would slow the clock and punish honest miners

    async def one(host, port, file_id, size, root, asks):
        async with gate:
            return await measure((host, port), bytes.fromhex(file_id), size, bytes.fromhex(root), asks)

    async def handle(reader, writer):
        try:
            request, mac = (await reader.readline()).strip().rsplit(b" ", 1)
            if hmac.compare_digest(mac, _mac(secret, b"ask", request)):
                answer = json.dumps(await asyncio.gather(*(one(*t) for t in json.loads(request)["targets"]))).encode()
                writer.write(answer + b" " + _mac(secret, b"answer", request, answer) + b"\n")
                await writer.drain()
        except (ValueError, OSError):
            pass  # not from us
        finally:
            writer.close()
    return await asyncio.start_server(handle, host, port, limit=LINE)


async def remote(address, secret, targets):
    """Ask an anchor to time `targets`: [host, port, file id, size, root, asks], ids and roots in hex."""
    request = json.dumps({"nonce": secrets.token_hex(16), "targets": targets}).encode()
    reader, writer = await asyncio.open_connection(*address, limit=LINE)
    try:
        writer.write(request + b" " + _mac(secret, b"ask", request) + b"\n")
        answer, mac = (await asyncio.wait_for(reader.readline(), 600)).strip().rsplit(b" ", 1)
    except ValueError as e:
        raise ConnectionError("anchor hung up: wrong secret?") from e
    finally:
        writer.close()
    if not hmac.compare_digest(mac, _mac(secret, b"answer", request, answer)):
        raise ConnectionError("anchor answer is not authentic")
    return json.loads(answer)
