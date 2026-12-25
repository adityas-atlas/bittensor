"""The stopwatch. Runs where the validator (or the customer) knows it stands, never on a miner."""
import asyncio
import hmac
import json
import secrets
import time

from bittensor.keyfiles import Keypair

from . import proof
from .node import ASK, CHUNK, GONE, HELLO, Link, Missing, chunk, greeting

ASKS = 40
DEADLINE = 10  # seconds for one file. A miner that stalls must not hold up the others
LINE = 1 << 22


async def measure(address, hotkey, file_id, size, root, asks=ASKS):
    """Times random pieces, then restores one random chunk as a customer would. Stops at the first wrong piece.

    {"start": unix time of the first ask, "ms": [per piece, None if wrong or missing], "restore": ms or None,
     "stuck": it hung up or used up all its time}
    """
    pieces, result = size // proof.PIECE, {"start": time.time(), "ms": [], "restore": None, "stuck": False}

    def since(start):
        return round((time.perf_counter_ns() - start) / 1e6, 3)
    try:
        async with asyncio.timeout(DEADLINE), Link(address, timeout=2) as link:
            nonce = secrets.token_bytes(32)
            if not Keypair(ss58_address=hotkey).verify(greeting(nonce), await link.call(HELLO, nonce, 0)):
                raise ConnectionError("someone else's node")
            for _ in range(asks):
                index = secrets.randbelow(pieces)  # chosen here and now, so nobody can fetch it in advance
                start = time.perf_counter_ns()
                body = await link.call(ASK, file_id, index)
                spent = since(start)
                piece, path = proof.split(body, proof.PIECE)
                if len(piece) != proof.PIECE or proof.climb(proof.leaf(piece), index, pieces, path) != root:
                    break
                result["ms"].append(spent)
            else:
                start = time.perf_counter_ns()
                link.timeout = DEADLINE
                if await chunk(link, file_id, size, root, secrets.randbelow(-(-size // CHUNK))):
                    result["restore"] = since(start)
    except Missing:
        pass
    except (*GONE, ValueError):
        result["stuck"] = True
    result["ms"] += [None] * (asks - len(result["ms"]))
    return result


def _mac(secret, *parts):
    return hmac.new(secret, b"\0".join(parts), "sha256").hexdigest().encode()


async def serve(secret, host, port, together=16):
    """Measures for whoever knows the secret. Replies are bound to the request, so they cannot be replayed."""
    gate = asyncio.Semaphore(together)  # more at once would slow the clock and punish honest miners

    async def one(host, port, hotkey, file_id, size, root, asks):
        async with gate:
            return await measure((host, port), hotkey, bytes.fromhex(file_id), size, bytes.fromhex(root), asks)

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
    """Ask an anchor to time `targets`: [host, port, hotkey, file id, size, root, asks], ids and roots in hex."""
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
