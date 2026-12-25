"""What miners say on chain, and how a round of statements becomes verdicts.

A submission is hashed in the first half of a round and published in the second half, in 512 byte
channel commitments. No miner runs a server and no validator fetches a miner's URL.
"""
import base64
import difflib
import hashlib
import json
import zlib
from dataclasses import dataclass, field

from . import ledger
from .judge import Rejected, built, check_break, check_fix

CHUNK = 500
CHUNKS = 8
MAX_PLAIN = 64 * 1024
MAX_BREAKS = 8


def encode(payload):
    raw = zlib.compress(json.dumps(payload, separators=(",", ":")).encode(), 9)
    text = base64.b85encode(raw).decode()
    parts = [text[i:i + CHUNK] for i in range(0, len(text), CHUNK)]
    if len(parts) > CHUNKS:
        raise ValueError(f"submission needs {len(text)} characters, limit is {CHUNK * CHUNKS}")
    return parts


def decode(parts):
    """Hostile input: bounded decompression, any failure is a ValueError."""
    try:
        d = zlib.decompressobj()
        raw = d.decompress(base64.b85decode("".join(parts)), MAX_PLAIN)
        if not d.eof:
            raise ValueError("too large or truncated")
        payload = json.loads(raw)
    except (zlib.error, UnicodeDecodeError, RecursionError) as e:
        raise ValueError("undecodable") from e
    if not isinstance(payload, dict):
        raise ValueError("not an object")  # noqa: TRY004 - callers catch one hostile-input type
    return payload


def commitment(hotkey, parts):
    """Bound to the hotkey, so a copied commitment cannot be opened by the copier."""
    return hashlib.sha256((hotkey + "\n" + "".join(parts)).encode()).hexdigest()


def seal(secret):
    """Every FIX carries one. Only the operator's are ever opened, which marks a control."""
    return hashlib.sha256(b"graft-control:" + secret.encode()).hexdigest()[:32]


def to_edits(slot, files):
    """Compact form of a patch: per file, [start, removed, added lines]."""
    out = {}
    for path, text in files.items():
        old, new = (slot.old / path).read_text("utf-8").splitlines(True), text.splitlines(True)
        ops = difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
        out[path] = [[i1, i2 - i1, new[j1:j2]] for tag, i1, i2, j1, j2 in ops if tag != "equal"]
    return out


def from_edits(slot, edits):
    known = {str(p.relative_to(slot.old)) for p in slot.old.rglob("*.py")}
    files = {}
    if not isinstance(edits, dict):
        raise Rejected("edits must be an object")
    for path, changes in edits.items():
        if path not in known:
            raise Rejected("only existing .py files may change")
        lines, floor = (slot.old / path).read_text("utf-8").splitlines(True), 0
        out = []
        try:
            for start, removed, added in changes:
                if type(start) is not int or type(removed) is not int or removed < 0 \
                        or not floor <= start <= start + removed <= len(lines):
                    raise Rejected("edits must be ordered and in range")
                out += lines[floor:start] + [str(a) for a in added]
                floor = start + removed
        except (TypeError, ValueError) as e:
            raise Rejected("malformed edit") from e
        files[path] = "".join(out + lines[floor:])
    return files


@dataclass(frozen=True)
class Submission:
    """One opened commitment, exactly as every validator reads it from chain."""
    round: int
    hotkey: str
    order: int
    parts: tuple
    bonded: bool

    @property
    def id(self):
        return commitment(self.hotkey, self.parts)[:16]


