import inspect

from gunicorn.config import Config
from gunicorn.http.parser import RequestParser

cfg = Config()


def run(x):
    args = [cfg, iter([x["request"].encode("latin-1")])]
    if len(inspect.signature(RequestParser.__init__).parameters) > 3:
        args.append(("127.0.0.1", 40000))
    req = next(RequestParser(*args))
    body = req.body.read().decode("latin-1")
    return {"method": req.method, "uri": req.uri, "version": list(req.version), "headers": req.headers,
            "chunked": type(req.body.reader).__name__ == "ChunkedReader", "body": body}
