import asyncio
import json
import secrets
from types import SimpleNamespace

import pytest
from bittensor.keyfiles import Keypair

from antipode import cli, client, miner, rules, vault
from antipode.chain import Chain, Network
from antipode.desk import Desk
from antipode.log import BadLog, File, digest, head, key_from, public, signed
from antipode.node import Store, serve
from antipode.proof import root_of
from antipode.rules import BUDGET, Miner, distances, drawn_at, ranking, verdict, weights
from antipode.validator import Auditor, signed_line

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
    return {"start": 1, "ms": [ms] * asks, "restore": 50.0, "stuck": False}


def clock_for(behave):
    async def clock(region, targets):
        return [behave(region, t[2], t[3], t[6]) for t in targets]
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
    assert "piece 40 of 40" in verdict({**ok(40), "ms": [3.0] * 39 + [None]}, limit)  # one wrong byte is no hiccup
    assert "first answer late" in verdict({**ok(40), "ms": [90.0] + [3.0] * 39}, limit)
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
        calls.append(region)
        return {**ok(asks), "restore": None} if hotkey == bad else ok(asks)
    asyncio.run(Auditor(NET, clock_for(behave)).round(w))
    assert sorted(calls) == ["eu", "eu", "us", "us"]


def test_a_blind_validator_stays_silent():
    async def clock(region, targets):
        raise ConnectionError
    with pytest.raises(ConnectionError):
        asyncio.run(Auditor(NET, clock).round(world()))


def test_a_stalling_miner_is_not_waited_for_all_day():
    w, asked = world(files=200, each=2), []

    def behave(region, hotkey, _, asks):
        if hotkey == "eu0":
            asked.append(1)
            return {"start": 1, "ms": [None] * asks, "restore": None, "stuck": True}
        return ok(asks)
    receipts, _ = asyncio.run(Auditor(NET, clock_for(behave)).round(w))
    assert all(r["hotkey"] for r in receipts) and len(asked) <= 64


def test_stand_ins_step_forward_one_at_a_time(tmp_path):
    w = world(files=1)
    f = next(iter(w.files.values()))
    line = order(w, f, "eu")
    keepers = {h: miner.Keeper(tmp_path / h, h, NET) for h in line}

    def holding(now, *reports):
        for k in keepers.values():
            k.hear([(stake, number, {(f.id, h) for h in refused}) for stake, number, refused in reports], now)
        return [h for h in line if keepers[h].is_mine(f, w, "eu")]
    assert holding(1, (1, 1, line)) == line[:2]
    assert holding(1, (1, 1, line)) == line[:2]  # looking twice does not count twice
    assert holding(2, (1, 2, line[:1])) == line[:2]
    assert holding(4, (1, 4, [])) == line[:2]
    assert holding(5, (1, 5, [])) == line[:1]


def test_one_small_validator_decides_nothing(tmp_path):
    w = world(files=1)
    f = next(iter(w.files.values()))
    first, second = order(w, f, "eu")[:2]
    k = miner.Keeper(tmp_path, second, NET)
    bad = {(f.id, first)}
    k.hear([(1, 5, bad), (99, 4, set())], 5)  # the first to publish is not a majority of one
    assert not k.is_mine(f, w, "eu")
    k.hear([(99, 5, bad), (1, 10**12, set())], 5)  # and a report from the future silences nobody
    assert k.is_mine(f, w, "eu")
    k.hear([(99, 6, bad), (1, 10**12, set())], 6)
    assert k.failing[f.id, first] == (6, 2)


def test_a_living_file_is_dropped_only_when_someone_better_gives_it_back(tmp_path):
    """Restarts change the order. If everyone dropped first and fetched later, the file would be gone."""
    data = secrets.token_bytes(MB)
    root = root_of(data)[-1][0]
    f = File("ab" * 32, MB, root.hex(), "o", "g", 10, born=10, until=99)
    keys = {k.ss58_address: k for k in (Keypair.create_from_uri(f"//{n}") for n in range(2))}

    async def main():
        stores = {h: Store(tmp_path / h) for h in keys}
        servers = {h: await serve(stores[h], lambda _: None, "127.0.0.1", 0, key=keys[h]) for h in keys}
        w = SimpleNamespace(files={f.id: f}, hashes={11: "x"}, miners={
            h: Miner(h, "eu", ("127.0.0.1", s.sockets[0].getsockname()[1]), 5) for h, s in servers.items()})
        first, second = order(w, f, "eu")
        stores[second].put(bytes.fromhex(f.id), data, root)
        keepers = {h: miner.Keeper(tmp_path / h, h, NET) for h in keys}
        await keepers[second].look(w)
        assert stores[second].ids()  # the first does not have it yet
        await keepers[first].look(w)
        assert stores[first].ids()
        await keepers[second].look(w)
        assert not stores[second].ids()
        w.files = {}
        await keepers[first].look(w)
        assert stores[first].ids()  # an audit of this round may still ask for it
        keepers[first].round += 1
        await keepers[first].look(w)
        assert not stores[first].ids()
        for s in servers.values():
            s.close()
    asyncio.run(main())


