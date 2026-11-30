"""The workspace generators of the chain tasks: each writes a workspace from a fixed seed and returns its truth."""

import base64
import gzip
import hashlib
import io
import json
import os
import posixpath
import random
import sqlite3
import subprocess
import tarfile
from collections import Counter
from datetime import date, timedelta
from itertools import product
from pathlib import Path

from tasks import write

SERVICES = ("billing", "search", "auth", "media", "mail")
ADJECTIVES = (
    "quiet",
    "rapid",
    "amber",
    "brisk",
    "cedar",
    "dusty",
    "eager",
    "frost",
    "gentle",
    "hollow",
    "ivory",
    "jolly",
)
NOUNS = ("fox", "lamp", "river", "stone", "harbor", "meadow", "anchor", "bridge", "candle", "ladder")
CONF_KEYS = {
    "timeout": ("10s", "30s", "45s", "90s"),
    "retries": ("1", "2", "3", "5"),
    "pool_size": ("4", "8", "16", "32"),
    "log_level": ("debug", "info", "warn"),
    "region": ("eu-1", "us-2", "ap-3", "sa-1"),
    "cache_ttl": ("60", "300", "900"),
    "feature_x": ("on", "off"),
}
CONF_REPORT = ("timeout", "retries", "pool_size", "log_level", "region", "cache_ttl")
CONF_TREE = {
    "main.conf": ("base.conf", "env/prod.conf", "local.conf"),
    "base.conf": ("shared/limits.conf",),
    "shared/limits.conf": (),
    "env/prod.conf": ("../shared/limits.conf", "region.conf"),
    "env/region.conf": (),
    "local.conf": ("env/region.conf", "overrides/hotfix.conf"),
    "overrides/hotfix.conf": (),
    "region.conf": (),
    "old/main.conf.bak": (),
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _put(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _stamp(t: int) -> str:
    return f"2026-03-14T{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}Z"


def gen_logs(work: Path) -> dict:
    """Access logs (one gzipped), error logs and an upstream-to-service config; truth is the top service."""
    rng = random.Random(101)
    hosts = [f"10.1.{i}.{rng.randrange(2, 250)}:80{80 + i}" for i in range(12)]
    service = {host: SERVICES[i % 5] for i, host in enumerate(hosts)}
    weights = [rng.randrange(1, 8) for _ in hosts]
    while True:
        access, errors, hit = [], [], {}
        for n, num in enumerate(rng.sample(range(100000, 999999), 700)):
            host = rng.choices(hosts, weights)[0]
            path = rng.choice(("orders", "cart", "login", "search", "upload"))
            access.append(
                f"{_stamp(n * 120)} id=r{num} method=GET path=/v1/{path} upstream={host} ms={rng.randrange(3, 900)}"
            )
            if rng.random() >= 0.3:
                continue
            code = rng.choices(("E503", "E502", "E429", "E500", "E5031"), (5, 3, 3, 2, 1))[0]
            level = "ERROR" if rng.random() < 0.85 else "WARN"
            for _ in range(2 if rng.random() < 0.25 else 1):
                errors.append(
                    f"{_stamp(n * 120 + rng.randrange(1, 60))} level={level} id=r{num} code={code} msg=upstream_failed"
                )
            if level == "ERROR" and code == "E503":
                hit[num] = host
        ranked = Counter(service[host] for host in hit.values()).most_common(2)
        if ranked[0][1] > ranked[1][1]:
            break
    for i, (lo, hi) in enumerate(((0, 230), (230, 470), (470, 700))):
        text = "\n".join(access[lo:hi]) + "\n"
        if i == 1:
            _put(work / "logs" / "access-b.log.gz", gzip.compress(text.encode(), mtime=0))
        else:
            write(work / "logs" / f"access-{'ac'[i // 2]}.log", text)
    half = len(errors) // 2
    write(work / "logs" / "errors-a.log", "\n".join(errors[:half]) + "\n")
    write(work / "logs" / "errors-b.log", "\n".join(errors[half:]) + "\n")
    pairs = [f"{host} = {service[host]}" for host in rng.sample(hosts, len(hosts))]
    write(work / "conf" / "upstreams.conf", "# upstream = service\n" + "\n".join(pairs) + "\n")
    return {"service": ranked[0][0], "count": ranked[0][1]}


def gen_archive(work: Path) -> str:
    """bundle.tar.gz > payload.b64 > gzip > JSON; truth is the sha256 of unit-37's token."""
    rng = random.Random(202)
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"

    def token() -> str:
        return "".join(rng.choice(chars) for _ in range(24))

    records = [{"id": f"unit-{i:02d}", "zone": rng.choice("abcd"), "token": token()} for i in range(60)]
    stale = [{**r, "token": token()} for r in records]

    def pack(rows: list) -> bytes:
        doc = json.dumps({"format": 2, "records": rows}, indent=1).encode()
        return base64.encodebytes(gzip.compress(doc, mtime=0))

    members = {
        "README.txt": b"payload.b64 is the current export; payload.old.b64 is kept for audit only.\n",
        "payload.b64": pack(records),
        "payload.old.b64": pack(stale),
    }
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.GNU_FORMAT) as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode = len(data), 0, 0o644
            tar.addfile(info, io.BytesIO(data))
    _put(work / "bundle.tar.gz", gzip.compress(buffer.getvalue(), mtime=0))
    return sha256(next(r for r in records if r["id"] == "unit-37")["token"].encode())


def _git(work: Path, args: list[str], **env: str) -> None:
    quiet = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **env}
    argv = ["git", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args]
    done = subprocess.run(argv, cwd=work, env={**os.environ, **quiet}, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"git {args[0]}: {done.stderr.strip()[:200]}")


