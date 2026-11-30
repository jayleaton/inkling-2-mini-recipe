"""The reference solutions of the control tasks, keyed by task id. Standard library only."""

SOLUTION = {
    "control-01": {
        "cli.py": """\
import argparse
import json

import store


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--max-qty", type=int, default=None)
    common.add_argument("--json", action="store_true")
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
    if args.cmd == "list" and args.json:
        print(json.dumps(rows))
    elif args.cmd == "list":
        for row in rows:
            print(f"{row['name']}: {row['qty']}")
    elif args.json:
        print(json.dumps({"count": len(rows)}))
    else:
        print(f"{len(rows)} items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""
    },
    "control-02": {
        "cache.py": """\
from collections import OrderedDict


class Cache:
    def __init__(self, capacity, policy="fifo"):
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        if policy not in ("fifo", "lru"):
            raise ValueError(f"unknown policy: {policy}")
        self.capacity = capacity
        self.policy = policy
        self._data = OrderedDict()

    def get(self, key, default=None):
        if key not in self._data:
            return default
        if self.policy == "lru":
            self._data.move_to_end(key)
        return self._data[key]

    def put(self, key, value):
        if key in self._data:
            self._data[key] = value
            if self.policy == "lru":
                self._data.move_to_end(key)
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


def memoize(capacity=128, policy="fifo"):
    def decorate(fn):
        cache = Cache(capacity, policy=policy)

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
    },
    "control-03": {
        "textutils.py": """\
import re
import unicodedata


def truncate_words(text, n):
    return " ".join(text.split()[:n])


def title_case(text):
    return " ".join(word.capitalize() for word in text.split())


def slugify(text, max_len=None):
    if max_len is not None and max_len < 1:
        raise ValueError("max_len must be at least 1")
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
    if max_len is None or not slug:
        return slug
    words = slug.split("-")
    out = ""
    for word in words:
        candidate = f"{out}-{word}" if out else word
        if len(candidate) > max_len:
            break
        out = candidate
    return out or words[0][:max_len]
""",
        "report.py": """\
from textutils import slugify


def anchor(title):
    return "#" + slugify(title)


def toc(titles):
    return [f"- [{title}]({anchor(title)})" for title in titles]
""",
    },
    "control-04": {
        "miniconf.py": """\
from pathlib import Path

from errors import ConfigError


def parse(text, base_dir=None):
    return _parse(text, None if base_dir is None else Path(base_dir), ())


def load(path):
    path = Path(path).resolve()
    return _parse(path.read_text(encoding="utf-8"), path.parent, (path,))


def _include(name, base_dir, stack):
    if base_dir is None:
        raise ConfigError("@include needs a file")
    path = (base_dir / name).resolve()
    if path in stack:
        raise ConfigError(f"include cycle at {path.name}")
    if not path.is_file():
        raise ConfigError(f"cannot include {name}")
    return _parse(path.read_text(encoding="utf-8"), path.parent, (*stack, path))


def _parse(text, base_dir, stack):
    result = {}
    section = "default"
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("@include "):
            for name, values in _include(line[9:].strip(), base_dir, stack).items():
                result.setdefault(name, {}).update(values)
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
"""
    },
    "control-05": {
        "retry.py": """\
import functools
import time


def retry(times, delay=0.0, backoff=1.0, exceptions=(Exception,), sleep=time.sleep):
    if times < 1:
        raise ValueError("times must be at least 1")

    def decorate(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            for attempt in range(times):
                try:
                    return fn(*args, **kwargs)
                except exceptions:
                    if attempt == times - 1:
                        raise
                    sleep(delay * backoff**attempt)

        return wrapper

    return decorate
""",
        "jobs.py": """\
import time

from client import TransientError
from retry import retry


def run(client, names, sleep=time.sleep):
    fetch = retry(times=3, delay=0.5, backoff=2, exceptions=(TransientError,), sleep=sleep)(client.fetch)
    return {name: fetch(name) for name in names}
""",
    },
    "control-06": {
        "emitter.py": """\
class Emitter:
    def __init__(self):
        self._handlers = {}

    def on(self, event, fn):
        self._handlers.setdefault(event, []).append((fn, fn))

    def once(self, event, fn):
        def wrapper(*args, **kwargs):
            entries = self._handlers.get(event, [])
            entries[:] = [entry for entry in entries if entry[1] is not wrapper]
            return fn(*args, **kwargs)

        self._handlers.setdefault(event, []).append((fn, wrapper))

    def off(self, event, fn=None):
        entries = self._handlers.get(event, [])
        keep = [] if fn is None else [entry for entry in entries if entry[0] != fn]
        self._handlers[event] = keep
        return len(entries) - len(keep)

    def emit(self, event, *args, **kwargs):
        calls = [call for _, call in self._handlers.get(event, [])]
        for call in calls:
            call(*args, **kwargs)
        return len(calls)

    def listeners(self, event):
        return [fn for fn, _ in self._handlers.get(event, [])]
""",
        "plugins.py": """\
def attach_logger(emitter, lines):
    def record(*args):
        lines.append(" ".join(str(arg) for arg in args))

    emitter.on("log", record)
    return record


def detach_logger(emitter, record):
    return emitter.off("log", record)
""",
    },
    "control-07": {
        "pricing.py": """\
def compute_order_total(items, tax_percent=0):
    subtotal = sum(price * qty for price, qty in items)
    return subtotal + subtotal * tax_percent // 100


calc_total = compute_order_total
""",
        "checkout.py": """\
from pricing import compute_order_total


def summary(items, tax_percent):
    total = compute_order_total(items, tax_percent)
    return f"{len(items)} lines, total {total}"
""",
        "report.py": """\
import pricing


# totals come from compute_order_total
def line(name, items):
    return f"{name}: {pricing.compute_order_total(items)}"
""",
    },
    "control-08": {
        "buffer.py": """\
class Buffer:
    def __init__(self, text="", history_limit=100):
        if history_limit < 1:
            raise ValueError("history_limit must be at least 1")
        self._text = text
        self._limit = history_limit
        self._undo = []
        self._redo = []

    @property
    def text(self):
        return self._text

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    def insert(self, pos, s):
        if not 0 <= pos <= len(self._text):
            raise IndexError(pos)
        if not s:
            return
        self._splice(pos, 0, s)
        self._record(("ins", pos, s))

    def delete(self, start, end):
        if not 0 <= start <= end <= len(self._text):
            raise IndexError((start, end))
        if start == end:
            return
        removed = self._text[start:end]
        self._splice(start, len(removed), "")
        self._record(("del", start, removed))

    def undo(self):
        if not self._undo:
            return False
        kind, pos, s = self._undo.pop()
        self._splice(pos, len(s), "") if kind == "ins" else self._splice(pos, 0, s)
        self._redo.append((kind, pos, s))
        return True

    def redo(self):
        if not self._redo:
            return False
        kind, pos, s = self._redo.pop()
        self._splice(pos, 0, s) if kind == "ins" else self._splice(pos, len(s), "")
        self._undo.append((kind, pos, s))
        return True

    def _splice(self, pos, remove, add):
        self._text = self._text[:pos] + add + self._text[pos + remove :]

    def _record(self, step):
        self._undo.append(step)
        del self._undo[: -self._limit]
        self._redo.clear()
""",
        "commands.py": """\
def run(buf, script):
    for line in script.splitlines():
        parts = line.split(" ", 2)
        if parts[0] == "ins":
            buf.insert(int(parts[1]), parts[2])
        elif parts[0] == "del":
            buf.delete(int(parts[1]), int(parts[2]))
        elif parts[0] in ("undo", "redo"):
            getattr(buf, parts[0])()
        else:
            raise ValueError(f"unknown command: {line}")
""",
    },
}