def test_what_receipts_prove():
    near, pairs = distances([{"region": "eu", "ms": [4.0] * 40}, {"region": "us", "ms": [6.0] * 39 + [80.0]}], REGIONS)
    assert near["eu"]["km"] == pytest.approx(599.6, abs=0.1) and 0.84 < near["eu"]["share"] < 0.85
    assert near["us"]["on_time"] == 39 and near["us"]["ms"] == 6.0
    assert 4500 < pairs[0]["gap_km"] < 5000


def test_a_copy_that_moved_is_not_reported_as_two(tmp_path, capsys):
    path, wallet = tmp_path / "receipts.jsonl", SimpleNamespace(hotkey=Keypair.create_from_uri("//v"))

    def receipt(region, there):
        return {"file": "f", "region": region, "hotkey": "m" if there else None, "ms": [4.0] * 40 if there else [],
                "start": 0, "restore": None, "refused": []}
    lines = [signed_line(wallet, n, n * 10, [receipt("eu", eu), receipt("us", us)])
             for n, eu, us in ((1, True, False), (2, False, True))]
    path.write_text("\n".join(lines + lines[:1] * 50))  # copies of a line add nothing
    (tmp_path / "n.json").write_text(json.dumps(
        {"netuid": 1, "round_blocks": 10, "operator": "", "pay_per_mib": 1, "regions": REGIONS}))
    args = SimpleNamespace(receipts=path, by=None, id="f", network=tmp_path / "n.json")
    asyncio.run(cli.report(args))
    said = capsys.readouterr().out
    assert "0 of 2 rounds" in said and "eu: NO COPY PROVED" in said and "separate" not in said
    other = SimpleNamespace(hotkey=Keypair.create_from_uri("//stranger"))
    path.write_text("\n".join([*lines, signed_line(other, 3, 30, [receipt("eu", True)])]))
    with pytest.raises(SystemExit, match="several signers"):
        asyncio.run(cli.report(args))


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


class FakeChain(Chain):
    """The real Chain on a stage: commitments and blocks come from a dictionary."""
    def __init__(self, tmp_path, said=None, now=60, **kw):
        path = tmp_path / "net.json"
        path.write_text(json.dumps({"netuid": 1, "round_blocks": 10, "operator": "http://127.0.0.1:9", "local": True,
                                    "pay_per_mib": 1, "regions": REGIONS}))
        super().__init__(self, Network(path), **kw)
        self.now, self.words, self.committed, self.subnets = now, said or {}, [], self

    async def block(self):
        return self.now

    async def at(self, _):
        return self

    async def metagraph(self, *_, **__):
        class Graph(list):
            owner_hotkey = "owner"
        return Graph(SimpleNamespace(hotkey=h, block_at_registration=1, validator_permit=False) for h in self.words)

    async def said(self, _, hotkey):
        tag, *words = self.words.get(hotkey, "x").split()
        return tag, words, self.now - 1

    async def _hash(self, block):
        return str(block)

    async def wait(self, _):
        return self.now

    async def commit(self, _, text):
        self.committed.append(text)
        self.words["owner"] = text