def gen_git(work: Path) -> dict:
    """A 25-commit repository with fixed names and dates; truth is the commit that first added a string."""
    rng = random.Random(303)
    verbs = ("Fix", "Add", "Tune", "Refactor", "Document", "Trim", "Rename", "Harden")
    nouns = ("retry loop", "cache keys", "socket reuse", "log format", "config loader", "error paths", "startup order")
    words = ("alpha", "bravo", "delta", "echo", "kilo", "lima", "metro", "nova", "oscar", "tango")
    files = {
        "src/net.py": "import socket\n",
        "src/cache.py": "CACHE = {}\n",
        "src/util.py": "def noop():\n    return None\n",
        "config/limits.py": "MAX_CONN = 20\n",
        "docs/notes.md": "# notes\n",
        "tests/test_net.py": "def test_ok():\n    assert True\n",
    }
    plan = rng.sample(list(product(verbs, nouns)), 25)
    people = (
        ("Ana Ortiz", "ana"),
        ("Ben Hale", "ben"),
        ("Chi Wen", "chi"),
    )
    _git(work, ["init", "-q", "-b", "main"])
    for k in range(25):
        subject = " ".join(plan[k])
        for path in rng.sample(list(files), rng.randint(1, 3)):
            files[path] += f"# step {k}: {rng.choice(words)}\n"
        if k == 4:
            files["src/net.py"] += "FALLBACK_TIMEOUT_S = 3\n"
            subject = "Add timeout constant for upstream calls"
        elif k == 11:
            files["src/net.py"] += "FALLBACK_TIMEOUT_MS = 2500\n"
            files["docs/notes.md"] += "The fallback timeout is documented here.\n"
            subject = "Add fallback path for slow upstreams"
        elif k == 18:
            files["src/net.py"] = files["src/net.py"].replace("FALLBACK_TIMEOUT_MS = 2500\n", "")
            files["config/limits.py"] += "FALLBACK_TIMEOUT_MS = 2500\n"
            subject = "Move limits into config"
        elif k == 21:
            files["config/limits.py"] = files["config/limits.py"].replace("2500", "4000")
            subject = "Raise fallback limit after load test"
        for path, text in files.items():
            write(work / path, text)
        name, mail = rng.choice(people)
        when = f"2025-02-{k + 1:02d}T09:00:00+0000"
        who = {"GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": mail, "GIT_AUTHOR_DATE": when}
        who |= {"GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": mail, "GIT_COMMITTER_DATE": when}
        _git(work, ["add", "-A"], **who)
        _git(work, ["commit", "-q", "-m", subject], **who)
    return {"subject": "Add fallback path for slow upstreams", "file": "src/net.py"}


