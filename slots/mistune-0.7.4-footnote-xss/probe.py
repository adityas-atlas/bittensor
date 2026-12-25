import re

import mistune

# 0.8 renamed these fixed footnote link attributes; dropping them keeps releases comparable
LINK_KIND = re.compile(r'(<a href="#fn[^"<>]*") (?:rel|rev|class)="footnote">')


def run(x):
    return LINK_KIND.sub(r"\1>", mistune.markdown(x["md"], escape=True))
