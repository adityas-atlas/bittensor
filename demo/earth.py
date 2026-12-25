"""A simulated Earth on one computer. Every connection crosses it at the speed real fibre manages.

Each machine has its own loopback address (127.0.0.x) and a place. A machine is reached through a gate that
sees who is calling and delays both directions by distance. Only this file is simulated: miners, anchors,
validators, the operator and the chain are the real programs.
"""
import asyncio
import math
import random

FIBRE_KM_PER_MS = 200
DETOUR = 1.4  # cables are not straight
PLACES = {"frankfurt": (50.1, 8.7), "amsterdam": (52.4, 4.9), "virginia": (39.0, -77.5), "new york": (40.7, -74.0),
          "singapore": (1.35, 103.8), "kuala lumpur": (3.1, 101.7), "london": (51.5, -0.1)}


def one_way_ms(a, b):
    (la, oa), (lb, ob) = (map(math.radians, PLACES[p]) for p in (a, b))
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((ob - oa) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h)) * DETOUR / FIBRE_KM_PER_MS + 0.2


async def _pipe(reader, writer, delay):
    queue, loop = asyncio.Queue(), asyncio.get_running_loop()

    async def out():
        while (item := await queue.get())[1]:
            await asyncio.sleep(max(0, item[0] - loop.time()))
            writer.write(item[1])
            await writer.drain()
        writer.close()
    task = asyncio.create_task(out())
    try:
        while data := await reader.read(1 << 16):
            queue.put_nowait((loop.time() + delay * random.uniform(1, 1.1) / 1000, data))
    except ConnectionError:
        pass
    queue.put_nowait((0, b""))
    await task


async def gate(port, place, inner, where):
    """Reach the machine at 127.0.0.1:inner, standing in `place`, through `port`. `where`: caller address -> place."""
    async def handle(reader, writer):
        try:
            r, w = await asyncio.open_connection("127.0.0.1", inner)
        except OSError:
            return writer.close()
        delay = one_way_ms(where.get(writer.get_extra_info("peername")[0], "london"), place)
        await asyncio.gather(_pipe(reader, w, delay), _pipe(r, writer, delay), return_exceptions=True)
    return await asyncio.start_server(handle, "127.0.0.1", port)
