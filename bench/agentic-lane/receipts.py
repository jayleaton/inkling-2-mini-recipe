"""The run's receipts from the machines' run folders: what the report's numbers stand on, with no path in it.

  receipts.py RUN_FOLDER... --out receipts

Writes preflight.json (the kit's hashes gate in each arm on each machine, and the probes' verdict; only when the
folders hold a preflight), segments.json (each segment's boot facts and times), rows.jsonl (a row a run, the fields
a regrade needs), cache.jsonl (cache.py's turns, when the folders hold them), result.json (the report's numbers)
and tables.md (the same numbers as the report shows them).
Standard library only.
"""

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight  # noqa: E402
import report  # noqa: E402

FACTS = ("segment", "arm", "set", "began", "ended", "tasks", "binary_sha256", "kit", "recipe", "image_layers_sha256")
FACTS += ("lane_lines", "target", "relay_opt_in")


def bare(command: dict) -> dict:
    """A rendered serve command with each absolute path cut to its last name."""
    argv = [Path(word).name if word.startswith("/") else word for word in command.get("argv", [])]
    return {"argv": argv, "env": command.get("env", {})}


def segment(path: Path) -> dict:
    record = json.loads(path.read_text(encoding="utf-8"))
    out = {name: record[name] for name in FACTS if name in record}
    rendered = record.get("rendered", {}).get("out")
    if rendered:
        out["serve"] = [bare(command) for command in json.loads(rendered)]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("folders", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    gates = [json.loads(p.read_text(encoding="utf-8")) for f in args.folders for p in sorted(f.glob("gate-*.json"))]
    names = [p.stem.removeprefix("gate-") for f in args.folders for p in sorted(f.glob("gate-*.json"))]
    probes = [str(p) for f in args.folders for p in sorted(f.glob("probes-*.jsonl"))]
    facts = [
        json.loads(p.read_text(encoding="utf-8")) for f in args.folders for p in sorted(f.glob("segments/*/facts.json"))
    ]
    checks = {"gates": dict(zip(names, gates, strict=True)), "boots": facts, "probes": preflight.verdict(probes)}
    if gates:
        (args.out / "preflight.json").write_text(json.dumps(checks, indent=1) + "\n", encoding="utf-8")
    segments = [segment(p) for f in args.folders for p in sorted(f.glob("segments/*/segment.json"))]
    cache = [p.read_text(encoding="utf-8") for f in args.folders for p in sorted(f.glob("cache-*.jsonl"))]
    if cache:
        (args.out / "cache.jsonl").write_text("".join(cache), encoding="utf-8")
    (args.out / "segments.json").write_text(json.dumps(segments, indent=1) + "\n", encoding="utf-8")
    rows = report.load([str(f / "rows.jsonl") for f in args.folders if (f / "rows.jsonl").exists()])
    result = report.analyse(rows)
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    report.write_rows(rows, args.out / "rows.jsonl")
    (args.out / "tables.md").write_text(report.markdown(result) + "\n", encoding="utf-8")
    print(report.markdown(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
