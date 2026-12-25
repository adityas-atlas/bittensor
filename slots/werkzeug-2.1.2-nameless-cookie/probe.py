from werkzeug.http import parse_cookie


def run(x):
    cookies = parse_cookie(x["header"])
    return [[k, v] for k, values in cookies.lists() for v in values]
