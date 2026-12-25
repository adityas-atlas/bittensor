"""A browser reading of the cleaned HTML must find only allowed tags and no active attribute."""
import re
from html import unescape

TAGS = {"a", "b", "br", "em", "i", "math", "noframes", "noscript", "p", "style", "svg",
        "textarea", "title", "xmp"}
RAWTEXT = {"iframe", "noembed", "noframes", "noscript", "script", "style", "textarea", "title", "xmp"}
# HTML start tags that make a browser leave svg or math content
BREAKOUT = set(["b", "big", "blockquote", "body", "br", "center", "code", "dd", "div", "dl", "dt", "em", "embed", "h1", "h2", "h3", "h4", "h5", "h6", "head", "hr", "i", "img", "li", "listing", "menu", "meta", "nobr", "ol", "p", "pre", "ruby", "s", "small", "span", "strong", "strike", "sub", "sup", "table", "tt", "u", "ul", "var"])
INTEGRATION = {"svg": {"foreignobject", "desc", "title"}, "math": {"mi", "mo", "mn", "ms", "mtext"}}
TAG = re.compile(r"<(/?)([A-Za-z][^\t\n\f\r />]*)")
ATTR = re.compile(r"""[\t\n\f\r /]*(?:(>)|([^\t\n\f\r />][^\t\n\f\r />=]*)"""
                  r"""(?:[\t\n\f\r ]*=[\t\n\f\r ]*(?:"([^"]*)"|'([^']*)'|([^\t\n\f\r >"'][^\t\n\f\r >]*)))?)""")
COMMENT_END = re.compile(r"--!?>")


def valid(x):
    return (set(x) == {"html", "tags", "strip", "strip_comments"}
            and type(x["strip"]) is bool and type(x["strip_comments"]) is bool
            and isinstance(x["tags"], list) and all(isinstance(t, str) and t in TAGS for t in x["tags"])
            and isinstance(x["html"], str) and len(x["html"]) <= 300
            and all(" " <= c <= "~" or c in "\n\t" for c in x["html"]))


def _tags(html):
    """Yield (name, attributes) for every start tag a scripting-enabled browser would create."""
    stack, i = [], 0  # open svg/math elements as (name, namespace)

    def foreign():
        return bool(stack) and stack[-1][0] not in INTEGRATION[stack[-1][1]]

    while (i := html.find("<", i)) >= 0:
        if html.startswith("<!--", i):
            if html.startswith(("<!-->", "<!--->"), i):
                i = html.find(">", i) + 1
                continue
            end = COMMENT_END.search(html, i + 4)
            i = end.end() if end else len(html)
            continue
        if html.startswith("<![CDATA[", i) and foreign():
            end = html.find("]]>", i)
            i = end + 3 if end >= 0 else len(html)
            continue
        m = TAG.match(html, i)
        if not m:
            if html.startswith(("<!", "<?", "</"), i):  # bogus comment
                end = html.find(">", i)
                i = end + 1 if end >= 0 else len(html)
            else:
                i += 1
            continue
        closing, name = m.group(1), m.group(2).lower()
        i, attrs, done = m.end(), [], False
        while a := ATTR.match(html, i):
            i = a.end()
            if a.group(1):
                done = True
                break
            value = next((v for v in a.group(3, 4, 5) if v is not None), "")
            attrs.append((a.group(2).lower(), unescape(value)))
        if not done:
            return  # end of input inside a tag: the browser drops it
        self_closing = html[i - 2] == "/"
        if (foreign() and not closing and name in BREAKOUT) or (closing and name in ("p", "br")):
            while foreign():
                stack.pop()
        if closing:
            for n in range(len(stack) - 1, -1, -1):
                if stack[n][0] == name:
                    del stack[n:]
                    break
            continue
        yield name, attrs
        if foreign():
            if not self_closing:
                stack.append((name, stack[-1][1]))
        elif name in ("svg", "math"):
            if not self_closing:
                stack.append((name, name))
        elif name == "plaintext":
            return
        elif name in RAWTEXT:
            end = re.compile(rf"</{name}(?=[\t\n\f\r />])", re.IGNORECASE).search(html, i)
            i = end.start() if end else len(html)


def holds(x, result):
    if "ok" not in result:
        return True
    for name, attrs in _tags(result["ok"]):
        if name not in x["tags"]:
            return False
        for key, value in attrs:
            url = "".join(c for c in value if c > " ").lower()
            if key.startswith("on") or url.startswith(("javascript:", "vbscript:", "data:")):
                return False
    return True
