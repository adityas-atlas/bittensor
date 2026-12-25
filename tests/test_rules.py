import asyncio
import json
from types import SimpleNamespace

import pytest

from antipode import miner, rules
from antipode.chain import Network
from antipode.desk import Desk
from antipode.log import BadLog, File, digest, head, key_from, public, replay, signed
from antipode.rules import BUDGET, Miner, distances, drawn_at, ranking, verdict, weights
from antipode.validator import Auditor

REGIONS = {"eu": {"at": [50.1, 8.7], "limit_ms": 15}, "us": {"at": [39.0, -77.5], "limit_ms": 15}}
NET = SimpleNamespace(regions=REGIONS, pay=1000)
MB = 1 << 20


def world(files=3, each=4, joined=5):
    fs = [File(f"{i:064x}", MB, "00" * 32, "o", "g", 10, born=10, until=99) for i in range(files)]
    ms = {f"{r}{i}": Miner(f"{r}{i}", r, ("1.1.1.1", i), joined) for r in REGIONS for i in range(each)}
    return SimpleNamespace(files={f.id: f for f in fs}, miners=ms, hashes={b: f"0x{b}" for b in range(200)})


def order(w, file, region):
    return [m.hotkey for m in ranking(file, region, w.miners.values(), w.hashes)]


def ok(asks, ms=3.0):
    return {"start": 1, "ms": [ms] * asks, "restore": 50.0}


def clock_for(behave):
    async def clock(region, targets):
        return [behave(region, f"{region}{t[1]}", t[2], t[5]) for t in targets]
    return clock


def test_newcomers_cannot_push_anyone_out():
    w = world(files=40)
    before = {f: order(w, f, "eu") for f in w.files.values()}
    w.miners |= {f"new{i}": Miner(f"new{i}", "eu", ("1.1.1.1", 9), 50) for i in range(30)}
    for f, was in before.items():
        assert order(w, f, "eu")[:4] == was
    late = File("f" * 64, MB, "", "o", "g", 10, born=60, until=99)
    assert drawn_at(late, w.miners["new1"]) == 61
    assert len({order(w, f, "eu")[0] for f in w.files.values()}) == 4  # work is spread


def test_verdicts():
    limit = 15
    assert verdict(ok(40), limit) is None
    assert verdict({**ok(40), "ms": [3.0] * 36 + [90.0] * 4}, limit) is None
    assert "answers over" in verdict({**ok(40), "ms": [3.0] * 35 + [90.0] * 5}, limit)
    assert "1 of 40" in verdict({**ok(40), "ms": [3.0] * 39 + [None]}, limit)  # one wrong byte is never a hiccup
    assert "does not give" in verdict({**ok(40), "restore": None}, limit)
    assert "does not give" in verdict({**ok(40), "restore": rules.RESTORE_MS + 1}, limit)


def test_pay_is_per_byte_so_names_do_not_matter_and_junk_is_capped():
    assert weights([("a", 2 * MB), ("a", MB)], 100) == {"a": 300}
    assert sum(weights([("a", MB), ("b", MB)], 100).values()) == sum(weights([("a", 2 * MB)], 100).values())
    assert sum(weights([("a", 900 * MB), ("b", 900 * MB)], 1000).values()) <= BUDGET


def test_the_next_in_line_is_paid_in_the_same_round():
    w = world(files=1)
    f = next(iter(w.files.values()))
    first, second = order(w, f, "eu")[:2]

    def behave(region, hotkey, _, asks):
        return {**ok(asks), "restore": None} if hotkey == first else ok(asks)
    receipts, pay = asyncio.run(Auditor(NET, clock_for(behave)).round(w))
    eu, us = receipts
    assert eu["hotkey"] == second and eu["refused"] == [[first, "answers questions but does not give the file back"]]
    assert us["hotkey"] == order(w, f, "us")[0] and us["refused"] == []
    assert pay == {second: 1000, us["hotkey"]: 1000}


def test_every_region_is_timed_again_after_a_change():
    """Otherwise one copy could be carried from region to region between the first and the second attempt."""
    w = world(files=1)
    f = next(iter(w.files.values()))
    bad, calls = order(w, f, "eu")[0], []

    def behave(region, hotkey, _, asks):
        if asks > 1:
            calls.append(region)
        return {**ok(asks), "restore": None} if hotkey == bad else ok(asks)
    asyncio.run(Auditor(NET, clock_for(behave)).round(w))
    assert sorted(calls) == ["eu", "eu", "us", "us"]


def test_a_blind_validator_stays_silent():
    async def clock(region, targets):
        raise ConnectionError
    with pytest.raises(ConnectionError):
        asyncio.run(Auditor(NET, clock).round(world()))


