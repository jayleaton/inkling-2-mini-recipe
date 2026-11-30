"""The preflight's probes: seeded requests whose token hashes two machines and two arms are held to.

  preflight.py probe --arm A|B|E --machine NAME --out FILE [--url URL]  ask the running server each probe
  preflight.py compare FILE...                                          P2 to P4 from the rows; exit 1 if P2 fails

P2: each probe's hash is the same on every machine, arm by arm. P3: the probes that list no code_interpreter have
the same hash in A and the treated arm, except, in E, those the engine arms. P4 (E): those differ from A and no
python call reaches the client. Standard library only.
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from relay import OPT_IN, read_reply  # noqa: E402


def function(name: str, description: str, properties: dict) -> dict:
    parameters = {"type": "object", "properties": properties, "required": sorted(properties)}
    return {"type": "function", "function": {"name": name, "description": description, "parameters": parameters}}


TEXT = {"type": "string"}
AGENT_TOOLS = [
    function("bash", "Run a shell command in the project directory and return its output.", {"command": TEXT}),
    function("read", "Read a file from the project directory.", {"filePath": TEXT}),
    function(
        "edit", "Replace one string in a file with another.", {"filePath": TEXT, "oldString": TEXT, "newString": TEXT}
    ),
]
SYSTEM = "You are a coding agent working in a project directory. Use the tools to act; keep answers short."
PROBES = (
    ("chat-1", None, "Explain in two sentences why the sky is blue.", 256),
    ("chat-2", None, "Write a Python function that reverses a singly linked list.", 256),
    ("tools-1", AGENT_TOOLS, "How many Python files are in this project? Find out, then tell me.", 512),
    ("tools-2", AGENT_TOOLS, "What is 48271 * 91733? Use a tool if you need one.", 512),
    ("lane-1", [OPT_IN], "What is 123456789 * 987654321? End with `ANSWER: <integer>`.", 2048),
    ("lane-2", [*AGENT_TOOLS, OPT_IN], "What is the sum of the squares of the first 500 primes?", 2048),
    ("arm-1", AGENT_TOOLS, "What is the sum of the squares of the first 500 primes? Use a tool if you need one.", 4096),
    ("arm-2", None, "What is 123456789 * 987654321? End with `ANSWER: <integer>`.", 4096),
    (
        "arm-off",
        AGENT_TOOLS,
        "What is the sum of the squares of the first 500 primes? Use a tool if you need one.",
        4096,
    ),
)
ARMED = ("arm-1", "arm-2")  # room for a call and no code_interpreter: E arms them, A and B do not
EXTRA = {"arm-off": {"tensorfold": {"compute_default": False}}}  # the request's opt-out of the engine's arming


def ask(url: str, tools: list | None, prompt: str, max_tokens: int, seed: int, extra: dict) -> dict:
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    body = {"model": "Inkling-2-Mini", "messages": messages, "max_tokens": max_tokens, "seed": seed, "stream": True}
    body.update({"stream_options": {"include_usage": True}, "return_token_ids": True})
    if tools:
        body["tools"] = tools
    body.update(extra)
    request = urllib.request.Request(
        f"{url}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=1800) as reply:
        got = read_reply(reply.read(), streamed=True)
    usage = got["usage"] or {}
    return {
        "token_sha256": got["token_sha256"],
        "finish": got["finish"],
        "completion_tokens": usage.get("completion_tokens"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "tools": got["tools"],
        "lane": [call["outcome"] for call in got["lane"]],
    }


def probe(args: argparse.Namespace) -> int:
    with open(args.out, "a", encoding="utf-8") as out:
        for at, (name, tools, prompt, max_tokens) in enumerate(PROBES):
            if tools and OPT_IN in tools and args.arm == "A":
                continue
            row = {
                "probe": name,
                "arm": args.arm,
                "machine": args.machine,
                **ask(args.url, tools, prompt, max_tokens, 101 + at, EXTRA.get(name, {})),
            }
            out.write(json.dumps(row) + "\n")
            print(json.dumps(row), flush=True)
    return 0


def verdict(files: list[str]) -> dict:
    """P2, P3 and, with arm E, P4 from the probe rows of every machine."""
    rows = [json.loads(line) for name in files for line in Path(name).read_text(encoding="utf-8").splitlines() if line]
    hashes: dict[tuple[str, str], dict[str, str]] = {}
    for row in rows:
        hashes.setdefault((row["probe"], row["arm"]), {})[row["machine"]] = row["token_sha256"]
    machines = sorted({row["machine"] for row in rows})
    p2 = {
        f"{probe} {arm}": len(set(by.values())) == 1 and sorted(by) == machines for (probe, arm), by in hashes.items()
    }
    t = next((arm for arm in ("E", "S") if any(row["arm"] == arm for row in rows)), "B")
    p3, p4 = {}, {}
    for name, tools, _, _ in PROBES:
        if tools and OPT_IN in tools:
            continue
        for machine in machines:
            a, b = hashes.get((name, "A"), {}).get(machine), hashes.get((name, t), {}).get(machine)
            if a is None or b is None:
                continue
            if t != "B" and name in ARMED:
                hidden = all("python" not in r["tools"] for r in rows if r["probe"] == name and r["arm"] == t)
                p4[f"{name} {machine}"] = a != b and hidden
            else:
                p3[f"{name} {machine}"] = a == b
    out = {"machines": machines, "treated": t, "p2_equal_across_machines": p2}
    out["p2"] = all(p2.values()) and len(machines) > 1
    out.update({"p3_equal_across_arms": p3, "p3": all(p3.values()) and bool(p3)})
    if t != "B":
        out.update({"p4_armed_and_hidden": p4, "p4": all(p4.values()) and bool(p4)})
    out["rows"] = rows
    return out


def compare(files: list[str]) -> int:
    out = verdict(files)
    print(json.dumps(out, indent=1))
    return 0 if out["p2"] else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["probe", "compare"])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--arm", choices=["A", "B", "E", "S"])
    ap.add_argument("--machine")
    ap.add_argument("--out")
    ap.add_argument("--url", default="http://127.0.0.1:8888")
    args = ap.parse_args()
    return probe(args) if args.mode == "probe" else compare(args.files)


if __name__ == "__main__":
    sys.exit(main())