def test_a_customer_gets_files_back_whatever_operator_and_miners_say(tmp_path, monkeypatch):
    kits = tmp_path / "kits"
    client.create(kits, 100)
    live, offline = client.read_kit(kits / "live.json"), client.read_kit(kits / "recovery.json")
    sealed = vault.seal(b"\x04name" + b"payroll", bytes.fromhex(live["lock"]))
    root = root_of(sealed)[-1][0]
    owner = client.owner_key(live)
    body = {"size": len(sealed), "root": root.hex(), "owner": public(owner), "guard": live["guard_public"], "hold": 100}
    i = digest(body)
    entries = [{"block": 10, "until": 5000, "ask": signed(owner, {"op": "store", **body})},
               {"block": 20, "ask": signed(owner, {"op": "delete", "id": i, "at": 20})}]
    honest, liar = Store(tmp_path / "honest"), Store(tmp_path / "liar")
    honest.put(bytes.fromhex(i), sealed, root)
    (honest.folder / "log.json").write_text(json.dumps([entries, [0, 0]]))
    lies = ["[]", "[[]]", "{}", "[" * 100_000, "[[null, 5, {}]]", json.dumps([entries[:1] * 9, []])]
    replies = [None, [], {"a": 1}, [None], entries[:1]]  # None: the operator is dead

    def operator(url, *_):
        if operator.reply is None:
            raise OSError("dead")
        return operator.reply
    monkeypatch.setattr("antipode.chain.get", operator)

    async def main():
        async with await serve(honest, lambda _: None, "127.0.0.1", 0) as a, \
                await serve(liar, lambda _: None, "127.0.0.1", 0) as b:
            nodes = {h: f"ap1 eu 127.0.0.1 {s.sockets[0].getsockname()[1]}" for h, s in (("a", a), ("b", b))}
            cases = [(lie, None, f"ap1 2 {head(entries)}", 60) for lie in lies]
            cases += [("[]", reply, f"ap1 2 {head(entries)}", 60) for reply in replies]
            cases += [("[]", None, said, 60) for said in ("ap1 x y", "ap1 0 y", "ap1 9 y", "ap1 2 wrong", "x")]
            cases += [("[]", None, f"ap1 2 {head(entries)}", 9000)]  # long after the deletion: a direct veto saved it
            for lie, operator.reply, said, now in cases:
                (liar.folder / "log.json").write_text(lie)
                seen = await FakeChain(tmp_path, nodes | {"owner": said}, now, rescue=True).look()
                assert [f.id for f in client.mine(seen, offline)] == [i], (lie[:20], said, now)
                assert await client.restore(seen, offline, i) == ("name", b"payroll")
            operator.reply = entries  # a node, unlike a customer, believes only what the chain confirms
            miner_view = FakeChain(tmp_path, nodes | {"owner": f"ap1 2 {head(entries)}"})
            assert (await miner_view.look()).files[i].gone == 120
            miner_view.words["owner"] = "ap1 3 wrong"
            assert i in (await miner_view.look()).files  # and keeps the last good list
    asyncio.run(main())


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
    for bad in (ask(2 * MB), ask(-5), ask(1), ask(MB, hold=-1), {**ask(MB), "size": 2 * MB}, ask(MB + 1024)):
        with pytest.raises(BadLog):
            desk.request(bad)
    with pytest.raises(BadLog, match="operator"):
        desk.request({"op": "renew", "id": "00"})
    chain = FakeChain(tmp_path, {"owner": "x"}, 10)
    desk.waiting.append(signed(key, {"op": "delete", "id": "00" * 32, "at": 1}))  # became impossible while waiting
    asyncio.run(desk.publish(chain, None))
    assert [e["ask"]["op"] for e in desk.entries] == ["store"]
    assert chain.committed == [f"ap1 1 {head(desk.entries)}"]
    asyncio.run(desk.publish(chain, None))
    assert len(chain.committed) == 1  # nothing new, nothing sent
    customers.write_text(json.dumps({public(key): {"bytes": 3 * MB, "until": 500}}))
    chain.now = 12
    asyncio.run(desk.publish(chain, None))
    assert len(chain.committed) == 2 and next(iter(desk.book.files.values())).until == 500


def test_entries_that_were_written_but_never_committed_get_a_new_date(tmp_path):
    key, customers = key_from(b"c", b"owner"), tmp_path / "customers.json"
    customers.write_text(json.dumps({public(key): {"bytes": MB, "until": 900}}))
    body = {"size": MB, "root": "00" * 32, "owner": public(key), "guard": public(key), "hold": 5}
    desk = Desk(tmp_path, customers)
    desk.request(signed(key, {"op": "store", **body}))
    chain = FakeChain(tmp_path, {"owner": "x"}, 10)

    async def crash(*_):
        raise ConnectionError
    chain.commit, works = crash, chain.commit
    with pytest.raises(ConnectionError):
        asyncio.run(desk.publish(chain, None))
    chain.commit, chain.now = works, 400
    again = Desk(tmp_path, customers)
    asyncio.run(again.publish(chain, None))
    assert [e["block"] for e in again.entries] == [400] and chain.committed == [f"ap1 1 {head(again.entries)}"]
