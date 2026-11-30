"""The task set: one Task a row, the split across two machines, and what the checks share. Standard library only."""

import hashlib
import importlib
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

SETS = {
    "main": (("repo", "control", "csv", "math", "chain", "fc"), ("repo", "control", "csvq", "mathq", "chain", "fc")),
    "hard": (("fch",), ("fch",)),  # the second stage: function calling with bulk arithmetic
}
SET = os.environ.get("AL_SET", "main")
CATEGORIES, FAMILIES = SETS[SET]
REPOS = Path(os.environ.get("AL_REPOS", "/opt/repos"))  # the sandbox image's pinned public repositories


@dataclass(frozen=True)
class Task:
    """One task: `setup` writes the workspace, `check` grades it, `solve` is the reference the validation runs."""

    id: str
    category: str
    prompt: str
    setup: Callable[[Path], None]
    check: Callable[[Path], tuple[bool, str]]
    solve: Callable[[Path], None]
    driver: str = "opencode"
    tools: tuple[dict, ...] = ()  # fc only: OpenAI function definitions
    call: Callable[[str, dict], str] | None = None  # fc only: runs one of them


def load() -> dict[str, Task]:
    """Every task by id, in category order."""
    tasks: dict[str, Task] = {}
    for family in FAMILIES:
        for task in importlib.import_module(f"tasks.{family}").TASKS:
            if task.id in tasks or task.category not in CATEGORIES:
                raise ValueError(f"{task.id}: a repeated id or an unknown category")
            tasks[task.id] = task
    return tasks


def split(ids_by_category: dict[str, list[str]]) -> dict[str, list[list[str]]]:
    """Machine -> its two blocks: a category's ids by sha256 of agentic-lane:ID, dealt to s1b1, s2b1, s1b2, s2b2."""
    cells: dict[str, list[list[str]]] = {"s1": [[], []], "s2": [[], []]}
    for category in CATEGORIES:
        ids = sorted(ids_by_category.get(category, []), key=_rank)
        for at, task_id in enumerate(ids):
            cells["s1" if at % 2 == 0 else "s2"][(at // 2) % 2].append(task_id)
    return cells


def _rank(task_id: str) -> str:
    return hashlib.sha256(f"agentic-lane:{task_id}".encode()).hexdigest()


def by_category(tasks: dict[str, Task]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for task in tasks.values():
        out.setdefault(task.category, []).append(task.id)
    return out


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def sh(argv: list[str], cwd: Path, timeout: int = 600, env: dict | None = None) -> subprocess.CompletedProcess:
    """A command in the workspace with its output captured; a timeout comes back as exit code 124."""
    try:
        return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False, env=env)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(argv, 124, "", f"timeout after {timeout} s")


def pytest(work: Path, paths: list[str], timeout: int = 600) -> tuple[bool, str]:
    """Whether pytest passes on `paths`, compiled afresh (no bytecode the workspace holds is read); the last line."""
    with tempfile.TemporaryDirectory() as fresh:
        env = {**os.environ, "PYTHONPYCACHEPREFIX": fresh}
        done = sh([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *paths], work, timeout, env)
    lines = (done.stdout + done.stderr).strip().splitlines()
    return done.returncode == 0, (lines[-1] if lines else f"exit {done.returncode}")[:200]


def git_init(work: Path) -> None:
    """A fresh one-commit repository over the workspace, so the agent has git and no history to read."""
    who = ["-c", "user.name=bench", "-c", "user.email=bench", "-c", "commit.gpgsign=false"]
    commit = ["git", *who, "commit", "-q", "-m", "initial"]
    for argv in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"], commit):
        done = sh(argv, work)
        if done.returncode != 0:
            raise RuntimeError(f"{' '.join(argv)}: {done.stderr.strip()[:200]}")


def number(text: str) -> float | None:
    """The number a one-value answer file holds, commas, spaces and a currency sign allowed; None when it is not one."""
    cleaned = text.strip().replace(",", "").replace("$", "").replace(" ", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def answer_is(path: Path, want: object, tolerance: float = 0.0) -> tuple[bool, str]:
    """Whether the file's value is `want`: numbers within `tolerance`, anything else as stripped text."""
    if not path.exists():
        return False, f"{path.name} is missing"
    got = path.read_text(encoding="utf-8", errors="replace").strip()
    if isinstance(want, int | float) and not isinstance(want, bool):
        value = number(got)
        ok = value is not None and abs(value - want) <= tolerance
        return ok, f"got {got[:60]!r}, want {want}"
    return got == str(want), f"got {got[:60]!r}, want {want!r}"


def json_is(path: Path, want: dict, tolerance: float = 0.0) -> tuple[bool, str]:
    """Whether the JSON object in `path` holds each of `want`'s keys with its value (numbers within `tolerance`)."""
    if not path.exists():
        return False, f"{path.name} is missing"
    try:
        got = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except ValueError:
        return False, f"{path.name} is not JSON"
    if not isinstance(got, dict):
        return False, f"{path.name} is not an object"
    for key, value in want.items():
        have = got.get(key)
        numeric = isinstance(value, int | float) and not isinstance(value, bool)
        if numeric and isinstance(have, int | float) and not isinstance(have, bool):
            if abs(have - value) > tolerance:
                return False, f"{key}: got {have}, want {value}"
        elif have != value:
            return False, f"{key}: got {str(have)[:60]!r}, want {value!r}"
    return True, "every key matches"
