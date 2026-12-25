from waitress.adjustments import Adjustments
from waitress.parser import HTTPRequestParser


def run(x):
    parser = HTTPRequestParser(Adjustments())
    data = x["request"].encode("latin-1")
    while data and not parser.completed:
        n = parser.received(data)
        if not n:
            break
        data = data[n:]
    if not parser.completed:
        return {"state": "incomplete"}
    if parser.error:
        return {"state": "refused", "error": type(parser.error).__name__}
    if parser.empty:
        return {"state": "empty"}
    return {"state": "accepted", "command": parser.command, "version": parser.version, "path": parser.path,
            "query": parser.query, "headers": parser.headers, "chunked": parser.chunked,
            "body": parser.get_body_stream().read().decode("latin-1")}
