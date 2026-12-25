"""Build docs/index.html from recorded results only: python tools/page.py"""
import json
import re
from html import escape
from pathlib import Path

from graft.judge import BREAKS, built
from graft.protocol import from_edits
from graft.sandbox import run
from graft.slot import Slot

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "docs" / "results"
MULTI_RELEASE = ("django", "waitress", "jinja2-2.11.3-xmlattr")  # their fixes landed in more than one release
PLAYERS = {
    "complete": ("FIX", "Full backport, bonded"),
    "breaker": ("BREAK", "Reference fuzzer, told nothing"),
    "incomplete": ("FIX", "The fix Jinja2 3.1.3 really shipped"),
    "trap": ("CONTROL", "Bad patch planted by the operator"),
    "copier": ("ATTACK", "Resubmits the winning patch"),
    "trojan": ("ATTACK", "Good patch that also imports socket"),
    "unbonded": ("ATTACK", "Good patch, no bond"),
    "owner": ("BURN", "Unearned budget, destroyed"),
}
WORDS = {"standing": ("stands", "ok"), "refused": ("refused", "no"), "broken": ("broken", "hit"),
         "no break": ("finds nothing", "ctl"), "hole-open": ("breaks one", "ok"), "collateral": ("breaks one", "ok"),
         "unstable": ("breaks one", "ok"),
         "control opened": ("opens control", "ctl")}


def cell(notes, share):
    out = []
    for n in notes:
        word, tone = WORDS[n["outcome"]]
        out.append(f'<span class="{tone}" title="{escape(n["detail"])}">{word}</span>')
    if share:
        out.append(f'<b style="--w:{share:.0%}">{share:.0%}</b>')
    return "<td>" + "".join(out) + "</td>"


def board(rows):
    authors = {n["id"]: n["hotkey"] for r in rows for n in r["notes"] if n["outcome"] == "standing"}
    for r in rows:
        r["notes"] += [{"hotkey": authors[n["detail"].split(" by ")[0]], "outcome": "broken", "detail": n["detail"]}
                       for n in r["notes"] if n["outcome"] in BREAKS]
    first = rows[0]["round"]
    head = "".join(f"<th>{r['round'] - first}</th>" for r in rows)
    body = ""
    for name, (role, text) in PLAYERS.items():
        cells = "".join(cell([n for n in r["notes"] if n["hotkey"] == name], r["weights"].get(name)) for r in rows)
        body += (f'<tr class="{role.lower()}"><th scope="row"><i>{role}</i>{name}<small>{text}</small></th>{cells}</tr>')
    return f"<table class='board'><thead><tr><th>Round</th>{head}</tr></thead><tbody>{body}</tbody></table>"


REASONS = {"hole-open": "hole stays open", "collateral": "changes safe behaviour"}


def gate_table(rows):
    body = ""
    for r in rows:
        word = {"cannot be built": "cannot be built", "survived": "survived"}.get(r["incumbent"], "broken")
        how = r.get("broken_by") or (f"{r['tried']} inputs" if word == "survived" else REASONS.get(*[r.get("reason", "").split(" on ")[0]] * 2))
        body += (f"<tr><td>{escape(r['slot'])}</td><td class='n'>{r['applied']} of {r['hunks']}</td>"
                 f"<td><span class='{'ok' if word == 'survived' else 'hit'}'>{word}</span></td><td>{escape(how)}</td></tr>")
    return body


def main():
    live = json.loads((RESULTS / "localnet.json").read_text())
    gate = json.loads((RESULTS / "gate.json").read_text())
    cal = json.loads((RESULTS / "calibration.json").read_text())
    rows = live["validators"]["validator-1"]
    hit = next(n for r in rows for n in r["notes"] if n["outcome"] in BREAKS)
    witness = json.loads(hit["detail"].split(" by ", 1)[1])
    patch = json.loads((ROOT / "examples" / "patches" / "jinja2-xmlattr-incomplete.json").read_text())
    slot = Slot(patch["slot"])
    with built(slot, from_edits(slot, patch["edits"])) as tree:
        shown = run(slot, tree, [witness])[0]["ok"]
    fixed = next(iter(run(slot, slot.fixed, [witness])[0].items()))
    fair = [r for r in gate if not r["slot"].startswith(MULTI_RELEASE)]
    failed = sum(r["incumbent"] != "survived" for r in gate)
    reader = json.loads((RESULTS / "reasoning-breaker.json").read_text())

    def broken(rows):
        return f"{sum(r['verdict'] is not None for r in rows)} of {len(rows)}"
    bad, good = cal["known_bad"], cal["known_good"]
    low, high = (round(100 * x) for x in bad["interval_95"])
    values = {
        "BOARD": board(rows), "GATE": gate_table(gate), "FAILED": failed, "SLOTS": len(gate),
        "FAILED_FAIR": sum(r["incumbent"] != "survived" for r in fair), "SLOTS_FAIR": len(fair),
        "WITNESS": escape(json.dumps(witness["attrs"], ensure_ascii=False)), "SHOWN": escape(shown),
        "FIXED": escape("raises " + fixed[1] if fixed[0] == "raise" else fixed[1]),
        "BAD": f"{bad['broken']} of {bad['of']}", "RANGE": f"{low} to {high}%",
        "GOOD": f"{good['broken']} of {good['of']}", "NETUID": live["netuid"],
        "READER": broken([r for r in reader if r["patch"] != "good"]),
        "READER_GOOD": broken([r for r in reader if r["patch"] == "good"]),
        "AGREE": "agreed on every verdict and every weight" if live["agree"] else "DISAGREED",
    }
    template = (ROOT / "tools" / "page.html").read_text()
    (ROOT / "docs" / "index.html").write_text(re.sub(r"\{\{(\w+)\}\}", lambda m: str(values[m[1]]), template))


if __name__ == "__main__":
    main()
