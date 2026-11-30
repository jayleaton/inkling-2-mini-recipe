"""Seeded-bug tasks over four small public libraries: the agent finds the bug, the repository's own tests grade it."""

import shutil
from pathlib import Path
from typing import NamedTuple

from . import REPOS, Task, git_init, pytest

ENDING = "Fix the bug in this repository. Do not change the tests."
CONFIGS = ("pyproject.toml", "setup.cfg", "tox.ini", "pytest.ini", "conftest.py")
SRC = ("-o", "pythonpath=src")


class Bug(NamedTuple):
    repo: str
    file: str
    old: str
    new: str
    tests: tuple[str, ...]
    issue: str


BUGS = (
    Bug(
        "more-itertools",
        "more_itertools/more.py",
        "stop += q + 1 if i <= r else q",
        "stop += q + 1 if i < r else q",
        ("tests/test_more.py",),
        """`divide` hands the extra items to the wrong parts when the length does not split evenly.

```python
from more_itertools import divide

print([list(part) for part in divide(3, range(10))])
```

This prints `[[0, 1, 2], [3, 4, 5], [6, 7, 8]]`, and the item `9` is gone. The parts should hold every item, with the
first parts being the longer ones: I expect `[[0, 1, 2, 3], [4, 5, 6], [7, 8, 9]]`.""",
    ),
    Bug(
        "more-itertools",
        "more_itertools/more.py",
        "counts = Counter(chain.from_iterable(map(set, pool)))",
        "counts = Counter(chain.from_iterable(pool))",
        ("tests/test_more.py",),
        """`unique_to_each` loses items that repeat inside the one iterable that owns them.

```python
from more_itertools import unique_to_each

print(unique_to_each("mississippi", "missouri"))
```

This prints `[[], ['o', 'u', 'r']]`. The letter `p` only occurs in the first word, so I expect it to be kept, with
its repeat: `[['p', 'p'], ['o', 'u', 'r']]`.""",
    ),
    Bug(
        "more-itertools",
        "more_itertools/more.py",
        "            yield from cache\n            cache_clear()\n            yield x",
        "            yield from cache\n            yield x",
        ("tests/test_more.py",),
        """`rstrip` repeats items when the value to strip also shows up in the middle of the input.

```python
from more_itertools import rstrip

print(list(rstrip([1, None, 2, None, 3, None], lambda x: x is None)))
```

This prints `[1, None, 2, None, None, 3]`. I expect `[1, None, 2, None, 3]`: only the trailing `None` should go.""",
    ),
    Bug(
        "more-itertools",
        "more_itertools/more.py",
        "n - 1 if step >= n else step - 1)",
        "n - 1 if step >= n else step)",
        ("tests/test_more.py",),
        """`windowed` with a `step` smaller than the window size emits one window too many at the end.

```python
from more_itertools import windowed

print(list(windowed([1, 2, 3, 4, 5], 3, fillvalue="x", step=2)))
```

This prints `[(1, 2, 3), (3, 4, 5), (5, 'x', 'x')]`. The last window only repeats the final item, and I expect
`[(1, 2, 3), (3, 4, 5)]`.""",
    ),
    Bug(
        "toolz",
        "toolz/itertoolz.py",
        "if val not in seen:\n                seen_add(val)",
        "if val not in seen:\n                seen_add(item)",
        ("toolz/tests/test_itertoolz.py",),
        """`unique` with a `key` function stops de-duplicating by that key.

```python
from toolz import unique

print(list(unique(["cat", "mouse", "dog", "hen"], key=len)))
```

This prints all four words. Only the first word of each length should be kept: `['cat', 'mouse']`.""",
    ),
    Bug(
        "toolz",
        "toolz/dicttoolz.py",
        "inner[k] = func(default)",
        "inner[k] = func(None)",
        ("toolz/tests/test_dicttoolz.py",),
        """`update_in` ignores its `default` argument when a key is missing.

```python
from toolz import update_in

print(update_in({}, ["a", "b"], lambda n: n + 1, default=0))
```

This raises `TypeError: unsupported operand type(s) for +: 'NoneType' and 'int'`. I expect `{'a': {'b': 1}}`.""",
    ),
    Bug(
        "toolz",
        "toolz/itertoolz.py",
        "if N < 2:",
        "if N < 1:",
        ("toolz/tests/test_itertoolz.py",),
        """`diff` accepts a single sequence without complaint.

```python
from toolz import diff

print(list(diff((1, 2, 3))))
```

This prints `[]`. Comparing needs at least two sequences, so I expect
`TypeError: Too few sequences given (min 2 required)`.""",
    ),
    Bug(
        "toolz",
        "toolz/functoolz.py",
        "frozenset(kwargs.items()) if kwargs else None",
        "frozenset(kwargs) if kwargs else None",
        ("toolz/tests/test_functoolz.py",),
        """A `memoize`d function returns stale results when only a keyword argument changes.

```python
from toolz import memoize


@memoize
def scale(x, factor=1):
    return x * factor


print(scale(2, factor=3), scale(2, factor=5))
```

This prints `6 6`. I expect `6 10`.""",
    ),
    Bug(
        "boltons",
        "boltons/mathutils.py",
        "bisect.bisect_right(options, x)\n    if not i:",
        "bisect.bisect_left(options, x)\n    if not i:",
        ("tests/test_mathutils.py",),
        """`mathutils.floor` with `options` skips an option that equals the value.

```python
from boltons import mathutils

print(mathutils.floor(3, options=[1, 3, 5]))
```

This prints `1`. The largest option that is less than or equal to 3 is `3`, so I expect `3`.""",
    ),
    Bug(
        "boltons",
        "boltons/iterutils.py",
        "if i + chunk_size >= input_stop:",
        "if i + chunk_size > input_stop:",
        ("tests/test_iterutils.py",),
        """`chunk_ranges` yields an extra range after the input is already covered when chunks overlap.

```python
from boltons.iterutils import chunk_ranges

print(list(chunk_ranges(8, 5, overlap_size=2)))
```

This prints `[(0, 5), (3, 8), (6, 8)]`. The range `(6, 8)` is redundant, since `(3, 8)` already reaches the
end of the input. I expect `[(0, 5), (3, 8)]`.""",
    ),
    Bug(
        "boltons",
        "boltons/strutils.py",
        "text.rfind(' ', 0, limit + 1)",
        "text.rfind(' ', 0, limit)",
        ("tests/test_strutils.py",),
        """`ellipsize` cuts too early when a space falls exactly where the text has to end.

```python
from boltons.strutils import ellipsize

print(repr(ellipsize("Hello world foo", 12)))
```

This prints `'Hello…'`. The text `'Hello world…'` is exactly 12 characters, so it fits, and I expect that.""",
    ),
    Bug(
        "cachetools",
        "src/cachetools/__init__.py",
        "self.__order.move_to_end(key)\n        except KeyError:",
        "self.__order.move_to_end(key, last=False)\n        except KeyError:",
        (*SRC, "tests/test_lru.py"),
        """`LRUCache` evicts the item I just read instead of the one I have not touched for longest.

```python
from cachetools import LRUCache

cache = LRUCache(maxsize=2)
cache["a"] = 1
cache["b"] = 2
cache["a"]
cache["c"] = 3
print(sorted(cache))
```

This prints `['b', 'c']`. Reading `"a"` made it the most recently used, so I expect `['a', 'c']`.""",
    ),
    Bug(
        "cachetools",
        "src/cachetools/__init__.py",
        "key = next(iter(curr.keys))  # least",
        "key = next(reversed(curr.keys))  # least",
        (*SRC, "tests/test_lfu.py"),
        """`LFUCache` evicts the wrong item when several items have been used equally often.

```python
from cachetools import LFUCache

cache = LFUCache(maxsize=2)
cache["a"] = 1
cache["b"] = 2
cache["c"] = 3
print(sorted(cache))
```

This prints `['a', 'c']`. Neither `"a"` nor `"b"` was read, so they tie on use count and the older one, `"a"`,
should be the one to go: I expect `['b', 'c']`.""",
    ),
    Bug(
        "cachetools",
        "src/cachetools/__init__.py",
        "return self.timer() < link.expires",
        "return self.timer() <= link.expires",
        (*SRC, "tests/test_ttl.py"),
        """A `TTLCache` item is still reported as present at the exact moment its time to live runs out.

```python
from cachetools import TTLCache

now = 0
cache = TTLCache(maxsize=2, ttl=2, timer=lambda: now)
cache["a"] = 1
now = 2
print("a" in cache)
```

This prints `True`. The item was stored at time 0 with a ttl of 2, so it has expired at time 2 and I expect
`False`.""",
    ),
)


