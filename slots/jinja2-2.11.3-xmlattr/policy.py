"""An HTML parser must see one <a> element and only the attributes the caller named."""
from html.parser import HTMLParser


def valid(x):
    # An empty name is refused: upstream prints it as is, which is odd but not this advisory.
    return (set(x) == {"attrs", "autospace"} and type(x["autospace"]) is bool and "" not in x["attrs"]
            and all(isinstance(v, (str, int, type(None))) for v in x["attrs"].values()))


def holds(x, result):
    if "ok" not in result:
        return True
    tags, stray = [], []
    parser = HTMLParser()
    parser.handle_starttag = lambda tag, attrs: tags.append((tag, attrs))
    parser.handle_data = stray.append
    parser.feed(result["ok"])
    parser.close()
    if not x["autospace"] and x["attrs"]:
        return True  # without the leading space the caller owns the separator
    named = {k.lower() for k in x["attrs"]}
    return not stray and len(tags) == 1 and tags[0][0] == "a" and {k for k, _ in tags[0][1]} <= named
