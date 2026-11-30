"""The hidden tests of the control tasks, keyed by task id. Standard library only."""

HIDDEN = {
    "control-01": """\
import json

import cli

ALL = [
    {"name": "bolt", "qty": 40},
    {"name": "nut", "qty": 5},
    {"name": "washer", "qty": 12},
    {"name": "screw", "qty": 0},
    {"name": "rivet", "qty": 7},
]


def test_list_json(capsys):
    assert cli.main(["list", "--json"]) == 0
    out = capsys.readouterr().out
    assert len(out.strip().splitlines()) == 1
    assert json.loads(out) == ALL


def test_list_json_filtered_either_order(capsys):
    for argv in (["list", "--json", "--max-qty", "7"], ["list", "--max-qty", "7", "--json"]):
        assert cli.main(argv) == 0
        assert json.loads(capsys.readouterr().out) == [ALL[1], ALL[3], ALL[4]]


def test_count_json(capsys):
    assert cli.main(["count", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"count": 5}
    assert cli.main(["count", "--json", "--max-qty", "7"]) == 0
    assert json.loads(capsys.readouterr().out) == {"count": 3}


def test_text_unchanged(capsys):
    cli.main(["count", "--max-qty", "0"])
    assert capsys.readouterr().out == "1 items\\n"
    cli.main(["list", "--max-qty", "5"])
    assert capsys.readouterr().out == "nut: 5\\nscrew: 0\\n"
""",
    "control-02": """\
import pytest

from cache import Cache
from memo import memoize


def test_lru_get_refreshes():
    cache = Cache(2, policy="lru")
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("a") == 1
    cache.put("c", 3)
    assert cache.keys() == ["a", "c"]
    assert "b" not in cache


def test_lru_put_existing_refreshes_and_updates():
    cache = Cache(2, policy="lru")
    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("a", 9)
    cache.put("c", 3)
    assert cache.keys() == ["a", "c"]
    assert cache.get("a") == 9
    assert len(cache) == 2


def test_contains_does_not_refresh():
    cache = Cache(2, policy="lru")
    cache.put("a", 1)
    cache.put("b", 2)
    assert "a" in cache
    cache.put("c", 3)
    assert cache.keys() == ["b", "c"]


def test_missing_get_inserts_nothing():
    cache = Cache(2, policy="lru")
    assert cache.get("zz", 5) == 5
    assert len(cache) == 0


def test_fifo_is_the_default():
    for cache in (Cache(2), Cache(2, policy="fifo")):
        cache.put("a", 1)
        cache.put("b", 2)
        cache.get("a")
        cache.put("c", 3)
        assert cache.keys() == ["b", "c"]


def test_bad_policy_and_capacity():
    with pytest.raises(ValueError):
        Cache(2, policy="random")
    with pytest.raises(ValueError):
        Cache(0, policy="lru")


def test_memoize_policy():
    calls = []

    @memoize(2, policy="lru")
    def double(x):
        calls.append(x)
        return x * 2

    for x in (1, 2, 1, 3, 1, 2):
        double(x)
    assert calls == [1, 2, 3, 2]
""",
    "control-03": """\
import pytest

import report
import textutils
from textutils import slugify


def test_basic_rules():
    assert slugify("Hello, World!") == "hello-world"
    assert slugify("  Multiple   spaces -- and___punct  ") == "multiple-spaces-and-punct"
    assert slugify("Python 3.12 Release") == "python-3-12-release"
    assert slugify("Cr\\u00e8me Br\\u00fbl\\u00e9e") == "creme-brulee"
    assert slugify("") == ""
    assert slugify("!!!") == ""


def test_max_len_keeps_whole_words():
    text = "the quick brown fox"
    assert slugify(text, 10) == "the-quick"
    assert slugify(text, 12) == "the-quick"
    assert slugify(text, 15) == "the-quick-brown"
    assert slugify(text, 19) == "the-quick-brown-fox"
    assert slugify(text, 100) == "the-quick-brown-fox"
    assert slugify(text, max_len=3) == "the"


def test_max_len_hard_cuts_a_long_first_word():
    assert slugify("extraordinary day", 5) == "extra"


def test_max_len_must_be_positive():
    with pytest.raises(ValueError):
        slugify("abc", 0)


def test_existing_helpers_and_anchor():
    assert textutils.title_case("a b") == "A B"
    assert report.anchor("Hello, World!") == "#hello-world"
    assert report.anchor("  Caf\\u00e9 Menu ") == "#cafe-menu"
    assert report.toc(["A B"]) == ["- [A B](#a-b)"]
""",
    "control-04": """\
import pytest

import miniconf
from errors import ConfigError


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_include_overrides_earlier_and_is_overridden_later(tmp_path):
    put(tmp_path / "main.ini", "a = 1\\n@include base.ini\\nb = 2\\n")
    put(tmp_path / "base.ini", "a = base\\nc = 3\\n[db]\\nhost = h\\n")
    want = {"default": {"a": "base", "b": "2", "c": "3"}, "db": {"host": "h"}}
    assert miniconf.load(tmp_path / "main.ini") == want
    put(tmp_path / "late.ini", "@include base.ini\\na = late\\n")
    assert miniconf.load(tmp_path / "late.ini")["default"]["a"] == "late"


def test_current_section_survives_an_include(tmp_path):
    put(tmp_path / "main.ini", "[s]\\nx = 1\\n@include extra.ini\\ny = 2\\n")
    put(tmp_path / "extra.ini", "[s]\\nx = 9\\n[other]\\nz = 1\\n")
    assert miniconf.load(tmp_path / "main.ini") == {"s": {"x": "9", "y": "2"}, "other": {"z": "1"}}


def test_nested_includes_resolve_from_the_including_file(tmp_path):
    put(tmp_path / "main.ini", "@include sub/a.ini\\n")
    put(tmp_path / "sub" / "a.ini", "one = 1\\n@include b.ini\\n")
    put(tmp_path / "sub" / "b.ini", "two = 2\\n")
    assert miniconf.load(tmp_path / "main.ini") == {"default": {"one": "1", "two": "2"}}


def test_same_file_twice_is_not_a_cycle(tmp_path):
    put(tmp_path / "main.ini", "@include b.ini\\n@include b.ini\\n")
    put(tmp_path / "b.ini", "k = v\\n")
    assert miniconf.load(tmp_path / "main.ini") == {"default": {"k": "v"}}


def test_cycles_are_errors(tmp_path):
    put(tmp_path / "a.ini", "@include b.ini\\n")
    put(tmp_path / "b.ini", "@include a.ini\\n")
    put(tmp_path / "self.ini", "@include self.ini\\n")
    for name in ("a.ini", "self.ini"):
        with pytest.raises(ConfigError, match="cycle"):
            miniconf.load(tmp_path / name)


def test_missing_file_and_bare_parse(tmp_path):
    put(tmp_path / "m.ini", "@include nope.ini\\n")
    with pytest.raises(ConfigError):
        miniconf.load(tmp_path / "m.ini")
    with pytest.raises(ConfigError):
        miniconf.parse("@include x.ini")


def test_parse_with_base_dir(tmp_path):
    put(tmp_path / "x.ini", "k = v\\n")
    assert miniconf.parse("@include x.ini", base_dir=tmp_path) == {"default": {"k": "v"}}
""",
    "control-05": """\
import pytest

import jobs
from client import Client, TransientError
from retry import retry


def flaky(fails, exc=ValueError):
    state = {"calls": 0}

    def fn(*args, **kwargs):
        state["calls"] += 1
        if state["calls"] <= fails:
            raise exc(f"try {state['calls']}")
        return (args, kwargs)

    fn.__doc__ = "doc"
    return fn, state


def test_success_needs_no_sleep():
    sleeps = []
    fn, state = flaky(0)
    wrapped = retry(times=3, delay=1, sleep=sleeps.append)(fn)
    assert wrapped(1, k=2) == ((1,), {"k": 2})
    assert sleeps == [] and state["calls"] == 1


def test_backoff_schedule():
    sleeps = []
    fn, state = flaky(3)
    wrapped = retry(times=4, delay=1, backoff=2, sleep=sleeps.append)(fn)
    wrapped()
    assert sleeps == [1, 2, 4] and state["calls"] == 4


def test_exhausted_reraises_last_without_a_final_sleep():
    sleeps = []
    fn, state = flaky(10)
    wrapped = retry(times=3, delay=1, backoff=2, sleep=sleeps.append)(fn)
    with pytest.raises(ValueError, match="try 3"):
        wrapped()
    assert sleeps == [1, 2] and state["calls"] == 3


def test_other_exceptions_propagate_at_once():
    sleeps = []
    fn, state = flaky(5)
    wrapped = retry(times=5, delay=1, exceptions=(KeyError,), sleep=sleeps.append)(fn)
    with pytest.raises(ValueError):
        wrapped()
    assert sleeps == [] and state["calls"] == 1


def test_defaults_and_metadata():
    sleeps = []
    fn, _ = flaky(1)
    wrapped = retry(times=2, sleep=sleeps.append)(fn)
    wrapped()
    assert sleeps == [0.0]
    assert wrapped.__name__ == "fn" and wrapped.__doc__ == "doc"


def test_times_validated_when_decorating():
    with pytest.raises(ValueError):
        retry(times=0)


def test_jobs_run_retries_with_injected_sleep():
    sleeps = []
    client = Client({"a": 2})
    assert jobs.run(client, ["a", "b"], sleep=sleeps.append) == {"a": "A", "b": "B"}
    assert sleeps == [0.5, 1.0] and client.calls == ["a", "a", "a", "b"]


def test_jobs_run_gives_up_after_three_attempts():
    sleeps = []
    client = Client({"a": 5})
    with pytest.raises(TransientError):
        jobs.run(client, ["a"], sleep=sleeps.append)
    assert client.calls == ["a", "a", "a"] and sleeps == [0.5, 1.0]
""",
    "control-06": """\
import plugins
from emitter import Emitter


def test_once_fires_once():
    seen = []
    emitter = Emitter()
    emitter.once("x", lambda *a, **k: seen.append((a, k)))
    assert emitter.emit("x", 1, z=2) == 1
    assert emitter.emit("x", 3) == 0
    assert seen == [((1,), {"z": 2})]


def test_off_one_function_counts_removals():
    emitter = Emitter()

    def h(): ...

    emitter.on("x", h)
    emitter.on("x", h)
    emitter.on("x", print)
    assert emitter.off("x", h) == 2
    assert emitter.listeners("x") == [print]
    assert emitter.off("x", h) == 0
    assert emitter.off("nothing", h) == 0


def test_off_without_a_function_clears_the_event():
    emitter = Emitter()
    emitter.on("x", print)
    emitter.once("x", repr)
    emitter.on("y", print)
    assert emitter.off("x") == 2
    assert emitter.listeners("x") == [] and emitter.listeners("y") == [print]


def test_off_removes_a_pending_once_and_listeners_show_originals():
    emitter = Emitter()

    def h(): ...

    def g(): ...

    emitter.once("x", h)
    emitter.on("x", g)
    assert emitter.listeners("x") == [h, g]
    assert emitter.off("x", h) == 1
    assert emitter.emit("x") == 1


def test_removing_during_emit_uses_a_snapshot():
    emitter = Emitter()
    seen = []

    def first():
        seen.append("first")
        emitter.off("x", second)
        emitter.on("x", late)

    def second():
        seen.append("second")

    def late():
        seen.append("late")

    emitter.on("x", first)
    emitter.on("x", second)
    assert emitter.emit("x") == 2
    assert seen == ["first", "second"]
    assert emitter.emit("x") == 2 and seen[2:] == ["first", "late"]


def test_once_is_safe_against_reentrant_emit():
    emitter = Emitter()
    seen = []

    def h():
        seen.append(1)
        emitter.emit("x")

    emitter.once("x", h)
    emitter.emit("x")
    assert seen == [1]


def test_logger_plugin_detach():
    lines = []
    emitter = Emitter()
    record = plugins.attach_logger(emitter, lines)
    emitter.emit("log", "a")
    assert plugins.detach_logger(emitter, record) == 1
    emitter.emit("log", "b")
    assert lines == ["a"]
""",
    "control-07": """\
import re
from pathlib import Path

import checkout
import pricing
import report


def test_new_name_and_alias():
    assert pricing.compute_order_total([(250, 2), (100, 1)], 10) == 660
    assert pricing.compute_order_total([]) == 0
    assert pricing.calc_total is pricing.compute_order_total


def test_old_name_survives_only_as_the_alias_line():
    lines = [x for x in Path("pricing.py").read_text(encoding="utf-8").splitlines() if "calc_total" in x]
    assert len(lines) == 1 and re.fullmatch(r"calc_total\\s*=\\s*compute_order_total", lines[0].strip())


def test_other_modules_no_longer_mention_it():
    for name in ("checkout.py", "report.py"):
        assert "calc_total" not in Path(name).read_text(encoding="utf-8")


def test_callers_still_work():
    assert checkout.summary([(100, 2), (50, 1)], 20) == "2 lines, total 300"
    assert report.line("x", [(5, 3)]) == "x: 15"
""",
    "control-08": """\
import pytest

import commands
from buffer import Buffer


def test_undo_redo_walk():
    buf = Buffer("hello")
    buf.insert(5, " world")
    buf.delete(0, 6)
    assert buf.text == "world"
    assert buf.undo() and buf.text == "hello world"
    assert buf.undo() and buf.text == "hello"
    assert not buf.undo() and not buf.can_undo
    assert buf.can_redo
    assert buf.redo() and buf.text == "hello world"
    assert buf.redo() and buf.text == "world"
    assert not buf.redo() and not buf.can_redo


def test_new_edit_clears_redo():
    buf = Buffer("ab")
    buf.insert(2, "c")
    buf.undo()
    assert buf.can_redo
    buf.insert(0, "x")
    assert not buf.can_redo and not buf.redo()
    assert buf.text == "xab"


def test_no_ops_and_failures_are_not_steps():
    buf = Buffer("abc")
    buf.insert(1, "")
    buf.delete(2, 2)
    with pytest.raises(IndexError):
        buf.insert(9, "x")
    with pytest.raises(IndexError):
        buf.delete(2, 1)
    assert not buf.can_undo and not buf.undo()
    buf.insert(0, "z")
    buf.undo()
    buf.insert(0, "")
    assert buf.can_redo


def test_history_limit_drops_the_oldest():
    buf = Buffer(history_limit=2)
    for ch in "abc":
        buf.insert(len(buf.text), ch)
    assert [buf.undo(), buf.undo(), buf.undo()] == [True, True, False]
    assert buf.text == "a"
    with pytest.raises(ValueError):
        Buffer(history_limit=0)


def test_default_limit_is_100():
    buf = Buffer()
    for _ in range(105):
        buf.insert(0, "x")
    undone = 0
    while buf.undo():
        undone += 1
    assert undone == 100 and buf.text == "x" * 5


def test_script_commands():
    buf = Buffer()
    commands.run(buf, "ins 0 ab\\nins 2 cd\\nundo")
    assert buf.text == "ab"
    commands.run(buf, "redo")
    assert buf.text == "abcd"
    with pytest.raises(ValueError):
        commands.run(buf, "zap")
""",
}
