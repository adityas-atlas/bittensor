"""Build docs/index.html from recorded results: python tools/page.py"""
import json
from html import escape
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
market = json.loads((DOCS / "results" / "market.json").read_text())
claims = json.loads((DOCS / "results" / "model-claims.json").read_text())
chain = json.loads((DOCS / "results" / "localnet.json").read_text())
free, best = sum(market["free_search_per_job"].values()), max(market["claims"].values())
bars = [("Free search tool, no model", free, ""), *((f"{m.capitalize()} model", market["claims"][m], "beyond the tool")
        for m in ("small", "medium", "large")), ("All three pooled, no duplicates", market["distinct"], "beyond the tool")]
top = max(n for _, n, _ in bars)
chart = "".join(f'<li class="{"pool" if i == len(bars) - 1 else ""}"><span>{name}</span><i style="width:{n / top * 100:.0f}%"></i>'
                f"<b>{n}</b> <small>{note}</small></li>" for i, (name, n, note) in enumerate(bars))
rounds = ""
for row in chain["validators"]["validator-1"]:
    for n in row["notes"]:
        rounds += (f'<tr class="{n["outcome"]}"><td>{row["round"]}</td><td>{escape(n["hotkey"])}</td><td>{n["outcome"]}</td>'
                   f'<td>{escape(n["detail"][:140])}</td></tr>')
picked = {}
for c in claims:
    if c["miner"] == "large":
        picked.setdefault(c["job"], c)
examples = "".join(f"<li><b>{escape(j.split('-')[0])}</b> {escape(c['note'])}</li>" for j, c in picked.items())
seps = "".join(f"<tr><td>class<mark>{s}</mark>onclick<em>=</em>alert(1)</td></tr>" for s in ("\\t", "\\n", "\\f", "space", "/", "&gt;", "="))
page = (Path(__file__).with_name("page.html").read_text().replace("{{chart}}", chart).replace("{{rounds}}", rounds)
        .replace("{{examples}}", examples).replace("{{seps}}", seps).replace("{{free}}", str(free))
        .replace("{{distinct}}", str(market["distinct"])).replace("{{missed}}", str(market["distinct"] - best))
        .replace("{{agree}}", "identical" if chain["agree"] else "different"))
(DOCS / "index.html").write_text(page)
