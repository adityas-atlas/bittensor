"""Hostile SQL may be refused only with the documented SQLParseError."""

OPEN = {"", "(", "[", "((", "([", "CASE ", "CASE WHEN ", "IF ", "FOR ", "BEGIN ", "x(", "(select ", "[a,"}
CLOSE = {"", ")", "]", "))", "])", " END", " END IF", " END LOOP", ",b]"}
CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_ \n\t()[],.;:=<>+-*/'\"%")


def valid(x):
    return (set(x) == {"op", "open", "close", "body", "depth"} and x["op"] in ("parse", "split", "format")
            and x["open"] in OPEN and x["close"] in CLOSE
            and type(x["depth"]) is int and 0 <= x["depth"] <= 150
            and isinstance(x["body"], str) and len(x["body"]) <= 100 and set(x["body"]) <= CHARS)


def holds(x, result):
    return "ok" in result or result.get("raise") == "SQLParseError"