@dataclass
class State:
    """Everything is derived by replaying submissions, so two honest validators cannot disagree."""
    slots: dict  # id -> Slot
    terms: list  # ledger.SlotTerm
    operator: str
    incumbents: dict = field(default_factory=dict)  # slot id -> files
    patches: list = field(default_factory=list)
    files: dict = field(default_factory=dict)  # patch id -> (slot id, files, seal, info)
    breaks: list = field(default_factory=list)
    inputs: dict = field(default_factory=dict)  # slot id -> winning inputs, which every later patch must pass
    controls: set = field(default_factory=set)
    notes: list = field(default_factory=list)  # public reasons, one per submission
    failed_breaks: dict = field(default_factory=dict)  # slot id -> hotkeys whose inputs broke nothing

    def play(self, number, submissions):
        """Apply one round: controls are opened, then breaks land, then new patches meet the gate."""
        opened = []
        for s in sorted(submissions, key=lambda s: (s.order, s.id)):
            try:
                payload = decode(s.parts)
                kind = payload.get("k")
                if kind not in ("fix", "break", "control"):
                    raise ValueError("unknown kind")
                opened.append((s, kind, payload))
            except ValueError as e:
                self._note(s, "refused", str(e))
        targets = self._standing(number)
        for wanted, act in (("control", self._control), ("break", self._break), ("fix", self._fix)):
            for s, kind, payload in opened:
                if kind == wanted:
                    try:
                        act(s, payload, targets)
                    except (Rejected, ValueError) as e:
                        self._note(s, "refused", str(e))

    def weights(self, number):
        return ledger.settle(self.terms, self.patches, self.breaks, self.controls, number)

    def _note(self, s, outcome, detail):
        self.notes.append({"round": s.round, "hotkey": s.hotkey, "id": s.id, "outcome": outcome, "detail": detail})

    def _standing(self, number):
        broken = {b.target for b in self.breaks}
        newest = {p.hotkey: p.id for p in sorted(self.patches, key=lambda p: (p.round, p.order, p.id))}
        out = {p.id: self.files[p.id][:2] for p in self.patches
               if p.id not in broken and newest[p.hotkey] == p.id and p.round < number}
        out |= {"incumbent:" + k: (k, f) for k, f in self.incumbents.items() if "incumbent:" + k not in broken}
        return out

    def _slot(self, payload, number):
        term = next((t for t in self.terms if t.id == payload.get("s")), None)
        if term is None or not term.opened <= number < term.opened + term.rounds + ledger.HOLD:
            raise Rejected("slot is not open")
        return self.slots[term.id]

    def _control(self, s, payload, _targets):
        if s.hotkey != self.operator:
            raise Rejected("only the operator can open a control")
        for patch_id, secret in list(payload.get("o", []))[:64]:
            patch = next((p for p in self.patches if p.id == patch_id), None)
            if patch and s.round <= patch.round + ledger.HOLD and self.files[patch_id][2] == seal(str(secret)):
                self.controls.add(patch_id)
                self._note(s, "control opened", patch_id)

    def _break(self, s, payload, targets):
        slot = self._slot(payload, s.round)
        inputs = payload.get("x")
        if not isinstance(inputs, list) or not 0 < len(inputs) <= MAX_BREAKS:
            raise Rejected(f"send 1 to {MAX_BREAKS} inputs")
        won = False
        for target, (slot_id, files) in list(targets.items()):
            if slot_id != slot.id:
                continue
            with built(slot, files) as tree:
                for x in inputs:
                    verdict = check_break(slot, tree, x)
                    if verdict in ("hole-open", "collateral"):
                        self.breaks.append(ledger.Break(target, s.hotkey, s.round, s.order))
                        self.inputs.setdefault(slot.id, [])
                        if x not in self.inputs[slot.id]:
                            self.inputs[slot.id].append(x)
                        self._note(s, verdict, f"{target} by {json.dumps(x)}")
                        del targets[target]
                        won = True
                        break
                    if verdict == "upstream-hole":
                        # Never echo the input: it may be an unpublished vulnerability.
                        self._note(s, verdict, "withheld for responsible disclosure")
        if not won:
            self.failed_breaks.setdefault(slot.id, []).append(s.hotkey)
            self._note(s, "no break", slot.id)

    def _fix(self, s, payload, _targets):
        slot = self._slot(payload, s.round)
        if not s.bonded:
            raise Rejected("hotkey does not hold the required locked collateral")
        files = from_edits(slot, payload.get("e"))
        info = check_fix(slot, files, self.inputs.get(slot.id, []))
        self.files[s.id] = (slot.id, files, str(payload.get("z")), info)
        self.patches.append(ledger.Patch(s.id, slot.id, s.hotkey, s.round, s.order, info["cost"]))
        self._note(s, "standing", f"cost {info['cost']}, {len(info['authored'])} authored lines")
