"""Drive PoolManager's own redirect logic; only the socket-level urlopen is replaced."""
import urllib3


class Manager(urllib3.PoolManager):
    def __init__(self, location, status):
        super().__init__()
        self.hops, self.location, self.status = [], location, status

    def connection_from_host(self, host, port=None, scheme="http", pool_kwargs=None):
        pool = super().connection_from_host(host, port=port, scheme=scheme, pool_kwargs=pool_kwargs)

        def fake(method, url, **kw):
            headers = sorted([k.lower(), v] for k, v in kw["headers"].items())
            self.hops.append([scheme, host, port, method, url, headers])
            if len(self.hops) == 1:
                return urllib3.HTTPResponse(status=self.status, headers={"Location": self.location})
            return urllib3.HTTPResponse(status=200)

        pool.urlopen = fake
        return pool


def run(x):
    manager = Manager(x["location"], x["status"])
    status = manager.urlopen("GET", x["start"], headers=dict(x["headers"])).status
    return {"status": status, "hops": manager.hops}