def _prompt(bug: Bug) -> str:
    return f"{bug.issue}\n\n{ENDING}"


def _swap(work: Path, bug: Bug, old: str, new: str) -> None:
    path = work / bug.file
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise ValueError(f"{bug.repo}/{bug.file}: expected one occurrence of {old!r}, found {text.count(old)}")
    path.write_text(text.replace(old, new), encoding="utf-8")


def _setup(bug: Bug, work: Path) -> None:
    skip = shutil.ignore_patterns(".git", "__pycache__", ".pre-commit-config.yaml")
    shutil.copytree(REPOS / bug.repo, work, ignore=skip, dirs_exist_ok=True)
    _swap(work, bug, bug.old, bug.new)
    git_init(work)


def _check(bug: Bug, work: Path) -> tuple[bool, str]:
    pristine = REPOS / bug.repo
    for arg in bug.tests:
        if arg.endswith(".py"):
            folder = Path(arg).parent
            shutil.rmtree(work / folder, ignore_errors=True)
            shutil.copytree(pristine / folder, work / folder, ignore=shutil.ignore_patterns("__pycache__"))
    for name in CONFIGS:
        if (pristine / name).is_file():
            shutil.copy2(pristine / name, work / name)
    return pytest(work, list(bug.tests))


def _solve(bug: Bug, work: Path) -> None:
    _swap(work, bug, bug.new, bug.old)


def _task(number: int, bug: Bug) -> Task:
    return Task(
        id=f"repo-{number:02d}",
        category="repo",
        prompt=_prompt(bug),
        setup=lambda work: _setup(bug, work),
        check=lambda work: _check(bug, work),
        solve=lambda work: _solve(bug, work),
    )


TASKS: list[Task] = [_task(number, bug) for number, bug in enumerate(BUGS, start=1)]
