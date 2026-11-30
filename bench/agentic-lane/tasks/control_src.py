"""The starting projects of the control tasks: file name to text, one dict a task. Standard library only."""

CLI = {
    "store.py": """\
ITEMS = [("bolt", 40), ("nut", 5), ("washer", 12), ("screw", 0), ("rivet", 7)]


def load():
    return [{"name": name, "qty": qty} for name, qty in ITEMS]
""",
    "cli.py": """\
import argparse

import store


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--max-qty", type=int, default=None)
    parser = argparse.ArgumentParser(prog="inv")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", parents=[common])
    sub.add_parser("count", parents=[common])
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    rows = store.load()
    if args.max_qty is not None:
        rows = [row for row in rows if row["qty"] <= args.max_qty]
    if args.cmd == "list":
        for row in rows:
            print(f"{row['name']}: {row['qty']}")
    else:
        print(f"{len(rows)} items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
""",
    "test_cli.py": """\
import cli


def test_list(capsys):
    assert cli.main(["list", "--max-qty", "7"]) == 0
    assert capsys.readouterr().out == "nut: 5\\nscrew: 0\\nrivet: 7\\n"


def test_count(capsys):
    assert cli.main(["count"]) == 0
    assert capsys.readouterr().out == "5 items\\n"
""",
}

CACHE = {
    "cache.py": """\
from collections import OrderedDict


class Cache:
    def __init__(self, capacity):
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        self.capacity = capacity
        self._data = OrderedDict()

    def get(self, key, default=None):
        return self._data.get(key, default)

    def put(self, key, value):
        if key in self._data:
            self._data[key] = value
            return
        if len(self._data) >= self.capacity:
            self._data.popitem(last=False)
        self._data[key] = value

    def keys(self):
        return list(self._data)

    def __len__(self):
        return len(self._data)

    def __contains__(self, key):
        return key in self._data
""",
    "memo.py": """\
import functools

from cache import Cache


def memoize(capacity=128):
    def decorate(fn):
        cache = Cache(capacity)

        @functools.wraps(fn)
        def wrapper(*args):
            if args in cache:
                return cache.get(args)
            value = fn(*args)
            cache.put(args, value)
            return value

        wrapper.cache = cache
        return wrapper

    return decorate
""",
    "test_cache.py": """\
from cache import Cache
from memo import memoize


def test_fifo_eviction():
    cache = Cache(2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.get("a")
    cache.put("c", 3)
    assert cache.keys() == ["b", "c"]


def test_memoize():
    calls = []

    @memoize(2)
    def double(x):
        calls.append(x)
        return x * 2

    assert [double(1), double(1), double(2)] == [2, 2, 4]
    assert calls == [1, 2]
""",
}

TEXT = {
    "textutils.py": """\
def truncate_words(text, n):
    return " ".join(text.split()[:n])


def title_case(text):
    return " ".join(word.capitalize() for word in text.split())
""",
    "report.py": """\
def anchor(title):
    return "#" + title.strip().lower().replace(" ", "-")


def toc(titles):
    return [f"- [{title}]({anchor(title)})" for title in titles]
""",
    "test_textutils.py": """\
import report
import textutils


def test_words():
    assert textutils.truncate_words("a  b c d", 2) == "a b"
    assert textutils.title_case("hello big world") == "Hello Big World"


def test_toc():
    assert report.toc(["Hello World"]) == ["- [Hello World](#hello-world)"]
""",
}

CONF = {
    "errors.py": """\
class ConfigError(Exception):
    pass
""",
    "miniconf.py": """\
from errors import ConfigError


def parse(text):
    result = {}
    section = "default"
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            result.setdefault(section, {})
            continue
        if "=" not in line:
            raise ConfigError(f"line {number}: expected key = value")
        key, value = line.split("=", 1)
        result.setdefault(section, {})[key.strip()] = value.strip()
    return result


def load(path):
    with open(path, encoding="utf-8") as handle:
        return parse(handle.read())
""",
    "test_miniconf.py": """\
import pytest

import miniconf
from errors import ConfigError


def test_parse():
    text = "# c\\nname = x\\n[db]\\nhost = h ; keep\\n"
    assert miniconf.parse(text) == {"default": {"name": "x"}, "db": {"host": "h ; keep"}}


def test_bad_line():
    with pytest.raises(ConfigError):
        miniconf.parse("oops")


def test_load(tmp_path):
    path = tmp_path / "a.ini"
    path.write_text("k = v\\n", encoding="utf-8")
    assert miniconf.load(path) == {"default": {"k": "v"}}
""",
}

