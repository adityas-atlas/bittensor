import bleach


def run(x):
    return bleach.clean(x["html"], tags=x["tags"], strip=x["strip"], strip_comments=x["strip_comments"])
