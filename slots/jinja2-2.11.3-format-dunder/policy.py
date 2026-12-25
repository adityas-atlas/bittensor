"""A format field that names an underscore attribute must never render anything."""

ROUTES = {"direct", "stored", "apply", "filter", "safe", "attr", "attr-apply", "map"}
NAMES = {"__class__", "__name__", "__init__", "__globals__", "__doc__", "__dict__", "__mro__",
         "__module__", "__len__", "__self__", "_token", "title", "tags", "meta", "k", "real", "upper",
         "0", "1"}


def valid(x):
    return (set(x) == {"method", "route", "root", "path", "target"}
            and x["method"] in ("format", "format_map") and x["route"] in ROUTES
            and x["root"] == {"format": "0", "format_map": "x"}[x["method"]]
            and x["target"] in ("page", "str", "int", "list", "dict")
            and isinstance(x["path"], list) and len(x["path"]) <= 4
            and all(isinstance(s, list) and len(s) == 2 and s[0] in ("attr", "item") and s[1] in NAMES
                    for s in x["path"]))


def holds(x, result):
    if "ok" not in result or not any(name.startswith("_") for _, name in x["path"]):
        return True
    # markupsafe escapes the brackets when the format string is marked safe
    return result["ok"] in ("<>", "&lt;&gt;")
