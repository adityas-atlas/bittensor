import os

from requests.utils import get_netrc_auth

NETRC = """machine example.com login alice password one
machine api.test login bob password two
"""


def run(x):
    path = "/tmp/probe-netrc"
    with open(path, "w") as f:
        f.write(NETRC)
    os.environ["NETRC"] = path
    auth = get_netrc_auth(x["url"])
    return None if auth is None else list(auth)
