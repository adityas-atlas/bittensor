"""An accepted request never carries a transfer coding the server silently ignored."""

def valid(x):
    raw = x["request"]
    return (set(x) == {"request"} and type(raw) is str and len(raw) <= 700
            and all(" " <= c <= "~" or c in "\r\n\t" for c in raw))


def holds(x, result):
    if "ok" not in result:
        return True
    head = x["request"].partition("\r\n\r\n")[0]
    fields = []
    for line in head.split("\r\n")[1:]:
        if line[:1] in (" ", "\t") and fields:
            fields[-1] += " " + line.strip(" \t")
        else:
            fields.append(line)
    codings = []
    for field in fields:
        name, _, value = field.partition(":")
        if name.lower() == "transfer-encoding":
            codings.append(value.strip(" \t").lower())
    if any(c not in ("chunked", "identity") for c in codings) or codings.count("chunked") > 1:
        return False
    return ("chunked" in codings) == result["ok"]["chunked"]
