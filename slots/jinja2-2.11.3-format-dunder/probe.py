from jinja2.sandbox import SandboxedEnvironment

ROUTES = {
    "direct": '{{ S.M(A) }}',
    "stored": '{% set f = S.M %}{{ f(A) }}',
    "apply": '{{ apply(S.M, A) }}',
    "filter": '{{ S.M|apply(A) }}',
    "safe": '{{ apply((S|safe).M, A) }}',
    "attr": '{{ (S|attr("M"))(A) }}',
    "attr-apply": '{{ apply(S|attr("M"), A) }}',
    "map": '{{ apply([S]|map(attribute="M")|first, A) }}',
}


class Page:
    title = "Home"
    tags = ["new", "old"]
    meta = {"k": "v"}
    _token = "t"


def apply(func, *args):
    """An application helper that calls what it is given."""
    return func(*args)


def run(x):
    env = SandboxedEnvironment()
    env.globals["apply"] = env.filters["apply"] = apply
    field = x["root"] + "".join("." + n if k == "attr" else "[" + n + "]" for k, n in x["path"])
    source = ROUTES[x["route"]].replace("S", "fmt").replace("M", x["method"])
    source = source.replace("A", "data" if x["method"] == "format_map" else "value")
    value = {"page": Page(), "str": "text", "int": 7, "list": ["a", "b"], "dict": {"k": "v"}}[x["target"]]
    return env.from_string(source).render(fmt="<{" + field + "}>", value=value, data={"x": value})
