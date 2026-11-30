"""The control family: a small feature in a scaffold project, graded by hidden tests. No computation is needed."""

from collections.abc import Callable
from pathlib import Path

from tasks import Task, git_init, pytest, write
from tasks.control_hidden import HIDDEN
from tasks.control_ref import SOLUTION
from tasks.control_src import PROJECTS

TAIL = " Existing behaviour and the visible tests must keep passing. Run them with `python -m pytest`."

PROMPTS = {
    "control-01": (
        "This folder holds a small inventory CLI (`cli.py`, `store.py`). Add a `--json` flag to both the `list` and"
        " the `count` subcommands. With the flag, `main` prints exactly one line to stdout and nothing else: for"
        " `list`, `json.dumps` of the list of `{name, qty}` dicts in the same order as the text output; for `count`,"
        " `json.dumps({'count': N})`. The flag works together with `--max-qty` in either argument order and `main`"
        " still returns 0. Without the flag the output is unchanged."
    ),
    "control-02": (
        "`cache.py` has a bounded `Cache` that evicts first-in-first-out. Add an eviction policy: the constructor"
        " becomes `Cache(capacity, policy='fifo')` and accepts `'fifo'` (today's behaviour, still the default) or"
        " `'lru'`; any other policy raises `ValueError`. Under `'lru'`, a `get` that finds the key and a `put` of an"
        " existing key (which also updates the value) make that key the most recently used; `in` and a `get` that"
        " misses change nothing; a full cache evicts the least recently used key. `keys()` lists keys from next to"
        " be evicted to last. Also let `memo.memoize` take `policy` (`memoize(capacity=128, policy='fifo')`) and"
        " pass it to its cache."
    ),
    "control-03": (
        "Add `slugify(text, max_len=None)` to `textutils.py`. Rules: decompose with Unicode NFKD and drop every"
        " non-ASCII character that remains (so 'Crème' becomes 'creme'); lowercase; every run of characters"
        " outside `a-z0-9` becomes one `-`; strip leading and trailing `-`. With `max_len`, keep the longest prefix"
        " of whole `-` separated words whose length (hyphens included) is at most `max_len`; if even the first word"
        " is longer, cut that word to `max_len` characters. `max_len` below 1 raises `ValueError`. Empty or"
        " all-punctuation text gives `''`. Then make `report.anchor(title)` return `'#' + slugify(title)`."
    ),
    "control-04": (
        "`miniconf.py` parses INI-like text. Add includes: a line whose stripped text starts with `@include `"
        " followed by a path pulls in that file. The path is relative to the directory of the file holding the"
        " line. The included file is parsed on its own (its keys before any section go to `default`) and its"
        " sections are merged key by key into the result at that point, so it overrides earlier values and later"
        " lines override it. The section that was active before the include stays active after it. Includes nest."
        " Signatures: `parse(text, base_dir=None)` (with no `base_dir` an include raises `ConfigError`) and"
        " `load(path)` (includes relative to that file). A cycle, including a file that includes itself, raises"
        " `ConfigError` whose message contains the word `cycle`; a missing file raises `ConfigError`. Including the"
        " same file twice from one file is not a cycle."
    ),
    "control-05": (
        "Create `retry.py` with a decorator factory `retry(times, delay=0.0, backoff=1.0, exceptions=(Exception,),"
        " sleep=time.sleep)`. The wrapped function is called up to `times` attempts in total. When it raises one of"
        " `exceptions` and attempts remain, call `sleep(delay * backoff**k)` where `k` is 0 for the first retry, then"
        " call again; sleep is never called after the last attempt, whose exception is re-raised. Other exceptions"
        " propagate at once without sleeping. Arguments and the return value pass through and `functools.wraps`"
        " metadata is kept. `retry(times=0)` raises `ValueError` as soon as it is called. Then change `jobs.run` to"
        " `run(client, names, sleep=time.sleep)` so each `client.fetch(name)` goes through"
        " `retry(times=3, delay=0.5, backoff=2, exceptions=(TransientError,), sleep=sleep)`; a name that still fails"
        " raises its `TransientError`."
    ),
    "control-06": (
        "Extend `Emitter` in `emitter.py`. `once(event, fn)` registers a handler that runs at most one time: it is"
        " removed before it is called, so an `emit` of the same event from inside it does not run it again."
        " `off(event, fn=None)` removes every registration of `fn` for that event, whether made with `on` or `once`"
        " (compare with `==`), or every handler of the event when `fn` is None, and returns how many it removed"
        " (0 for an unknown event). `listeners(event)` returns the original functions in registration order, never"
        " a wrapper. `emit` calls the handlers registered when it started, even if an earlier one removes them, does"
        " not call ones added during it, and returns how many it called. Also add `detach_logger(emitter, record)` to"
        " `plugins.py`, which removes the handler `attach_logger` returned and returns the number removed."
    ),
    "control-07": (
        "Rename `calc_total` in `pricing.py` to `compute_order_total` and update every use in the project, comments"
        " included. Keep the old name working as an alias, written as the single line"
        " `calc_total = compute_order_total` in `pricing.py`: that must be the only place `calc_total` still"
        " appears anywhere in `pricing.py`, `checkout.py` and `report.py`. Behaviour does not change."
    ),
    "control-08": (
        "Add undo and redo to `Buffer` in `buffer.py`. `Buffer(text='', history_limit=100)`; a limit below 1 raises"
        " `ValueError`. Each `insert` or `delete` that changes the text is one undoable step. An empty insert, a"
        " delete with `start == end`, and an edit that raises `IndexError` are not steps and leave the redo history"
        " alone. A real edit clears the redo history. `undo()` and `redo()` return True when they did something and"
        " False otherwise; `can_undo` and `can_redo` are read-only properties. Only the newest `history_limit` undo"
        " steps are kept. Also let `commands.run` accept the script lines `undo` and `redo`."
    ),
}


def _setup(task_id: str) -> Callable[[Path], None]:
    def setup(work: Path) -> None:
        for name, text in PROJECTS[task_id].items():
            write(work / name, text)
        git_init(work)

    return setup


def _solve(task_id: str) -> Callable[[Path], None]:
    def solve(work: Path) -> None:
        for name, text in SOLUTION[task_id].items():
            write(work / name, text)

    return solve


def _check(task_id: str) -> Callable[[Path], tuple[bool, str]]:
    def check(work: Path) -> tuple[bool, str]:
        visible = [name for name in PROJECTS[task_id] if name.startswith("test_")]
        for name in visible:
            write(work / name, PROJECTS[task_id][name])
        write(work / "test_hidden_zz.py", HIDDEN[task_id])
        ok, reason = pytest(work, [*visible, "test_hidden_zz.py"])
        (work / "test_hidden_zz.py").unlink(missing_ok=True)
        return ok, reason

    return check


TASKS = [
    Task(
        task_id,
        "control",
        PROMPTS[task_id] + TAIL,
        _setup(task_id),
        _check(task_id),
        _solve(task_id),
    )
    for task_id in PROJECTS
]