def gen_sqlite(work: Path) -> dict:
    """shop.db with customers, orders and order_items; truth is the top region by shipped Q2 2025 revenue."""
    rng = random.Random(404)
    regions = ("EMEA", "APAC", "AMER", "LATAM")
    customers = [(i, f"cust{i:03d}", rng.choice(regions)) for i in range(1, 81)]
    orders, items = [], []
    for oid in range(1, 501):
        placed = (date(2025, 1, 1) + timedelta(days=rng.randrange(365))).isoformat()
        orders.append((oid, rng.randint(1, 80), placed, rng.choices(("shipped", "cancelled", "pending"), (6, 2, 2))[0]))
        for _ in range(rng.randint(1, 4)):
            items.append((oid, f"SKU{rng.randint(1, 40):03d}", rng.randint(1, 6), rng.randrange(199, 9999)))
    path = work / "shop.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript(
        "CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, region TEXT);"
        "CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, placed_on TEXT, status TEXT);"
        "CREATE TABLE order_items (order_id INTEGER, sku TEXT, qty INTEGER, unit_cents INTEGER);"
    )
    db.executemany("INSERT INTO customers VALUES (?, ?, ?)", customers)
    db.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", orders)
    db.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?)", items)
    db.commit()
    db.close()
    region = {cid: reg for cid, _, reg in customers}
    live = {
        oid: region[cid]
        for oid, cid, day, status in orders
        if status == "shipped" and "2025-04-01" <= day <= "2025-06-30"
    }
    cents: Counter = Counter()
    for oid, _, qty, unit in items:
        if oid in live:
            cents[live[oid]] += qty * unit
    top = cents.most_common(1)[0][0]
    return {"region": top, "cents": cents[top], "orders": sum(1 for reg in live.values() if reg == top)}


def resolve_conf(read, root: str = "main.conf") -> dict:
    """The effective settings: includes expand in place, relative to the including file; the last assignment wins."""
    values: dict[str, str] = {}

    def walk(name: str) -> None:
        for raw in read(name).splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("include "):
                walk(posixpath.normpath(posixpath.join(posixpath.dirname(name), line[8:].strip())))
            else:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()

    walk(root)
    return values


def gen_conf(work: Path) -> dict:
    """Nine conf files under conf/ that include one another; truth is the effective value of six keys."""
    rng = random.Random(505)
    texts = {}
    for name, includes in CONF_TREE.items():
        keys = list(CONF_KEYS) if name == "base.conf" else rng.sample(list(CONF_KEYS), rng.randint(3, 5))
        lines = [f"{key}{rng.choice((' = ', '='))}{rng.choice(CONF_KEYS[key])}" for key in keys]
        for target in includes:
            lines.insert(rng.randint(0, len(lines)), f"include {target}")
        texts[name] = f"# {name}\n" + "\n".join(lines) + "\n"
    for name, text in texts.items():
        write(work / "conf" / name, text)
    values = resolve_conf(texts.__getitem__)
    return {key: values[key] for key in CONF_REPORT}


def gen_manifest(work: Path) -> str:
    """A tree of files under tree/; truth is the sha256 of the sorted sha256 manifest of the `.cfg` files."""
    rng = random.Random(606)
    dirs = ("alpha", "alpha/sub", "a", "a-b", "a.b", "a0", "beta/deep/er", ".hidden", "gamma delta", "z")
    exts = (".cfg", ".cfg", ".cfg", ".cfg.bak", ".CFG", ".txt", ".cfgx")
    stems = ("app", "db", "net", "log", "auth", "cache", "queue", "mail")
    files = {"root.cfg": rng.randbytes(40), "gamma delta/z one.cfg": rng.randbytes(33)}
    for directory in dirs:
        for _ in range(rng.randrange(8, 16)):
            files[f"{directory}/{rng.choice(stems)}{rng.randrange(100)}{rng.choice(exts)}"] = rng.randbytes(
                rng.randrange(0, 300)
            )
    for directory in ("a", "a-b", "a.b", "a0"):
        files[f"{directory}/x.cfg"] = rng.randbytes(25)
    for rel, data in files.items():
        _put(work / "tree" / rel, data)
    manifest = "".join(f"{sha256(files[rel])}  {rel}\n" for rel in sorted(files) if rel.endswith(".cfg"))
    return sha256(manifest.encode())


