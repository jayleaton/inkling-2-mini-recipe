"""The prompt cache and kept states over a three-turn agent chat: turns 1 and 2, a restart that keeps them, turn 3.

  cache.py turns --arm A|B|E --phase 1|2 --chat FILE --out FILE [--url URL]

Phase 1 asks turns 1 and 2 and saves the chat; phase 2 asks turn 3 on it. Each row has the turn's prompt and cached
tokens. Standard library only.
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from preflight import AGENT_TOOLS, SYSTEM  # noqa: E402
from relay import read_reply  # noqa: E402

TURNS = (
    "What is the sum of the squares of the first 500 primes? Use a tool if you need one.",
    "And the sum of their cubes?",
    "Which of the two sums is divisible by 7? Answer in one line.",
)
STUB = "This probe runs no commands; answer without the tool."


def ask(url: str, messages: list, seed: int) -> tuple[dict, dict]:
    body = {"model": "Inkling-2-Mini", "messages": messages, "tools": AGENT_TOOLS, "max_tokens": 4096, "seed": seed}
    request = urllib.request.Request(
        f"{url}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=1800) as reply:
        raw = reply.read()
    return json.loads(raw)["choices"][0]["message"], read_reply(raw, streamed=False)


def turn(args: argparse.Namespace, messages: list, at: int) -> dict:
    messages.append({"role": "user", "content": TURNS[at]})
    message, got = ask(args.url, messages, 301 + at)
    usage = got["usage"] or {}
    calls = message.get("tool_calls") or []
    messages.append(
        {"role": "assistant", "content": message.get("content") or "", **({"tool_calls": calls} if calls else {})}
    )
    messages += [{"role": "tool", "tool_call_id": c.get("id"), "content": STUB} for c in calls]
    return {
        "arm": args.arm,
        "turn": at + 1,
        "prompt_tokens": usage.get("prompt_tokens"),
        "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "finish": got["finish"],
        "tools": got["tools"],
        "lane": [c["outcome"] for c in got["lane"]],
        "token_sha256": got["token_sha256"],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["turns"])
    ap.add_argument("--arm", choices=["A", "B", "E", "S"], required=True)
    ap.add_argument("--phase", type=int, choices=[1, 2], required=True)
    ap.add_argument("--chat", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--url", default="http://127.0.0.1:8888")
    args = ap.parse_args()
    messages = [{"role": "system", "content": SYSTEM}] if args.phase == 1 else json.loads(args.chat.read_text())
    with open(args.out, "a", encoding="utf-8") as out:
        for at in (0, 1) if args.phase == 1 else (2,):
            row = turn(args, messages, at)
            out.write(json.dumps(row) + "\n")
            print(json.dumps(row), flush=True)
    args.chat.write_text(json.dumps(messages), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