def test_stand_ins_step_forward_one_at_a_time(tmp_path):
    w = world(files=1)
    f = next(iter(w.files.values()))
    line = order(w, f, "eu")
    keepers = {h: miner.Keeper(tmp_path / h, h, NET) for h in line}

    def holding():
        return [h for h in line if keepers[h].is_mine(f, w, "eu")]

    def report(number, refused, stake=1):
        return stake, number, {(f.id, h) for h in refused}
    assert holding() == line[:1]
    for number, refused, expected in [(1, line, line[:2]), (2, [line[0]], line[:2]), (3, [], line[:2]),
                                      (4, [], line[:2]), (5, [], line[:1])]:
        for k in keepers.values():
            k.hear([report(number, refused)])
        assert holding() == expected, number
    for k in keepers.values():  # a small validator cannot call anyone out alone
        k.hear([report(6, line, stake=1), report(6, [], stake=9)])
    assert holding() == line[:1]


def test_what_receipts_prove():
    near, pairs = distances([{"region": "eu", "ms": [4.0] * 40}, {"region": "us", "ms": [6.0] * 39 + [80.0]}], REGIONS)
    assert near["eu"]["km"] == pytest.approx(599.6, abs=0.1) and near["eu"]["share"] > 0.89
    assert near["us"]["on_time"] == 39 and near["us"]["ms"] == 6.0
    assert 4500 < pairs[0]["gap_km"] < 5000


def test_network_refuses_regions_one_copy_could_serve(tmp_path):
    cfg = {"netuid": 1, "round_blocks": 10, "operator": "http://x", "pay_per_mib": 1, "regions": REGIONS}
    path = tmp_path / "n.json"
    path.write_text(json.dumps(cfg))
    net = Network(path)
    assert net.address("8.8.8.8", "7000") == ("8.8.8.8", 7000)
    assert not any(net.address(*a) for a in [("127.0.0.1", 1), ("10.0.0.5", 1), ("evil.example", 1), ("8.8.8.8", "x")])
    path.write_text(json.dumps(cfg | {"regions": {"eu": REGIONS["eu"], "us": {**REGIONS["us"], "limit_ms": 40}}}))
    with pytest.raises(SystemExit, match="too close"):
        Network(path)


def test_the_operator_admits_only_paid_files_and_extends_paid_time(tmp_path):
    key, customers = key_from(b"c", b"owner"), tmp_path / "customers.json"

    def ask(size, hold=5):
        return signed(key, {"op": "store", "size": size, "root": f"{size:064x}", "owner": public(key),
                            "guard": public(key), "hold": hold})
    customers.write_text("{}")
    desk = Desk(tmp_path / "desk", customers)
    with pytest.raises(BadLog, match="paid"):
        desk.request(ask(MB))
    customers.write_text(json.dumps({public(key): {"bytes": 3 * MB, "until": 50}}))
    desk.request(ask(2 * MB))
    for bad in (ask(2 * MB), ask(-5), ask(1, hold=-1), {**ask(1), "size": 2}, ask(MB + 1)):
        with pytest.raises(BadLog):
            desk.request(bad)
    with pytest.raises(BadLog, match="operator"):
        desk.request({"op": "renew", "id": "00"})
    said = []

    async def publish(count, block):
        async def at(_):
            return SimpleNamespace(subnets=SimpleNamespace(metagraph=metagraph))

        async def metagraph(*_, **__):
            return None

        async def commit(_, text):
            said.append(text)

        async def answer(value):
            return value
        chain = SimpleNamespace(client=SimpleNamespace(at=at, block=lambda: answer(block)), net=SimpleNamespace(netuid=1),
                                head=lambda *_: answer((count, "", block - 1)), wait=lambda _: answer(block), commit=commit)
        await desk.publish(chain, None)
    file_id = digest({k: ask(2 * MB)[k] for k in ("size", "root", "owner", "guard", "hold")})
    desk.waiting.append(signed(key, {"op": "delete", "id": "00"}))  # became impossible while waiting
    asyncio.run(publish(0, 10))
    assert [e["ask"]["op"] for e in desk.entries] == ["store"] and file_id in replay(desk.entries)
    assert said == [f"ap1 1 {head(desk.entries)}"]
    asyncio.run(publish(1, 11))
    assert len(said) == 1  # nothing new, nothing sent
    customers.write_text(json.dumps({public(key): {"bytes": 3 * MB, "until": 500}}))
    asyncio.run(publish(1, 12))
    assert len(said) == 2 and next(iter(replay(desk.entries).values())).until == 500