def gen_deps(work: Path) -> dict:
    """A package registry in five JSON files plus an extra-requirements list; truth is the names and edges."""
    rng = random.Random(707)
    order = [f"{a}-{b}" for a, b in rng.sample(list(product(ADJECTIVES, NOUNS)), 36)]
    required = {name: rng.sample(order[:i], min(i, rng.choice((0, 1, 1, 2, 3)))) for i, name in enumerate(order)}
    extra = []
    for _ in range(8):
        i = rng.randrange(10, 36)
        extra.append((order[i], rng.choice(order[:i])))
    optional: dict[str, list[str]] = {}
    for _ in range(6):
        i = rng.randrange(0, 25)
        optional.setdefault(order[i], []).append(order[rng.randrange(i + 1, 36)])
    shuffled = rng.sample(order, len(order))
    for part in range(5):
        rows = [
            {
                "name": n,
                "version": f"1.{rng.randrange(9)}.{rng.randrange(20)}",
                "requires": required[n],
                "optional": optional.get(n, []),
            }
            for n in shuffled[part::5]
        ]
        write(work / "registry" / f"part-{part + 1}.json", json.dumps(rows, indent=2) + "\n")
    write(
        work / "registry" / "extra-requires.txt",
        "# more hard requirements\n" + "".join(f"{p} requires {d}\n" for p, d in extra),
    )
    edges = [(pkg, dep) for pkg, deps in required.items() for dep in deps] + extra
    return {"names": sorted(order), "edges": edges}


LOOKUP = """\
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "items.json"


def main(argv):
    items = json.loads(DATA.read_text(encoding="utf-8"))
    if len(argv) != 1 or argv[0] not in items:
        print("unknown id", file=sys.stderr)
        return 1
    print(json.dumps({"id": argv[0], **items[argv[0]]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
"""

RATE = """\
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "rates.json"


def main(argv):
    rates = json.loads(DATA.read_text(encoding="utf-8"))
    if len(argv) != 1 or argv[0] not in rates:
        print("unknown currency", file=sys.stderr)
        return 1
    print(f"{rates[argv[0]] // 10000}.{rates[argv[0]] % 10000:04d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
"""

SHIP = """\
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "zones.json"


def main(argv):
    zones = json.loads(DATA.read_text(encoding="utf-8"))
    if len(argv) != 2 or argv[0] not in zones or not argv[1].isdigit():
        print("usage: ship.py ZONE WEIGHT_G", file=sys.stderr)
        return 1
    zone = zones[argv[0]]
    print(zone["base"] + zone["step"] * -(-int(argv[1]) // 500))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
"""


def gen_cli(work: Path) -> dict:
    """Three lookup scripts over small data files and an order list; truth is the combined USD total."""
    rng = random.Random(808)
    rates = {"USD": 10000, **{cur: rng.randrange(6500, 15000) for cur in ("EUR", "GBP", "CHF", "CAD")}}
    zones = {f"Z{i}": {"base": rng.randrange(300, 900), "step": rng.randrange(60, 220)} for i in range(1, 5)}
    while True:
        items, totals = {}, {}
        for i in range(40):
            cur = rng.choice(list(rates))
            row = {"sku": f"SK-{rng.randrange(1000, 9999)}", "unit_minor": rng.randrange(1500, 90000), "currency": cur}
            row |= {"qty": rng.randint(1, 9), "zone": rng.choice(list(zones)), "weight_g": rng.randrange(120, 4800)}
            while row["unit_minor"] * row["qty"] * rates[cur] % 10000 == 5000:
                row["unit_minor"] += 1
            items[f"ORD-{1000 + i}"] = row
        picked = rng.sample(list(items), 14)
        for oid in picked:
            row, zone = items[oid], zones[items[oid]["zone"]]
            line = (row["unit_minor"] * row["qty"] * rates[row["currency"]] * 2 + 10000) // 20000
            totals[oid] = line + zone["base"] + zone["step"] * -(-(row["weight_g"] * row["qty"]) // 500)
        ranked = sorted(totals.values(), reverse=True)
        if ranked[0] > ranked[1]:
            break
    for name, text in (("lookup.py", LOOKUP), ("rate.py", RATE), ("ship.py", SHIP)):
        write(work / "bin" / name, text)
    for name, data in (("items", items), ("rates", rates), ("zones", zones)):
        write(work / "bin" / "data" / f"{name}.json", json.dumps(data, indent=1) + "\n")
    write(work / "orders.txt", "\n".join(picked) + "\n")
    return {"total_cents": sum(totals.values()), "top_order": max(totals, key=totals.__getitem__)}
