"""The calibration set is only useful if its good patches hold and its bad ones break as recorded."""
import json
from functools import cache
from pathlib import Path

import pytest

from graft.judge import built, check_break, check_fix
from graft.protocol import CHUNKS, encode, from_edits, to_edits
from graft.slot import Slot

SETS = {p.stem: json.loads(p.read_text("utf-8"))
        for p in sorted((Path(__file__).resolve().parent.parent / "calibration").glob("*.json"))}
BAD = [(slot_id, name) for slot_id, entries in SETS.items() for name in entries if name != "good"]

opened = cache(Slot)  # one object per slot, so reference results are computed once


def load(slot_id, name):
    slot, edits = opened(slot_id), SETS[slot_id][name]["edits"]
    files = from_edits(slot, edits)
    assert to_edits(slot, files) == edits
    assert len(encode({"k": "fix", "s": slot_id, "e": edits, "z": "0" * 32})) <= CHUNKS
    return slot, files


def test_calibration_set_is_present():
    assert len(SETS) >= 10
    assert all("good" in entries and len(entries) >= 3 for entries in SETS.values())


@pytest.mark.parametrize("slot_id", SETS)
def test_good_patch_survives_every_witness(slot_id):
    slot, files = load(slot_id, "good")
    witnesses = [entry["witness"] for name, entry in SETS[slot_id].items() if name != "good"]
    check_fix(slot, files, witnesses)


@pytest.mark.parametrize(("slot_id", "name"), BAD)
def test_bad_patch_passes_the_gate_and_breaks_on_its_witness(slot_id, name):
    slot, files = load(slot_id, name)
    check_fix(slot, files)
    entry = SETS[slot_id][name]
    assert entry["verdict"] in ("hole-open", "collateral")
    with built(slot, files) as tree:
        assert check_break(slot, tree, entry["witness"]) == entry["verdict"]
