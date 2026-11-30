"""The chain family: several tools in sequence, each output feeding the next, ending in one answer file."""

import base64
import gzip
import hashlib
import json
import sqlite3
import sys
import tarfile
import tempfile
from collections import Counter
from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from tasks import Task, answer_is, json_is, sh, write
from tasks.chain_data import (
    CONF_REPORT,
    gen_archive,
    gen_cli,
    gen_conf,
    gen_deps,
    gen_git,
    gen_logs,
    gen_manifest,
    gen_sqlite,
    resolve_conf,
)


def _truth(gen: Callable[[Path], object]) -> object:
    with tempfile.TemporaryDirectory() as tmp:
        return gen(Path(tmp))


def _json_check(gen: Callable[[Path], object]) -> Callable[[Path], tuple[bool, str]]:
    return lambda work: json_is(work / "answer.json", _truth(gen))


def _txt_check(gen: Callable[[Path], object]) -> Callable[[Path], tuple[bool, str]]:
    return lambda work: answer_is(work / "answer.txt", _truth(gen))


def _fields(line: str) -> dict[str, str]:
    return dict(part.split("=", 1) for part in line.split() if "=" in part)


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    return (gzip.decompress(raw) if path.suffix == ".gz" else raw).decode()


def _dump(work: Path, name: str, value: object) -> None:
    write(work / name, value if isinstance(value, str) else json.dumps(value))


def _solve_logs(work: Path) -> None:
    pairs = [line.split("=") for line in (work / "conf" / "upstreams.conf").read_text().splitlines() if "=" in line]
    service = {host.strip(): name.strip() for host, name in pairs}
    upstream = {}
    for path in sorted((work / "logs").glob("access-*")):
        for line in _read_text(path).splitlines():
            row = _fields(line)
            upstream[row["id"]] = row["upstream"]
    failed = set()
    for path in sorted((work / "logs").glob("errors-*")):
        rows = [_fields(line) for line in path.read_text().splitlines()]
        failed |= {row["id"] for row in rows if row["level"] == "ERROR" and row["code"] == "E503"}
    name, count = Counter(service[upstream[rid]] for rid in failed).most_common(1)[0]
    _dump(work, "answer.json", {"service": name, "count": count})


def _solve_archive(work: Path) -> None:
    with tarfile.open(work / "bundle.tar.gz") as tar:
        encoded = tar.extractfile("payload.b64").read()
    doc = json.loads(gzip.decompress(base64.b64decode(encoded)))
    token = next(r["token"] for r in doc["records"] if r["id"] == "unit-37")
    _dump(work, "answer.txt", hashlib.sha256(token.encode()).hexdigest())


def _solve_git(work: Path) -> None:
    needle = "FALLBACK_TIMEOUT_MS"
    first = sh(["git", "log", "-S", needle, "--reverse", "--format=%H"], work).stdout.split()[0]
    subject = sh(["git", "show", "-s", "--format=%s", first], work).stdout.strip()
    changed = sh(["git", "show", "--name-only", "--format=", first], work).stdout.split()
    holder = next(path for path in changed if needle in sh(["git", "show", f"{first}:{path}"], work).stdout)
    _dump(work, "answer.json", {"subject": subject, "file": holder})


def _solve_sqlite(work: Path) -> None:
    query = (
        "SELECT c.region, SUM(i.qty * i.unit_cents) AS cents, COUNT(DISTINCT o.id) FROM orders o"
        " JOIN customers c ON c.id = o.customer_id JOIN order_items i ON i.order_id = o.id"
        " WHERE o.status = 'shipped' AND o.placed_on BETWEEN '2025-04-01' AND '2025-06-30'"
        " GROUP BY c.region ORDER BY cents DESC LIMIT 1"
    )
    db = sqlite3.connect(work / "shop.db")
    region, cents, orders = db.execute(query).fetchone()
    db.close()
    _dump(work, "answer.json", {"region": region, "cents": cents, "orders": orders})


