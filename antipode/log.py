"""The public list of files: an append only log. Its head is committed on chain.

The operator admits files that were paid for. It cannot invent, change or remove an entry: customers sign
what concerns them, and every reader compares the log with the head on chain.
"""
import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def write(path, value):
    """Whole or not at all, for files another process reads."""
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value))
    part.replace(path)


def digest(value):
    return sha256(canonical(value)).hexdigest()


def public(key):
    return key.public_key().public_bytes_raw().hex()


def key_from(secret, use):
    """Independent keys from one secret: b'owner' for daily use, b'guard' from a secret kept offline."""
    return Ed25519PrivateKey.from_private_bytes(sha256(b"antipode " + use + b"\0" + secret).digest())


def signed(key, body):
    return {**body, "sig": key.sign(b"antipode log\0" + canonical(body)).hex()}


def check(ask, key):
    """Raises BadLog unless `key` signed this request."""
    body = {k: v for k, v in ask.items() if k != "sig"}
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(
            bytes.fromhex(ask["sig"]), b"antipode log\0" + canonical(body))
    except (InvalidSignature, ValueError) as e:
        raise BadLog(f"signature on {body.get('op')} is wrong") from e


class BadLog(Exception):
    """The log breaks its own rules. Readers stop: a tampered list must not decide what gets deleted."""


@dataclass(eq=False)  # compared and hashed by identity
class File:
    """`size` in bytes, `hold` in blocks. `gone` is the block at which a requested deletion takes effect."""
    id: str
    size: int
    root: str
    owner: str
    guard: str
    hold: int
    born: int
    until: int
    gone: int | None = None
    by_guard: bool = False  # who asked for the deletion
    guarded: bool = False  # vetoed once: the owner key can no longer delete

    def alive(self, block):
        """Not paying also starts the hold, or an agent could erase a backup by cancelling a card."""
        end = self.until + self.hold
        return self.born <= block < min(end, self.gone or end)


def head(entries, start=""):
    for entry in entries:
        start = sha256(start.encode() + canonical(entry)).hexdigest()
    return start


def replay(entries, vetoed=()):
    """{id: File}. `vetoed`: files whose guard sent a veto directly, around the operator. It can only keep a file
    alive, and it never makes a valid log invalid.

    Entry: {"block", "ask": the customer's signed request, "until": last paid block, for store and renew}."""
    files, last = {}, 0
    for entry in entries:
        block, ask = entry["block"], entry["ask"]
        if block < last:
            raise BadLog("blocks go backwards")
        last, op = block, ask["op"]
        if op == "store":
            body = {k: ask[k] for k in ("size", "root", "owner", "guard", "hold")}
            check(ask, ask["owner"])
            if (file_id := digest(body)) in files:
                raise BadLog("file listed twice")
            files[file_id] = File(file_id, **body, born=block, until=entry["until"])
            continue
        file = files.get(ask.get("id"))
        if not file or not file.alive(block):
            raise BadLog(f"{op} for a file that is not there")
        if op == "renew":
            file.until = max(file.until, entry["until"])
        elif op == "delete":
            try:
                check(ask, file.guard)
                by_guard = True
            except BadLog:
                if file.guarded:  # after one veto only the guard can delete, or a thief would just ask again
                    raise
                check(ask, file.owner)
                by_guard = False
            if not file.gone or by_guard > file.by_guard:
                file.gone, file.by_guard = block + file.hold, by_guard
        elif op == "veto":
            check(ask, file.guard)
            file.gone, file.by_guard, file.guarded = None, False, True
        else:
            raise BadLog(f"unknown operation {op}")
    for file in files.values():
        if file.id in vetoed and not file.by_guard:
            file.gone, file.guarded = None, True
    return files


class Reader:
    """Follows the log. Accepts only what extends the part already seen and matches the head on chain.

    With a `path` it remembers across restarts, which the check against backdating needs.
    """

    def __init__(self, path=None):
        self.path = path and Path(path)
        saved = json.loads(self.path.read_text()) if self.path and self.path.exists() else [[], 0]
        self.entries, self.seen = saved
        self.head = head(self.entries)

    def vetoed(self):
        """Files with a direct veto on disk. The node checked each signature before writing it."""
        return {p.stem.removeprefix("veto-") for p in self.path.parent.glob("veto-*.json")} if self.path else set()

    def files(self, block):
        """Living files. Leaves the guards' keys where the node can check a veto against them."""
        files = {i: f for i, f in replay(self.entries, self.vetoed()).items() if f.alive(block)}
        if self.path:
            write(self.path.parent / "guards.json", {i: f.guard for i, f in files.items()})
        return files

    def update(self, entries, on_chain, block):
        """`on_chain` is (count, head) committed at some block; `block` is when that was."""
        count, expected = on_chain
        fresh = entries[len(self.entries):count]
        if len(entries) < count or head(fresh, self.head) != expected:
            raise BadLog("the log does not match the chain")
        # Without this the operator could date a deletion a week back and skip the hold.
        if any(not self.seen < e["block"] <= block for e in fresh):
            raise BadLog("entry dated before the last commitment or after this one")
        files = replay(self.entries + fresh)
        if fresh:
            self.entries, self.head, self.seen = self.entries + fresh, expected, block
            if self.path:
                write(self.path, [self.entries, self.seen])
        return files
