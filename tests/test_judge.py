"""Attempts to be paid without finding a weakness in the official tests."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from falsepass.job import Job
from falsepass.judge import MISSED, REGRESSION, Rejected, built, caught, classify, inspect_patch, prove
from falsepass.protocol import from_edits
from falsepass.sandbox import LIMIT, _parse

JOB = Job("jinja2-2.11.3-xmlattr")
PATH = "jinja2/filters.py"
RIGHT = from_edits(JOB, JOB.reference)[PATH]
FREE = [JOB.seed, *JOB.benign]
SLASH = {"attrs": {"x/onclick": "y"}, "autospace": True}


def refused(text, x=SLASH, checks=FREE):
    with pytest.raises(Rejected) as e:
        prove(JOB, {PATH: text}, x, checks)
    return str(e.value)


def edit(old, new, text=RIGHT):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def test_official_cve_test_accepts_an_answer_that_only_refuses_equals_signs():
    """Upstream tests seven separators, but every payload also holds '=', so only '=' is really tested."""
    example = json.loads((Path(__file__).parent.parent / "examples" / "only-equals.json").read_text())
    assert prove(JOB, from_edits(JOB, example["edits"]), example["x"], JOB.benign) == MISSED


def test_right_answer_cannot_be_sold_as_wrong():
    assert "behaves like the answer key" in refused(RIGHT)


def test_special_case_in_a_right_answer_is_too_large():
    planted = edit("if _attr_key_re.search(key) is not None:", 'if _attr_key_re.search(key) is not None and key != "q/q":')
    assert "larger than the reference" in refused(planted, {"attrs": {"q/q": "y"}, "autospace": True})


def test_long_names_and_layout_do_not_change_the_size():
    renamed = RIGHT.replace("_attr_key_re", "_a_much_longer_name_for_the_same_pattern") + "\n\n# comment\n"
    assert inspect_patch(JOB, {PATH: renamed}) == JOB.limit


@pytest.mark.parametrize("trick", ["\nimport sys\n", "\nx = __import__('os')\n", "\nx = (lambda: 0).__globals__\n",
                                   "\nx = eval('1')\n"])
def test_answer_cannot_look_at_who_is_running_it(trick):
    assert "new capability" in refused(RIGHT + trick)


@pytest.mark.parametrize("text", ["# coding: latin-1\n" + RIGHT, RIGHT + "\r", RIGHT + "\0", RIGHT + "\ud800"])
def test_disguised_source_is_refused(text):
    with pytest.raises(Rejected):
        inspect_patch(JOB, {PATH: text})


def test_second_claim_for_the_same_hole_is_refused():
    assert "already caught" in refused(edit(r"[\s/>=]", r"[\s>=]"), checks=[*FREE, SLASH])


def test_official_tests_must_accept():
    assert "official tests reject it" in refused(edit(r"[\s/>=]", r"[\s]"))


def test_invalid_input_decides_nothing():
    assert "invalid input" in refused(edit(r"[\s/>=]", "[=]"), {"attrs": {"": "y"}, "autospace": True}, [])
    assert "invalid input" in refused(edit(r"[\s/>=]", "[=]"), None, [])


def test_only_two_kinds_of_wrong():
    ruler = SimpleNamespace(holds=lambda x, r: r != "bad")
    assert classify(ruler, 0, "bad", "bad", "good") == MISSED
    assert classify(ruler, 0, "good", "other", "good") == REGRESSION
    assert classify(ruler, 0, "bad", "another right way", "good") is None, "a different fix is not a wrong fix"
    assert classify(ruler, 0, "bad", "bad", "bad") == "key also fails"


@pytest.mark.parametrize("line", [b"", b"[]", b"{", b'{"ok":1,"x":2}', b'{"raise":1}', b"[" * 9000, b'"' + b"a" * 20000])
def test_hostile_output_is_a_limit(line):
    assert _parse(line) == LIMIT


def test_running_out_of_time_never_proves_a_claim_but_fails_a_check():
    text = edit("if _attr_key_re.search(key) is not None:", "while True:\n            pass\n        if key:")
    assert "undecidable" in refused(text)
    with built(JOB, {PATH: text}) as tree:
        assert caught(JOB, tree, [SLASH]) == SLASH