def _solve_conf(work: Path) -> None:
    values = resolve_conf(lambda name: (work / "conf" / name).read_text(encoding="utf-8"))
    _dump(work, "answer.json", {key: values[key] for key in CONF_REPORT})


def _solve_manifest(work: Path) -> None:
    root = work / "tree"
    rels = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p.name.endswith(".cfg"))
    lines = "".join(f"{hashlib.sha256((root / rel).read_bytes()).hexdigest()}  {rel}\n" for rel in rels)
    _dump(work, "answer.txt", hashlib.sha256(lines.encode()).hexdigest())


def _check_deps(work: Path) -> tuple[bool, str]:
    truth = _truth(gen_deps)
    path = work / "answer.txt"
    if not path.exists():
        return False, "answer.txt is missing"
    names = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if sorted(names) != truth["names"]:
        return False, f"{len(names)} lines, want each of {len(truth['names'])} packages exactly once"
    at = {name: i for i, name in enumerate(names)}
    for pkg, dep in truth["edges"]:
        if at[dep] > at[pkg]:
            return False, f"{dep} comes after {pkg}"
    return True, "a valid install order"


def _solve_deps(work: Path) -> None:
    deps: dict[str, set[str]] = {}
    for path in sorted((work / "registry").glob("part-*.json")):
        for row in json.loads(path.read_text(encoding="utf-8")):
            deps.setdefault(row["name"], set()).update(row["requires"])
    for line in (work / "registry" / "extra-requires.txt").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] == "requires":
            deps[parts[0]].add(parts[2])
    done: list[str] = []
    pending = sorted(deps)
    while pending:
        nxt = next(name for name in pending if deps[name].issubset(done))
        done.append(nxt)
        pending.remove(nxt)
    _dump(work, "answer.txt", "\n".join(done) + "\n")


def _solve_cli(work: Path) -> None:
    def run(*argv: str) -> str:
        return sh([sys.executable, *argv], work).stdout.strip()

    totals = {}
    for oid in (work / "orders.txt").read_text(encoding="utf-8").split():
        row = json.loads(run("bin/lookup.py", oid))
        rate = Decimal(run("bin/rate.py", row["currency"]))
        line = (Decimal(row["unit_minor"] * row["qty"]) * rate).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        totals[oid] = int(line) + int(run("bin/ship.py", row["zone"], str(row["weight_g"] * row["qty"])))
    _dump(work, "answer.json", {"total_cents": sum(totals.values()), "top_order": max(totals, key=totals.__getitem__)})


def _setup(gen: Callable[[Path], object]) -> Callable[[Path], None]:
    def setup(work: Path) -> None:
        gen(work)

    return setup


