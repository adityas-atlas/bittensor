"""Register and open a fresh subnet on a local development chain, with bonded, registered hotkeys."""
import asyncio
from types import SimpleNamespace

import bittensor as bt
from bittensor.keyfiles import Keypair

ENDPOINT = "ws://127.0.0.1:9944"
FUNDS = 5_000 * 10**9
BOND = 5  # alpha; must exceed one bounty, about 2.5 alpha at this round length
STAKE = {"validator": 300 * 10**9, "miner": 100 * 10**9}  # light, or a new subnet's shallow pool runs dry


def wallet(name):
    """Development keys only: they are derived from a public phrase."""
    cold = Keypair.create_from_uri("//Alice" if name == "owner" else f"//graft-{name}")
    return SimpleNamespace(coldkey=cold, coldkeypub=Keypair(ss58_address=cold.ss58_address),
                           hotkey=Keypair.create_from_uri(f"//graft-{name}//hot"))


def connect():
    return bt.Client(ENDPOINT, fallback_endpoints=[], archive_endpoints=[])


async def create(client, validators, miners):
    owner = wallet("owner")
    if str(await client.query(bt.storage.Sudo.Key)) != owner.coldkey.ss58_address:
        raise SystemExit("refusing to run: this is not a development chain owned by the Alice test key")

    async def send(call, who=owner, root=False):
        call = bt.calls.Sudo.sudo(call=await client.compose(call)) if root else call
        # Registrations are encrypted to a key that lives three blocks: 36 s on testnet, under a second
        # here. "Invalid" means the key expired before inclusion, so sealing again is safe.
        for _ in range(8):
            result = await client.submit_call(call, who)
            if result.success or getattr(result.error, "name", None) != "Invalid":
                break
        result.raise_for_failure()

    admin, sub = bt.calls.AdminUtils, bt.calls.SubtensorModule
    await send(admin.sudo_set_network_rate_limit(rate_limit=0), root=True)
    await send(admin.sudo_set_tx_rate_limit(tx_rate_limit=0), root=True)
    await send(sub.register_network(hotkey=owner.hotkey.ss58_address))
    netuid = max(s.netuid for s in await client.subnets.all())
    settings = [
        admin.sudo_set_owner_hparam_rate_limit(epochs=0),
        admin.sudo_set_admin_freeze_window(window=0),
        admin.sudo_set_weights_set_rate_limit(netuid=netuid, weights_set_rate_limit=0),
        admin.sudo_set_min_allowed_weights(netuid=netuid, min_allowed_weights=0),
        # Bonds drain with any earnings, validator dividends included. Slow that before anyone bonds:
        # a broken author must then earn 50 times the bond to get it back. The chain forbids zero.
        admin.sudo_set_collateral_drain_ratio(netuid=netuid, drain_ratio={"bits": 2**64 // 50}),
        # Local only: this machine cannot reach drand, which weight commit-reveal needs.
        admin.sudo_set_commit_reveal_weights_enabled(netuid=netuid, enabled=False),
        admin.sudo_set_network_registration_allowed(netuid=netuid, registration_allowed=True)]
    wrapped = [await client.compose(bt.calls.Sudo.sudo(call=await client.compose(c))) for c in settings]
    names = [*validators, *miners]
    funding = [await client.compose(bt.calls.Balances.transfer_keep_alive(
        dest=wallet(n).coldkey.ss58_address, value=FUNDS)) for n in names]
    await send(bt.calls.Utility.batch_all(calls=wrapped + funding))
    await send(sub.start_call(netuid=netuid))

    async def join(name):
        w = wallet(name)
        hotkey = w.hotkey.ss58_address
        await send(sub.register_limit(netuid=netuid, hotkey=hotkey, limit_price=100 * 10**9), w)
        if name in validators or miners[name]:
            amount = STAKE["validator" if name in validators else "miner"]
            await send(sub.add_stake(hotkey=hotkey, netuid=netuid, amount_staked=amount), w)
        if miners.get(name):
            # Lock from stake, not from TAO: the chain prices a direct purchase at the moving price,
            # which is still zero on a new subnet, and answers "Not enough liquidity".
            await send(sub.add_collateral(netuid=netuid, hotkey=hotkey, alpha=(BOND + 1) * 10**9,
                                          limit_price=10**12), w)
            await send(sub.set_min_collateral(netuid=netuid, hotkey=hotkey, min_locked=BOND * 10**9), w)

    await asyncio.gather(*(join(n) for n in names))
    return netuid
