from jinja2 import Environment


def run(x):
    env = Environment(autoescape=True)
    return env.from_string("<a{{ d|xmlattr(s) }}>").render(d=x["attrs"], s=x["autospace"])