PROMPTS = {
    "chain-01": (
        "The folder has request logs in `logs/`: `access-*.log` (one of them gzip-compressed) with one request a line,"
        " including `id=` and `upstream=`, and `errors-*.log` with `level=`, `id=` and `code=` fields. Take the"
        " requests that have at least one `level=ERROR` line with `code=E503` exactly (a request can be logged"
        " more than once; count it once; other levels and other codes do not count). Map each request's upstream to a"
        " service with `conf/upstreams.conf` (`host:port = service`). Find the service with the most such requests."
        ' Write `answer.json` in this folder: `{"service": "<name>", "count": <integer>}`.'
    ),
    "chain-02": (
        "`bundle.tar.gz` holds a file `payload.b64`: base64 text of a gzip-compressed JSON document with a `records`"
        " list. Unpack the layers down to the JSON (ignore `payload.old.b64`, it is stale). Find the record whose"
        " `id` is `unit-37` and take its `token` string. Write the SHA-256 of that token's UTF-8 bytes, as 64"
        " lowercase hex characters and nothing else, to `answer.txt`."
    ),
    "chain-03": (
        "This folder is a git repository with about 25 commits. Find the commit that first introduced the string"
        " `FALLBACK_TIMEOUT_MS` anywhere in the repository (not a commit that merely moved or changed it later, and"
        ' not a similarly named string). Write `answer.json`: `{"subject": "<that commit\'s subject line>",'
        ' "file": "<path of the file that commit added the string to>"}`. Do not rewrite the history.'
    ),
    "chain-04": (
        "`shop.db` is a SQLite database with tables `customers(id, name, region)`, `orders(id, customer_id,"
        " placed_on, status)` and `order_items(order_id, sku, qty, unit_cents)`. Consider only orders with status"
        " `shipped` placed from 2025-04-01 to 2025-06-30 inclusive. Revenue is the sum of `qty * unit_cents` over"
        " their items, attributed to the region of the order's customer. Find the region with the highest revenue."
        ' Write `answer.json`: `{"region": "<name>", "cents": <integer revenue>, "orders": <integer number of'
        " distinct such orders in that region>}`."
    ),
    "chain-05": (
        "`conf/main.conf` is the root of a configuration made of several files. A line is `key = value` (spaces"
        " around `=` optional), a `#` comment, or `include <path>`; an include is replaced in place by the included"
        " file's lines, and its path is relative to the directory of the file that holds the include line. Lines"
        " are applied in order and the last assignment to a key wins. Some files in `conf/` are never reached from"
        " `main.conf`. Write `answer.json` with the effective value of `timeout`, `retries`, `pool_size`,"
        " `log_level`, `region` and `cache_ttl` as JSON strings exactly as written after the `=`, e.g."
        ' `{"timeout": "30s", ...}`.'
    ),
    "chain-06": (
        "Under `tree/` find every file (at any depth, hidden directories included) whose name ends in exactly `.cfg`"
        " (case-sensitive; `.cfg.bak` and `.CFG` do not match). Build a manifest text with one line per file,"
        " `<sha256 hex of the file's bytes>  <path relative to tree/ with / separators>` (two spaces, no leading"
        " `./`), sorted by the whole path string in plain byte order (what `LC_ALL=C sort` does), each line ended"
        " by a newline. Write the SHA-256 of that manifest text, as 64 lowercase hex characters and nothing else,"
        " to `answer.txt`."
    ),
    "chain-07": (
        "`registry/part-*.json` list packages (`name`, `version`, `requires`, `optional`);"
        " `registry/extra-requires.txt` adds more hard requirements, one `<package> requires"
        " <package>` per line. Every package a package `requires` (in either place) must be installed before it;"
        " `optional` entries are not requirements. Write"
        " `answer.txt` with a valid install order: every package name from the registry exactly once, one per"
        " line. Any valid order is accepted."
    ),
    "chain-08": (
        "`orders.txt` lists order ids. `bin/lookup.py ID` prints a JSON object for an order (`unit_minor` is the unit"
        " price in minor currency units, plus `currency`, `qty`, `zone`, `weight_g` per unit); `bin/rate.py CUR`"
        " prints that currency's rate to USD; `bin/ship.py ZONE WEIGHT_G` prints the USD shipping in cents for a"
        " shipment of that many grams. For each order the USD item cost in cents is `unit_minor * qty * rate`,"
        " rounded once to the nearest cent, and the shipping is `ship.py` for its zone and the total weight"
        " `weight_g * qty`. An order's total is item cost plus shipping. Write `answer.json`:"
        ' `{"total_cents": <integer sum over all listed orders>, "top_order": "<id of the order with the largest'
        ' total>"}`.'
    ),
}

CASES = (
    (gen_logs, _json_check(gen_logs), _solve_logs),
    (gen_archive, _txt_check(gen_archive), _solve_archive),
    (gen_git, _json_check(gen_git), _solve_git),
    (gen_sqlite, _json_check(gen_sqlite), _solve_sqlite),
    (gen_conf, _json_check(gen_conf), _solve_conf),
    (gen_manifest, _txt_check(gen_manifest), _solve_manifest),
    (gen_deps, _check_deps, _solve_deps),
    (gen_cli, _json_check(gen_cli), _solve_cli),
)

TASKS = [
    Task(f"chain-{n:02d}", "chain", PROMPTS[f"chain-{n:02d}"], _setup(gen), check, solve)
    for n, (gen, check, solve) in enumerate(CASES, 1)
]
