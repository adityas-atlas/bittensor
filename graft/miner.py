"""Reference miners. Each strategy looks at public state and returns a payload to submit, or None."""
import json
import secrets
import zlib
from pathlib import Path

from . import ledger
from .judge import Rejected, check_fix
from .protocol import MAX_BREAKS, from_edits, seal, to_edits
from .tools import fuzz, incumbent


def open_slots(state, number):
    return [t for t in state.terms if t.opened <= number < t.opened + t.rounds]


def fix_payload(slot, files, secret):
    return {"k": "fix", "s": slot.id, "e": to_edits(slot, files), "z": seal(secret)}


def _ceiling(state, term, number):
    """Highest cost that would still earn a share of the slot."""
    standing = state.standing(number + 1)
    costs = [state.files[i][3]["cost"] for i, (s, _) in standing.items() if s == term.id and i in state.files]
    if "incumbent:" + term.id in standing and term.incumbent_cost is not None:
        costs.append(term.incumbent_cost)
    return min(costs) * ledger.UNDERCUT[0] // ledger.UNDERCUT[1] if costs else float("inf")


def fixer(candidates=()):
    """Offer hand or model written patches first, then the automatic transplant, if one would lead."""
    offers = [json.loads(Path(path).read_text()) for path in candidates]
    built = {}

    def decide(state, number, hotkey):
        if any(state.files[p.id][0] for p in state.patches if p.hotkey == hotkey
               and p.id in state.standing(number + 1)):
            return None  # a newer patch would supersede one that is still earning
        for term in open_slots(state, number):
            slot, breaks = state.slots[term.id], state.inputs.get(term.id, [])
            options = [from_edits(slot, o["edits"]) for o in offers if o["slot"] == term.id]
            key = (term.id, len(breaks))
            if key not in built:
                built[key] = incumbent(slot, breaks)
            for files in [*options, *([built[key]] if built[key] else [])]:
                try:
                    if check_fix(slot, files, breaks)["cost"] <= _ceiling(state, term, number):
                        return fix_payload(slot, files, secrets.token_hex(16))
                except Rejected:
                    continue
        return None
    return decide


def breaker(budget=600):
    """Fuzz every standing patch, a fresh seed each round, and send whatever breaks one slot."""
    def decide(state, number, hotkey):
        found = {}
        for target, (slot_id, files) in state.standing(number + 1).items():
            seed = zlib.crc32(f"{hotkey}{number}{target}".encode())
            witness, _, _ = fuzz(state.slots[slot_id], files, seed, budget, state.inputs.get(slot_id, []))
            if witness is not None:
                found.setdefault(slot_id, []).append(witness)
        if not found:
            return None
        slot_id = max(found, key=lambda k: len(found[k]))
        return {"k": "break", "s": slot_id, "x": found[slot_id][:MAX_BREAKS]}
    return decide
