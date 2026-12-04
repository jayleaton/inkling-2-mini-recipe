"""The run's numbers from its rows: pass rates, the paired comparison, costs, lane calls and cut runs.

  report.py ROWS.jsonl... [--json FILE] [--rows FILE]

Prints the report's tables as markdown; --json writes the same numbers, --rows the rows a regrade needs.
Standard library only.
"""

import argparse
import json
import math
import random
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tasks import CATEGORIES  # noqa: E402

RESAMPLES = 10_000
SEED = 20261128
KEPT = ("task", "category", "driver", "arm", "rep", "machine", "tasks_of", "block", "order", "segment", "started")
KEPT += ("wall_s", "exit", "cut", "pass", "why", "requests", "prompt_tokens", "completion_tokens", "finishes", "tools")
KEPT += ("lane", "lane_ms", "engine_seconds", "offered_lane", "errors", "sent", "cached_tokens")
COSTS = ("wall_s", "requests", "prompt_tokens", "cached_tokens", "completion_tokens")


def load(files: list[str]) -> list[dict]:
    """Every row that is not void, the last one written for a task, arm and replicate, in a fixed order."""
    last: dict[tuple, dict] = {}
    for name in files:
        for line in Path(name).read_text(encoding="utf-8").splitlines():
            row = json.loads(line) if line.strip() else {"void": "blank"}
            if not row.get("void"):
                last[(row["task"], row["arm"], row["rep"])] = row
    return [last[key] for key in sorted(last)]


def wilson(passed: int, n: int) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    z, p = 1.959964, passed / n
    centre, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centre - half) / (1 + z * z / n), (centre + half) / (1 + z * z / n)


def mcnemar(wins: int, losses: int) -> float:
    """The exact two-sided McNemar p for `wins` and `losses` discordant pairs."""
    n, k = wins + losses, min(wins, losses)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n)


def bootstrap(values: list[float], estimate=statistics.fmean) -> tuple[float, float]:
    """A 95% percentile interval of `estimate` over resamples of `values`."""
    if not values:
        return 0.0, 0.0
    rng = random.Random(SEED)
    draws = sorted(estimate(rng.choices(values, k=len(values))) for _ in range(RESAMPLES))
    return draws[int(0.025 * RESAMPLES)], draws[int(0.975 * RESAMPLES) - 1]


def control(rows: list[dict]) -> str:
    """The lane-off arm: A on spark, N on spark-mia-lane (Mia's AI Lab's engine)."""
    return "N" if any(r["arm"] == "N" for r in rows) else "A"


def treated(rows: list[dict]) -> str:
    """The arm the rows pair with the control: B (the client opts in), E or S (the engine arms the lane), or M."""
    c = control(rows)
    others = sorted({r["arm"] for r in rows} - {c})
    if len(others) > 1:
        raise SystemExit(f"rows hold more than one arm beside {c}: {others}")
    return others[0] if others else "B"


def pairs(rows: list[dict]) -> tuple[list[tuple[dict, dict]], list[dict]]:
    """(A row, treated row) for each task and replicate both arms finished; and the rows of pairs a cut left out."""
    t, c = treated(rows), control(rows)
    by: dict[tuple, dict[str, dict]] = {}
    for row in rows:
        by.setdefault((row["task"], row["rep"]), {})[row["arm"]] = row
    kept, left_out = [], []
    for both in by.values():
        if len(both) == 2 and not both[c].get("cut") and not both[t].get("cut"):
            kept.append((both[c], both[t]))
        else:
            left_out += list(both.values())
    return kept, left_out


