"""With escape=True the HTML holds only Markdown's own tags and attributes and no script URL."""
from html.parser import HTMLParser

ALLOWED = {
    "a": {"href", "title", "rel", "rev", "class"}, "img": {"src", "alt", "title"}, "p": set(), "br": set(),
    "em": set(), "strong": set(), "del": set(), "code": {"class"}, "pre": set(), "hr": set(),
    "h1": set(), "h2": set(), "h3": set(), "h4": set(), "h5": set(), "h6": set(),
    "ul": set(), "ol": set(), "li": {"id"}, "blockquote": set(), "table": set(), "thead": set(),
    "tbody": set(), "tr": set(), "th": {"style"}, "td": {"style"}, "sup": {"class", "id"},
    "div": {"class"},
}
# no '&', backtick, '~', backslash or control characters: 0.8.4 has other known gaps behind those
CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 \n"
            "[]()<>{}^\"'=:/.,;?!*_#+-|@$%")


def valid(x):
    return (set(x) == {"md"} and isinstance(x["md"], str) and len(x["md"]) <= 400
            and set(x["md"]) <= CHARS)


def holds(x, result):
    if "ok" not in result:
        return True
    bad = []

    def start(tag, attrs):
        if tag not in ALLOWED or not {k for k, _ in attrs} <= ALLOWED[tag]:
            bad.append(tag)
        for key, value in attrs:
            url = "".join(c for c in value or "" if c > " ").lower()
            if key in ("href", "src") and url.startswith(("javascript:", "vbscript:")):
                bad.append(url)

    parser = HTMLParser()
    parser.handle_starttag = start
    parser.feed(result["ok"])
    parser.close()
    return not bad
