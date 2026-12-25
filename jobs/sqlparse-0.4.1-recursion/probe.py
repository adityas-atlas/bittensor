import sys

import sqlparse

# a shallow stack makes the advisory reachable with small, fast inputs
sys.setrecursionlimit(150)


def _shape(token, level=0):
    kids = token.tokens if token.is_group and level < 5 else []
    return [type(token).__name__, [_shape(t, level + 1) for t in kids[:12]]]


def run(x):
    sql = x["open"] * x["depth"] + x["body"] + x["close"] * x["depth"]
    if x["op"] == "split":
        return sqlparse.split(sql)
    if x["op"] == "format":
        return sqlparse.format(sql, keyword_case="upper", identifier_case="lower", strip_comments=True)
    return [[str(s), _shape(s)] for s in sqlparse.parse(sql)]