RETRY = {
    "client.py": """\
class TransientError(Exception):
    pass


class Client:
    def __init__(self, failures=None):
        self.failures = dict(failures or {})
        self.calls = []

    def fetch(self, name):
        self.calls.append(name)
        if self.failures.get(name, 0) > 0:
            self.failures[name] -= 1
            raise TransientError(name)
        return name.upper()
""",
    "jobs.py": """\
def run(client, names):
    return {name: client.fetch(name) for name in names}
""",
    "test_jobs.py": """\
import jobs
from client import Client


def test_run():
    assert jobs.run(Client(), ["a", "b"]) == {"a": "A", "b": "B"}
""",
}

EMITTER = {
    "emitter.py": """\
class Emitter:
    def __init__(self):
        self._handlers = {}

    def on(self, event, fn):
        self._handlers.setdefault(event, []).append(fn)

    def emit(self, event, *args, **kwargs):
        handlers = list(self._handlers.get(event, []))
        for fn in handlers:
            fn(*args, **kwargs)
        return len(handlers)

    def listeners(self, event):
        return list(self._handlers.get(event, []))
""",
    "plugins.py": """\
def attach_logger(emitter, lines):
    def record(*args):
        lines.append(" ".join(str(arg) for arg in args))

    emitter.on("log", record)
    return record
""",
    "test_emitter.py": """\
import plugins
from emitter import Emitter


def test_emit_counts():
    seen = []
    emitter = Emitter()
    emitter.on("x", seen.append)
    assert emitter.emit("x", 1) == 1
    assert emitter.emit("y", 2) == 0
    assert seen == [1]


def test_logger():
    lines = []
    emitter = Emitter()
    plugins.attach_logger(emitter, lines)
    emitter.emit("log", "a", 2)
    assert lines == ["a 2"]
""",
}

RENAME = {
    "pricing.py": """\
def calc_total(items, tax_percent=0):
    subtotal = sum(price * qty for price, qty in items)
    return subtotal + subtotal * tax_percent // 100
""",
    "checkout.py": """\
from pricing import calc_total


def summary(items, tax_percent):
    total = calc_total(items, tax_percent)
    return f"{len(items)} lines, total {total}"
""",
    "report.py": """\
import pricing


# totals come from calc_total
def line(name, items):
    return f"{name}: {pricing.calc_total(items)}"
""",
    "test_pricing.py": """\
import checkout
import pricing
import report


def test_total():
    assert pricing.calc_total([(250, 2), (100, 1)], 10) == 660


def test_users():
    assert checkout.summary([(100, 1)], 0) == "1 lines, total 100"
    assert report.line("a", [(5, 3)]) == "a: 15"
""",
}

BUFFER = {
    "buffer.py": """\
class Buffer:
    def __init__(self, text=""):
        self._text = text

    @property
    def text(self):
        return self._text

    def insert(self, pos, s):
        if not 0 <= pos <= len(self._text):
            raise IndexError(pos)
        self._text = self._text[:pos] + s + self._text[pos:]

    def delete(self, start, end):
        if not 0 <= start <= end <= len(self._text):
            raise IndexError((start, end))
        self._text = self._text[:start] + self._text[end:]
""",
    "commands.py": """\
def run(buf, script):
    for line in script.splitlines():
        parts = line.split(" ", 2)
        if parts[0] == "ins":
            buf.insert(int(parts[1]), parts[2])
        elif parts[0] == "del":
            buf.delete(int(parts[1]), int(parts[2]))
        else:
            raise ValueError(f"unknown command: {line}")
""",
    "test_buffer.py": """\
import pytest

import commands
from buffer import Buffer


def test_edits():
    buf = Buffer("hello")
    buf.insert(5, " world")
    buf.delete(0, 1)
    assert buf.text == "ello world"


def test_bounds():
    with pytest.raises(IndexError):
        Buffer("ab").delete(1, 5)


def test_script():
    buf = Buffer()
    commands.run(buf, "ins 0 abc\\ndel 1 2")
    assert buf.text == "ac"
    with pytest.raises(ValueError):
        commands.run(buf, "zap")
""",
}

PROJECTS = {
    "control-01": CLI,
    "control-02": CACHE,
    "control-03": TEXT,
    "control-04": CONF,
    "control-05": RETRY,
    "control-06": EMITTER,
    "control-07": RENAME,
    "control-08": BUFFER,
}
