"""The public list of files: an append only log. Its head is committed on chain.

The operator admits files that were paid for. It cannot invent, change or remove an entry: customers sign
what concerns them, and every reader compares the log with the head on chain.
"""
import json
import re
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .proof import PIECE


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
    except (InvalidSignature, ValueError, KeyError, TypeError) as e:
        raise BadLog(f"signature on {body.get('op')} is wrong") from e


class BadLog(Exception):
    """An entry breaks the rules. Readers keep the last good list: a tampered one must not decide what is deleted."""


SMALLEST = 1 << 20  # bytes. In a tiny file a cheat could guess which piece will be asked for
LONGEST_HOLD = 90 * 7200  # blocks, 90 days. Without a limit one payment would earn for ever
SLACK = 100  # blocks an entry may be older than the moment a reader first sees it
FIELDS = "size", "root", "owner", "guard", "hold"


def _is_key(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


def _number(value):
    return type(value) is int and 0 <= value < 1 << 48


def shape(entry):
    """Raises BadLog unless every field has the right type and range. What passes is safe to calculate with."""
    try:
        ask, op = entry["ask"], entry["ask"]["op"]
        good = _number(entry["block"]) and (op not in ("store", "renew") or _number(entry["until"]))
        if op == "store":
            good = (good and all(_is_key(ask[k]) for k in ("root", "owner", "guard"))
                    and _number(ask["size"]) and ask["size"] >= SMALLEST and ask["size"] % PIECE == 0
                    and _number(ask["hold"]) and 0 < ask["hold"] <= LONGEST_HOLD)
        else:
            good = (good and op in ("renew", "delete", "veto") and _is_key(ask["id"])
                    and (op == "renew" or _number(ask["at"])))
    except (KeyError, TypeError) as e:
        raise BadLog("malformed entry") from e
    if not good:
        raise BadLog("malformed entry")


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
    guarded: bool = False  # the guard has spoken: from then on the owner key cannot delete
    spoken: int = -1  # "at" of the guard's last word. Older ones are replays

    def alive(self, block):
        """Not paying also starts the hold, or an agent could erase a backup by cancelling a card."""
        end = self.until + self.hold
        return self.born <= block < (end if self.gone is None else min(end, self.gone))


def head(entries, start=""):
    for entry in entries:
        start = sha256(start.encode() + canonical(entry)).hexdigest()
    return start


def file_in(entry):
    """The File a store entry describes. Its id is the hash of what it says, so it cannot be a false one."""
    shape(entry)
    body = {k: entry["ask"][k] for k in FIELDS}
    return File(digest(body), **body, born=entry["block"], until=entry["until"])


class Book:
    """The files after some entries. Entry: {"block", "ask": the customer's signed request, "until": last paid
    block, for store and renew}."""

    def __init__(self, entries=()):
        self.files, self.last = {}, 0
        for entry in entries:
            self.add(entry)

    def copy(self):
        other = Book()
        other.files, other.last = {i: replace(f) for i, f in self.files.items()}, self.last
        return other

    def add(self, entry, seen=0):
        """Changes nothing if it raises BadLog. `seen`: when this reader first saw the entry, if it saw it late.
        The hold starts no earlier, or a hacked operator could date a deletion a month back and skip it."""
        shape(entry)
        block, ask, op = entry["block"], entry["ask"], entry["ask"]["op"]
        if block < self.last:
            raise BadLog("blocks go backwards")
        if op == "store":
            file = file_in(entry)
            check(ask, file.owner)
            if file.id in self.files:
                raise BadLog("file listed twice")
            self.files[file.id] = file
        else:
            if not (file := self.files.get(ask["id"])):
                raise BadLog(f"{op} for an unknown file")
            if op == "renew":
                file.until = max(file.until, entry["until"])
            elif op == "veto":  # also after the end: nodes may have kept the file thanks to a direct veto
                self._guard_speaks(file, ask)
                file.gone = None
            else:
                try:
                    self._guard_speaks(file, ask)
                except BadLog:
                    if file.guarded:
                        raise
                    check(ask, file.owner)
                    if file.gone is not None:
                        raise BadLog("already waiting for deletion") from None
                file.gone = max(block, seen) + file.hold
        self.last = block

    def _guard_speaks(self, file, ask):
        check(ask, file.guard)
        if ask["at"] <= file.spoken:
            raise BadLog("an old request, sent again")
        file.spoken, file.guarded = ask["at"], True

    def living(self, block, vetoes=()):
        """{id: File}. `vetoes`: {id: at} that guards sent straight to the nodes, around the operator."""
        files = {}
        for i, f in self.files.items():
            if i in vetoes and vetoes[i] > f.spoken:
                f = replace(f, gone=None, guarded=True, spoken=vetoes[i])
            if f.alive(block):
                files[i] = f
        return files


class Reader:
    """Follows the log. Accepts only what extends the part already seen and matches the head on chain.

    With a `path` it remembers across restarts, also when it first saw each entry.
    """

    def __init__(self, path=None):
        self.path = path and Path(path)
        self.entries, self.seen = json.loads(self.path.read_text()) if self.path and self.path.exists() else ([], [])
        self.head, self.book = head(self.entries), Book()
        for entry, seen in zip(self.entries, self.seen, strict=True):
            self.book.add(entry, seen)

    def vetoes(self):
        """{file id: at} of the direct vetoes on disk. The node checked each signature before writing it."""
        found = self.path.parent.glob("veto-*.json") if self.path else ()
        return {(v := json.loads(p.read_text()))["id"]: v["at"] for p in found}

    def files(self, block):
        """Living files. Leaves the guards' keys where the node can check a veto against them."""
        if self.path:
            write(self.path.parent / "guards.json", {i: f.guard for i, f in self.book.files.items()})
        return self.book.living(block, self.vetoes())

    def update(self, entries, on_chain, committed, now):
        """`on_chain` is (count, head), committed at block `committed`. `now` is the block of this look."""
        count, expected = on_chain
        if type(entries) is not list or len(entries) < count:
            raise BadLog("the log is shorter than the chain says")
        fresh = entries[len(self.entries):count]
        if head(fresh, self.head) != expected:
            raise BadLog("the log does not match the chain")
        # Someone who reads for the first time has nothing to lose yet and needs the dates everybody else uses.
        first, book = not self.entries, self.book.copy()
        seen = []
        for entry in fresh:
            shape(entry)
            if entry["block"] > committed:
                raise BadLog("entry dated after its commitment")
            seen.append(0 if first or now - entry["block"] <= SLACK else now)
            book.add(entry, seen[-1])
        if fresh:
            self.entries, self.seen = self.entries + fresh, self.seen + seen
            self.head, self.book = expected, book
            if self.path:
                write(self.path, [self.entries, self.seen])
