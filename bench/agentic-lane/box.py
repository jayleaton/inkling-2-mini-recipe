"""What runs inside the sandbox image: a task's setup and check, the socket forwarder and the function-calling loop.

box.py list                 every task as JSON: id, category, driver, prompt
box.py setup TASK WORK      write the task's workspace
box.py check TASK WORK      grade it: prints {"pass": bool, "why": str}
box.py validate             each task's untouched workspace must fail its check and its reference must pass
box.py forward              TCP 127.0.0.1:PORT to the relay's unix socket, until killed
box.py fc TASK RUN OUT      the function-calling loop for an fc task; writes OUT/reply.txt and OUT/events.jsonl
"""

import asyncio
import json
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tasks  # noqa: E402
from image.forward import PORT, forward  # noqa: E402

MODEL = "Inkling-2-Mini"
FC_TURNS = 40
FC_SYSTEM = (
    "You are an operations assistant for a store. Use the functions to look things up; they are the only source of "
    "the store's data. When you have the result, reply with a short explanation that ends with one line of the form "
    "`ANSWER: <value>`."
)


def chat(run: str, body: dict) -> dict:
    """One streamed chat completion through the relay: the message it adds up to, and its finish reason."""
    request = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/r/{run}/v1/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    message: dict = {"role": "assistant", "content": ""}
    calls: dict[int, dict] = {}
    finish = None
    with urllib.request.urlopen(request, timeout=7200) as reply:
        for raw in reply:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:") or line[5:].strip() in ("", "[DONE]"):
                continue
            for choice in json.loads(line[5:]).get("choices") or []:
                delta = choice.get("delta") or {}
                message["content"] += delta.get("content") or ""
                for part in delta.get("tool_calls") or []:
                    call = calls.setdefault(
                        part.get("index", 0), {"id": "", "type": "function", "function": {"name": "", "arguments": ""}}
                    )
                    call["id"] = part.get("id") or call["id"]
                    function = part.get("function") or {}
                    call["function"]["name"] += function.get("name") or ""
                    call["function"]["arguments"] += function.get("arguments") or ""
                finish = choice.get("finish_reason") or finish
    if calls:
        message["tool_calls"] = [calls[i] for i in sorted(calls)]
    return {"message": message, "finish": finish}


def fc(task: tasks.Task, run: str, out: Path) -> None:
    """A plain tool loop: the model calls the task's functions until it answers; the last reply is the answer."""
    threading.Thread(target=lambda: asyncio.run(forward()), daemon=True).start()
    time.sleep(0.5)
    messages = [{"role": "system", "content": FC_SYSTEM}, {"role": "user", "content": task.prompt}]
    out.mkdir(parents=True, exist_ok=True)
    reply = ""
    with open(out / "events.jsonl", "w", encoding="utf-8") as events:
        for turn in range(FC_TURNS):
            got = chat(run, {"model": MODEL, "messages": messages, "tools": list(task.tools), "stream": True})
            message = got["message"]
            events.write(json.dumps({"turn": turn, "finish": got["finish"], "message": message}) + "\n")
            events.flush()
            messages.append(message)
            if not message.get("tool_calls"):
                reply = message["content"]
                break
            for call in message["tool_calls"]:
                name = call["function"]["name"]
                try:
                    result = task.call(name, json.loads(call["function"]["arguments"] or "{}"))
                except (ValueError, TypeError, KeyError) as error:
                    result = json.dumps({"error": f"{type(error).__name__}: {error}"[:200]})
                messages.append({"role": "tool", "tool_call_id": call["id"], "name": name, "content": result})
    (out / "reply.txt").write_text(reply, encoding="utf-8")


def validate(all_tasks: dict[str, tasks.Task]) -> int:
    bad = 0
    for task in all_tasks.values():
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder) / "work"
            work.mkdir()
            task.setup(work)
            before = task.check(work)
            task.solve(work)
            after = task.check(work)
        ok = not before[0] and after[0]
        bad += 0 if ok else 1
        print(f"{'ok  ' if ok else 'FAIL'} {task.id}: untouched {before[0]} ({before[1][:60]})")
        print(f"     solved {after[0]} ({after[1][:60]})")
    print(f"{len(all_tasks) - bad}/{len(all_tasks)} tasks valid")
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    mode = argv[0] if argv else ""
    if mode == "forward":
        asyncio.run(forward())
        return 0
    all_tasks = tasks.load()
    if mode == "list":
        rows = [
            {"id": t.id, "category": t.category, "driver": t.driver, "prompt": t.prompt} for t in all_tasks.values()
        ]
        print(json.dumps(rows))
    elif mode == "setup":
        all_tasks[argv[1]].setup(Path(argv[2]))
    elif mode == "check":
        passed, why = all_tasks[argv[1]].check(Path(argv[2]))
        print(json.dumps({"pass": bool(passed), "why": why[:300]}))
    elif mode == "validate":
        return validate(all_tasks)
    elif mode == "fc":
        fc(all_tasks[argv[1]], argv[2], Path(argv[3]))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
