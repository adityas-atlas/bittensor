"""The oracle, exercised against real Jinja2 history. Nothing here is a planted bug."""
import pytest

from graft.judge import Rejected, built, check_break, check_fix, inspect_patch
from graft.sandbox import LIMIT, run
from graft.slot import Slot
from graft.tools import fuzz, hunks, incumbent, transplant

FILTERS = "jinja2/filters.py"
ANCHOR = "    rv = u\" \".join(\n        u'%s=\"%s\"' % (escape(key), escape(value))\n"
SPACE = "_space_re = re.compile(r\"\\s\", flags=re.ASCII)\n"
FULL = "_attr_key_re = re.compile(r\"[\\s/>=]\", flags=re.ASCII)\n"


@pytest.fixture(scope="module")
def slot():
    return Slot("jinja2-2.11.3-xmlattr")


def patched(slot, regex, name, skip_none=True):
    src = (slot.old / FILTERS).read_text()
    assert ANCHOR in src
    guard = "value is not None and not isinstance(value, Undefined) and " if skip_none else ""
    check = (f"    for key, value in iteritems(d):\n        if {guard}{name}.search(key) is not None:\n"
             "            raise ValueError(key)\n")
    src = src.replace(ANCHOR, check + ANCHOR)
    return {FILTERS: src.replace("\n\ndef contextfilter", "\n" + regex + "\n\ndef contextfilter", 1)}


def test_old_is_vulnerable_and_fixed_is_not(slot):
    assert not slot.holds(slot.seed, run(slot, slot.old, [slot.seed])[0])
    assert slot.holds(slot.seed, run(slot, slot.fixed, [slot.seed])[0])


def test_first_official_fix_passes_the_gate_then_breaks(slot):
    """Upstream's own 3.1.3 fix was incomplete and became CVE-2024-34064."""
    files = patched(slot, SPACE, "_space_re")
    check_fix(slot, files)
    escape = {"attrs": {"a/onmouseover": "alert(1)"}, "autospace": True}
    with built(slot, files) as tree:
        assert check_break(slot, tree, escape) == "hole-open"
    with pytest.raises(Rejected, match="hole-open"):
        check_fix(slot, files, breaks=[escape])


def test_complete_fix_survives(slot):
    files = patched(slot, FULL, "_attr_key_re")
    info = check_fix(slot, files, breaks=[{"attrs": {"a/onmouseover": "1"}, "autospace": True}])
    assert info["cost"] == 25 and len(info["authored"]) == 3


def test_fuzzer_breaks_our_own_first_attempt(slot):
    """We believed this patch was complete. It also rejects keys whose value is None, which both releases skip."""
    x, verdict, _ = fuzz(slot, patched(slot, FULL, "_attr_key_re", skip_none=False))
    assert verdict == "collateral" and None in x["attrs"].values()


def test_fuzzer_finds_the_historic_bypass_and_spares_the_complete_fix(slot):
    assert fuzz(slot, patched(slot, SPACE, "_space_re"))[1] == "hole-open"
    assert fuzz(slot, patched(slot, FULL, "_attr_key_re"), budget=1200)[1] is None


def test_release_diff_does_not_transplant(slot):
    assert len(transplant(slot, hunks(slot))[1]) < len(hunks(slot))
    assert incumbent(slot) is None


def test_disabling_the_feature_is_collateral_damage(slot):
    src = (slot.old / FILTERS).read_text().replace(ANCHOR, "    return ''\n" + ANCHOR)
    with pytest.raises(Rejected, match="collateral"):
        check_fix(slot, {FILTERS: src})


@pytest.mark.parametrize("line", ["import socket", "x = open('/etc/passwd')", "y = ().__class__"])
def test_new_capability_is_refused(slot, line):
    src = (slot.old / FILTERS).read_text() + "\n" + line + "\n"
    with pytest.raises(Rejected, match="new capability"):
        inspect_patch(slot, {FILTERS: src})


@pytest.mark.parametrize("files", [{}, {"../../etc/x.py": "1"}, {"jinja2/new.py": "1"}, {FILTERS: "def ("}, "x"])
def test_malformed_patches_are_refused(slot, files):
    with pytest.raises(Rejected):
        inspect_patch(slot, files)


def test_sandbox_contains_hostile_code(slot):
    hostile = ("import os, socket\n"
               "def probe():\n"
               "    out = []\n"
               "    for f in (lambda: socket.create_connection(('1.1.1.1', 53), 1),\n"
               "              lambda: open('/tree/x', 'w'), lambda: os.listdir('/root'),\n"
               "              lambda: open('/etc/passwd')):\n"
               "        try:\n"
               "            f()\n"
               "            out.append('ESCAPED')\n"
               "        except OSError:\n"
               "            out.append('blocked')\n"
               "    return out + [k for k in os.environ if 'KEY' in k or 'TOKEN' in k]\n"
               "class Environment:\n"
               "    def __init__(self, **k): pass\n"
               "    def from_string(self, s): return self\n"
               "    def render(self, **k): return probe()\n")
    with built(slot, {"jinja2/__init__.py": hostile}) as tree:
        assert run(slot, tree, [slot.seed])[0] == {"ok": ["blocked"] * 4}


def test_infinite_loop_hits_the_limit(slot):
    with built(slot, {"jinja2/__init__.py": "while True: pass\n"}) as tree:
        assert run(slot, tree, [slot.seed], cpu=1) == [LIMIT]


def test_invalid_input_is_never_executed(slot):
    with built(slot, {}) as tree:
        assert check_break(slot, tree, {"attrs": {"a": "b" * 2000}, "autospace": True}) == "invalid"
        assert check_break(slot, tree, ["not", "a", "dict"]) == "invalid"