def compare(kept: list[tuple[dict, dict]]) -> dict:
    """Pass rates of both arms over `kept` pairs, B minus A with its interval over tasks, and McNemar."""
    n = len(kept)
    a, b = sum(p[0]["pass"] for p in kept), sum(p[1]["pass"] for p in kept)
    by_task: dict[str, list[int]] = {}
    for left, right in kept:
        by_task.setdefault(left["task"], []).append(int(right["pass"]) - int(left["pass"]))
    per_task = [statistics.fmean(v) for v in by_task.values()]
    low, high = bootstrap(per_task)
    wins = sum(1 for left, right in kept if right["pass"] and not left["pass"])
    losses = sum(1 for left, right in kept if left["pass"] and not right["pass"])
    out = {"pairs": n, "tasks": len(by_task), "a_pass": a, "b_pass": b, "wins": wins, "losses": losses}
    out.update({"a_ci": wilson(a, n), "b_ci": wilson(b, n), "p_mcnemar": mcnemar(wins, losses)})
    out.update({"difference": statistics.fmean(per_task) if per_task else 0.0, "difference_ci": (low, high)})
    return out


def costs(kept: list[tuple[dict, dict]]) -> dict:
    out = {}
    for name in COSTS:
        if not any(name in row for pair in kept for row in pair):
            continue  # rows written before the field existed
        deltas = [right.get(name, 0) - left.get(name, 0) for left, right in kept]
        out[name] = {
            "a_median": statistics.median(left.get(name, 0) for left, _ in kept) if kept else 0,
            "b_median": statistics.median(right.get(name, 0) for _, right in kept) if kept else 0,
            "median_difference": statistics.median(deltas) if deltas else 0,
            "difference_ci": bootstrap(deltas, statistics.median),
            "a_total": sum(left.get(name, 0) for left, _ in kept),
            "b_total": sum(right.get(name, 0) for _, right in kept),
        }
    return out


def tally(rows: list[dict], field: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in rows:
        for name, count in (row.get(field) or {}).items():
            out[name] = out.get(name, 0) + count
    return dict(sorted(out.items(), key=lambda item: -item[1]))


def lane_use(rows: list[dict]) -> dict:
    """How arm B's runs used the lane, by category, and how runs with and without a call fared."""
    out: dict = {"by_category": {}, "outcomes": tally(rows, "lane")}
    for category in CATEGORIES:
        mine = [r for r in rows if r["category"] == category]
        used = [r for r in mine if sum((r.get("lane") or {}).values()) > 0]
        out["by_category"][category] = {
            "runs": len(mine),
            "runs_with_calls": len(used),
            "calls": sum(sum((r.get("lane") or {}).values()) for r in mine),
            "pass_with_calls": sum(r["pass"] for r in used),
            "pass_without_calls": sum(r["pass"] for r in mine) - sum(r["pass"] for r in used),
            "outcomes": tally(mine, "lane"),
        }
    return out


def analyse(rows: list[dict]) -> dict:
    kept, left_out = pairs(rows)
    t = treated(rows)
    out: dict = {
        "treated": t,
        "control": control(rows),
        "rows": len(rows),
        "overall": compare(kept),
        "costs": costs(kept),
        "by_category": {},
        "cost_by_category": {},
    }
    for category in CATEGORIES:
        mine = [p for p in kept if p[0]["category"] == category]
        out["by_category"][category] = compare(mine)
        out["cost_by_category"][category] = costs(mine)
    out["by_machine"] = {
        m: compare([p for p in kept if p[0]["machine"] == m]) for m in sorted({r["machine"] for r in rows})
    }
    out["by_rep"] = {str(n): compare([p for p in kept if p[0]["rep"] == n]) for n in sorted({r["rep"] for r in rows})}
    out["cut"] = [
        {k: r.get(k) for k in ("task", "arm", "rep", "machine", "wall_s", "pass", "requests", "prompt_tokens")}
        for r in rows
        if r.get("cut")
    ]
    out["left_out_rows"] = len(left_out)
    for arm in (control(rows), t):
        mine = [r for r in rows if r["arm"] == arm]
        out[f"tools_{arm}"], out[f"finishes_{arm}"] = tally(mine, "tools"), tally(mine, "finishes")
        out[f"request_errors_{arm}"] = sum(r.get("errors", 0) for r in mine)
        out[f"offered_lane_{arm}"] = sum(r.get("offered_lane", 0) for r in mine)
    out["lane"] = lane_use([r for r in rows if r["arm"] == t])
    return out


def pct(x: float) -> str:
    return f"{100 * x:.1f}"


def line(name: str, c: dict) -> str:
    n = c["pairs"]
    if n == 0:
        return f"| {name} | 0 | - | - | - | - | - |"
    a = f"{c['a_pass']}/{n} ({pct(c['a_pass'] / n)}%; {pct(c['a_ci'][0])}, {pct(c['a_ci'][1])})"
    b = f"{c['b_pass']}/{n} ({pct(c['b_pass'] / n)}%; {pct(c['b_ci'][0])}, {pct(c['b_ci'][1])})"
    low, high = c["difference_ci"]
    diff = f"{100 * c['difference']:+.1f} ({100 * low:+.1f}, {100 * high:+.1f})"
    return f"| {name} | {n} | {a} | {b} | {diff} | {c['wins']} / {c['losses']} | {c['p_mcnemar']:.3f} |"


def markdown(result: dict) -> str:
    t, a = result.get("treated", "B"), result.get("control", "A")
    out = [
        f"| | pairs | {a}, lane off | {t}, lane on | {t} - {a}, points (95%) | {t} wins / {a} wins | McNemar p |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    out.append(line("all", result["overall"]))
    out += [line(category, result["by_category"][category]) for category in CATEGORIES]
    out += [line(f"replicate {n}", c) for n, c in result["by_rep"].items()]
    out += [line(f"ran on {m}", c) for m, c in result["by_machine"].items()]
    out += [
        "",
        f"| per run | {a} median | {t} median | median of {t} - {a} (95%) | {a} total | {t} total |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, c in result["costs"].items():
        low, high = c["difference_ci"]
        diff = f"{c['median_difference']:+,.0f} ({low:+,.0f}, {high:+,.0f})"
        cells = (
            name,
            f"{c['a_median']:,.0f}",
            f"{c['b_median']:,.0f}",
            diff,
            f"{c['a_total']:,.0f}",
            f"{c['b_total']:,.0f}",
        )
        out.append("| " + " | ".join(cells) + " |")
    out += [
        "",
        f"| lane in {t} | runs | runs with a call | calls | passed with a call | passed without | outcomes |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for category, c in result["lane"]["by_category"].items():
        seen = ", ".join(f"{k} {v}" for k, v in c["outcomes"].items()) or "-"
        with_calls = f"{c['pass_with_calls']}/{c['runs_with_calls']}"
        without = f"{c['pass_without_calls']}/{c['runs'] - c['runs_with_calls']}"
        out.append(
            f"| {category} | {c['runs']} | {c['runs_with_calls']} | {c['calls']} | {with_calls} | {without} | {seen} |"
        )
    out += ["", f"cut runs: {len(result['cut'])}; rows left out of the pairs: {result['left_out_rows']}"]
    if result["cut"]:
        out += ["", "| cut run | arm | replicate | ran on | requests | prompt tokens | check at the cut |"]
        out += ["| --- | --- | --- | --- | --- | --- | --- |"]
        for c in result["cut"]:
            state = "passed" if c["pass"] else "failed"
            cells = (c["task"], c["arm"], c["rep"], c["machine"], c["requests"], f"{c['prompt_tokens']:,}", state)
            out.append("| " + " | ".join(str(cell) for cell in cells) + " |")
    return "\n".join(out)


def write_rows(rows: list[dict], path: Path) -> None:
    """The rows a regrade needs, in the order `load` gives them."""
    text = "".join(json.dumps({k: r[k] for k in KEPT if k in r}) + "\n" for r in rows)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--rows")
    args = ap.parse_args()
    rows = load(args.files)
    result = analyse(rows)
    print(markdown(result))
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    if args.rows:
        write_rows(rows, Path(args.rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
