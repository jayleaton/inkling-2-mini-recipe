"""One segment on one machine: boot an arm with the kit, run a block's tasks through the relay, stop the server.

  run.py tasks --image TAG [--machine s1|s2]      the task list, or one machine's two blocks
  run.py validate --image TAG                     each task's reference passes and its untouched workspace fails
  run.py segment --arm A|B|E|S --machine s1|s2 --block 1|2 --rep N --out DIR --image TAG
                 --kit DIR --recipe DIR --engine DIR --model DIR [--tasks-of s1|s2] [--only ID,ID] [--skip ID,ID]
                 [--cap-min 45] [--workers 1] [--lock FILE] [--before CMD] [--after CMD]
  run.py all     --machine s1|s2 --rep N [--treated B|E] ...   the machine's four segments in the plan's order
  run.py preflight --arm A|B|E --machine s1|s2 ...  boot the arm, run the kit's hashes gate and the probes, stop
  run.py cache --arm A|B|E --machine s1|s2 ...      cache.py's turns 1 and 2, a restart keeping the states, turn 3

--lock is a file other jobs on the machine flock; --before and --after are shell commands run inside it.
AL_SET=hard in the environment selects the second stage's task set.
Standard library only.
"""

import argparse
import concurrent.futures
import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import relay as relay_module  # noqa: E402
from tasks import CATEGORIES, split  # noqa: E402

LANE = "TF_INKLING2_COMPUTE_LANE"
# arm: (target recipe serve runs, its environment, whether the relay lists code_interpreter). spark ships the lane
# armed by the engine with the one-line tool. A: lane off; B: the client opt-in of PR #7; E: the engine arming of PR #8
# (full description); S: spark as it ships; Y: S with TF_INKLING2_STRAY_CALLS.
OFF = {"TF_INKLING2_COMPUTE_LANE_DEFAULT": "0", "TF_INKLING2_COMPUTE_LANE_SHORT_TOOL": "0"}
ARMS = {"A": ("spark", {LANE: "0"}, False), "B": ("spark", OFF, True), "S": ("spark", {}, False)}
ARMS["E"] = ("spark", {"TF_INKLING2_COMPUTE_LANE_SHORT_TOOL": "0"}, False)
ARMS["Y"] = ("spark", {"TF_INKLING2_STRAY_CALLS": "1"}, False)  # spark with call blocks read on no-tools chats (0033)
# On Mia's AI Lab's engine (engine cuda-mia): N is spark-mia-lane with the lane off, M is spark-mia-lane as it ships.
ARMS["N"] = ("spark-mia-lane", {LANE: "0", "TF_INKLING2_COMPUTE_LANE_DEFAULT": "0"}, False)
ARMS["M"] = ("spark-mia-lane", {}, False)
SEEDS = {1: 101, 2: 202}
ORDERS = {"s1": [(1, "A"), (1, "T"), (2, "T"), (2, "A")], "s2": [(1, "T"), (1, "A"), (2, "A"), (2, "T")]}
PORT = 8888
MODEL = "Inkling-2-Mini"
LIMITS = ["--memory", "8g", "--cpus", "4", "--pids-limit", "1024"]


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def docker(image: str, mounts: dict[Path, str], command: list[str], name: str = "", timeout: float | None = None):
    """One container of the sandbox image with no network; returns (exit code, output, timed out)."""
    argv = ["docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp"]
    argv += ["-e", f"AL_SET={os.environ.get('AL_SET', 'main')}"] + LIMITS + (["--name", name] if name else [])
    for host, inside in mounts.items():
        argv += ["-v", f"{host}:{inside}"]
    try:
        done = subprocess.run([*argv, image, *command], capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], capture_output=True, check=False)
        return 124, "", True
    return done.returncode, done.stdout + done.stderr, False


def listing(image: str) -> list[dict]:
    code, out, _ = docker(image, {HERE: "/bench:ro"}, ["python3", "/bench/box.py", "list"])
    if code != 0:
        raise SystemExit(f"box.py list failed: {out[-400:]}")
    return json.loads(out.strip().splitlines()[-1])


def blocks(rows: list[dict], machine: str) -> list[list[str]]:
    by: dict[str, list[str]] = {c: [] for c in CATEGORIES}
    for row in rows:
        by[row["category"]].append(row["id"])
    return split(by)[machine]


def health(port: int = PORT) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as reply:
            return reply.status == 200
    except OSError:
        return False


class Server:
    """`recipe serve spark` with an arm's environment, in its own process group, logging beside its kept states."""

    def __init__(self, args: argparse.Namespace, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        target, env, _ = ARMS[args.arm]
        self.argv = [str(args.kit / "bin" / "recipe"), "serve", "--recipe", str(args.recipe), target, str(args.engine)]
        self.argv.append(str(args.model))
        self.env = {**os.environ, **env}
        self.proc: subprocess.Popen | None = None

    def rendered(self) -> dict:
        done = subprocess.run(
            [*self.argv, "--dry-run"], cwd=self.folder, env=self.env, capture_output=True, text=True, check=False
        )
        return {"exit": done.returncode, "out": done.stdout[-4000:], "err": done.stderr[-800:]}

    def start(self, wait_s: int = 1500) -> None:
        if health():
            raise SystemExit(f"something already answers on port {PORT}")
        with open(self.folder / "serve.log", "w", encoding="utf-8") as log:
            self.proc = subprocess.Popen(
                self.argv, cwd=self.folder, env=self.env, stdout=log, stderr=log, start_new_session=True
            )
        deadline = time.monotonic() + wait_s
        while not health():
            if self.proc.poll() is not None or time.monotonic() > deadline:
                self.stop()
                raise SystemExit(f"the server did not come up; see {self.folder / 'serve.log'}")
            time.sleep(3)

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self, keep: bool = False) -> None:
        if self.proc is None:
            return
        for sig, wait in ((signal.SIGTERM, 90), (signal.SIGKILL, 20)):
            if self.proc.poll() is not None:
                break
            try:
                os.killpg(self.proc.pid, sig)
                self.proc.wait(timeout=wait)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                continue
        if not keep:
            shutil.rmtree(self.folder / ".recipe", ignore_errors=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def git_head(folder: Path) -> str:
    done = subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    return done.stdout.strip()


def facts(args: argparse.Namespace, server: Server) -> dict:
    """What a segment ran on: the binary, the kit and recipe revisions, the image's layers, the server's lane line."""
    binary = args.engine / "zig-out" / "native" / "bin" / "tensorfold-native"
    inspect = ["docker", "image", "inspect", "-f", "{{json .RootFS.Layers}}", args.image]
    layers = subprocess.run(inspect, capture_output=True, text=True, check=False).stdout.strip()
    log = (server.folder / "serve.log").read_text(encoding="utf-8", errors="replace")
    return {
        "arm": args.arm,
        "target": ARMS[args.arm][0],
        "set": dict(ARMS[args.arm][1]),
        "relay_opt_in": ARMS[args.arm][2],
        "binary_sha256": sha256(binary),
        "kit": git_head(args.kit),
        "recipe": git_head(args.recipe),
        "image_layers_sha256": hashlib.sha256(layers.encode()).hexdigest(),
        "lane_lines": [line.strip()[-200:] for line in log.splitlines() if "compute lane" in line][:4],
    }


def oc_config(run: str) -> dict:
    limits = {"context": 131072, "output": 32768}
    model = {"name": "Inkling 2 Mini", "tool_call": True, "reasoning": True, "limit": limits}
    model["capabilities"] = {"input": ["text"], "output": ["text"]}
    options = {"baseURL": f"http://127.0.0.1:8899/r/{run}/v1", "apiKey": "none", "timeout": 7200000}
    provider = {"npm": "@ai-sdk/openai-compatible", "name": "Inkling", "options": options, "models": {MODEL: model}}
    return {
        "$schema": "https://opencode.ai/config.json",
        "tools": {"experimental_image_generate": False},
        "provider": {"al": provider},
        "model": f"al/{MODEL}",
        "small_model": f"al/{MODEL}",
    }


def one(
    task: dict, order: int, args: argparse.Namespace, relay: relay_module.Relay, sock: Path, server: Server
) -> dict:
    """One task in one arm: setup, the driver under the wall cap, the check; the row it leaves."""
    run = f"{task['id']}.{args.arm}.r{args.rep}"
    folder = args.out / "runs" / run
    shutil.rmtree(folder, ignore_errors=True)
    work, oc = folder / "work", folder / "oc"
    for made in (work, oc):
        made.mkdir(parents=True)
    relay.open(run, f"{SEEDS[args.rep]}:{task['id']}", folder / "cap")
    row = {"task": task["id"], "category": task["category"], "driver": task["driver"], "arm": args.arm, "rep": args.rep}
    row.update({"machine": args.machine, "block": args.block, "order": order, "started": now()})
    if args.tasks_of != args.machine:
        row["tasks_of"] = args.tasks_of
    if not server.alive():
        return {**row, "void": "the server had stopped before the run"}
    code, out, _ = docker(
        args.image, {HERE: "/bench:ro", work: "/work"}, ["python3", "/bench/box.py", "setup", task["id"], "/work"]
    )
    if code != 0:
        return {**row, "void": f"setup failed: {out[-300:]}"}
    started = time.monotonic()
    if task["driver"] == "fc":
        mounts = {HERE: "/bench:ro", work: "/work", sock: "/sock"}
        command = ["python3", "/bench/box.py", "fc", task["id"], run, "/work"]
    else:
        (oc / "oc.json").write_text(json.dumps(oc_config(run), indent=1), encoding="utf-8")
        (oc / "prompt.txt").write_text(task["prompt"], encoding="utf-8")
        mounts = {work: "/work", sock: "/sock", oc: "/oc"}
        command = ["/opt/al/agent.sh", run]
    code, out, cut = docker(args.image, mounts, command, name=f"al-{run}", timeout=args.cap_min * 60)
    row.update({"wall_s": round(time.monotonic() - started, 1), "exit": code, "cut": cut})
    (folder / "driver.out").write_text(out[-20000:], encoding="utf-8")
    code, out, _ = docker(
        args.image,
        {HERE: "/bench:ro", work: "/work"},
        ["python3", "/bench/box.py", "check", task["id"], "/work"],
        timeout=900,
    )
    try:
        grade = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        grade = {"pass": False, "why": f"check did not report (exit {code}): {out[-200:]}"}
    row.update({"pass": bool(grade["pass"]), "why": grade["why"], **relay_module.summary(folder / "cap")})
    if not server.alive():
        row["void"] = "the server stopped during the run"
    return row


def done_rows(path: Path) -> set[tuple]:
    seen = set()
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        row = json.loads(line)
        if not row.get("void"):
            seen.add((row["task"], row["arm"], row["rep"]))
    return seen


def pending(args: argparse.Namespace) -> tuple[dict, list[str], list[str]]:
    """The task list, the segment's ids and those of them with no row yet."""
    tasks = {row["id"]: row for row in listing(args.image)}
    ids = args.only.split(",") if args.only else blocks(list(tasks.values()), args.tasks_of)[args.block - 1]
    ids = [i for i in ids if i not in args.skip.split(",")]
    return tasks, ids, [i for i in ids if (i, args.arm, args.rep) not in done_rows(args.out / "rows.jsonl")]


def segment(args: argparse.Namespace, tasks: dict, ids: list[str], todo: list[str]) -> int:
    moved = "" if args.tasks_of == args.machine else f"-of-{args.tasks_of}"
    name = f"{args.machine}{moved}-b{args.block}-{args.arm}-r{args.rep}"
    rows_path = args.out / "rows.jsonl"
    server = Server(args, args.out / "segments" / name)
    record = {"segment": name, "tasks": ids, "todo": len(todo), "began": now(), "rendered": server.rendered()}
    server.start()
    sock_dir = args.out / "sock"
    sock_dir.mkdir(exist_ok=True)
    sock_dir.chmod(0o777)
    relay = relay_module.Relay(sock_dir / "relay.sock", f"http://127.0.0.1:{PORT}", opt_in=ARMS[args.arm][2])
    record.update(facts(args, server))
    lock, failed = threading.Lock(), 0
    try:
        with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
            jobs = {pool.submit(one, tasks[i], at, args, relay, sock_dir, server): i for at, i in enumerate(todo)}
            for job in concurrent.futures.as_completed(jobs):
                try:
                    row = job.result()
                except Exception as error:  # the row records it; a rerun asks again
                    row = {
                        "task": jobs[job],
                        "arm": args.arm,
                        "rep": args.rep,
                        "void": f"{type(error).__name__}: {error}"[:300],
                    }
                row["segment"] = name
                failed += 1 if row.get("void") else 0
                with lock, open(rows_path, "a", encoding="utf-8") as out:
                    out.write(json.dumps(row) + "\n")
                print(
                    name,
                    row["task"],
                    "void" if row.get("void") else row.get("pass"),
                    row.get("wall_s"),
                    row.get("cut"),
                    flush=True,
                )
    finally:
        relay.shutdown()
        relay.server_close()
        server.stop()
        record["ended"] = now()
        (server.folder / "segment.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return 1 if failed else 0


def preflight(args: argparse.Namespace) -> int:
    """P1 and the probes of P2 and P3 on this machine in this arm: the kit's hashes gate, then preflight.py probe."""
    server = Server(args, args.out / "segments" / f"{args.machine}-pre-{args.arm}")
    server.start()
    try:
        receipt = args.out / f"gate-{args.machine}-{args.arm}.json"
        # every arm is held to spark's hashes: no hash prompt has room for a call, so none arms
        gate = [str(args.kit / "bin" / "recipe"), "gate", "--recipe", str(args.recipe), "spark", "--engine", "cuda"]
        gate += ["--only", "hashes", "--tree", str(args.engine), "--receipt", str(receipt)]
        done = subprocess.run(gate, capture_output=True, text=True, check=False)
        (args.out / f"gate-{args.machine}-{args.arm}.log").write_text(done.stdout + done.stderr, encoding="utf-8")
        print((done.stdout + done.stderr).strip()[-600:], flush=True)
        probes = [sys.executable, str(HERE / "preflight.py"), "probe", "--arm", args.arm, "--machine", args.machine]
        probed = subprocess.run([*probes, "--out", str(args.out / f"probes-{args.machine}.jsonl")], check=False)
        (server.folder / "facts.json").write_text(json.dumps(facts(args, server), indent=1), encoding="utf-8")
    finally:
        server.stop()
    return 1 if done.returncode or probed.returncode else 0


def cache(args: argparse.Namespace) -> int:
    """cache.py's two phases on one arm, the server restarted between them on the states it kept on disk."""
    server = Server(args, args.out / "segments" / f"{args.machine}-cache-{args.arm}")
    chat, rows = server.folder / "chat.json", args.out / f"cache-{args.machine}.jsonl"
    failed = 0
    try:
        for phase in (1, 2):
            server.start()
            turns = [sys.executable, str(HERE / "cache.py"), "turns", "--arm", args.arm, "--phase", str(phase)]
            failed += subprocess.run([*turns, "--chat", str(chat), "--out", str(rows)], check=False).returncode
            server.stop(keep=phase == 1)
    finally:
        server.stop()
    return 1 if failed else 0


def locked(args: argparse.Namespace) -> int:
    """The segment, inside the machine's shared lock and its before and after commands when they are given."""
    args.out.mkdir(parents=True, exist_ok=True)
    tasks, ids, todo = ({}, [], [args.mode]) if args.mode in ("preflight", "cache") else pending(args)
    if not todo:
        print(f"{args.machine} block {args.block} arm {args.arm} rep {args.rep}: nothing to do")
        return 0
    handle = open(args.lock, "a") if args.lock else None  # noqa: SIM115
    if handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
    try:
        if args.before and subprocess.run(args.before, shell=True, check=False).returncode != 0:
            raise SystemExit("--before failed")
        if args.mode in ("preflight", "cache"):
            return preflight(args) if args.mode == "preflight" else cache(args)
        return segment(args, tasks, ids, todo)
    finally:
        if args.after:
            subprocess.run(args.after, shell=True, check=False)
        if handle:
            handle.close()


def every(args: argparse.Namespace) -> int:
    """The machine's four segments: the plan's order for replicate 1, reversed for replicate 2; the lock a segment."""
    order = ORDERS[args.tasks_of] if args.rep == 1 else ORDERS[args.tasks_of][::-1]
    failed = 0
    for at, (block, arm) in enumerate(order):
        if (args.out / "STOP").exists():
            print("STOP is there: ending before", block, arm)
            return 1
        if at and args.lock:
            time.sleep(45)
        args.block, args.arm = block, args.treated if arm == "T" else args.control
        failed += locked(args)
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["tasks", "validate", "segment", "all", "preflight", "cache"])
    ap.add_argument("--image", required=True)
    ap.add_argument("--arm", choices=sorted(ARMS))
    ap.add_argument("--machine", choices=["s1", "s2"])
    ap.add_argument("--block", type=int, choices=[1, 2])
    ap.add_argument("--rep", type=int, choices=sorted(SEEDS), default=1)
    for name in ("out", "kit", "recipe", "engine", "model"):
        ap.add_argument(f"--{name}", type=lambda p: Path(p).resolve())
    ap.add_argument("--tasks-of", choices=["s1", "s2"], help="run the other machine's blocks here")
    ap.add_argument("--treated", choices=["B", "E", "S", "M"], default="B", help="the arm `all` pairs with --control")
    ap.add_argument("--control", choices=["A", "N"], default="A", help="the lane-off arm `all` runs")
    ap.add_argument("--only", default="")
    ap.add_argument("--skip", default="", help="ids a segment leaves out")
    ap.add_argument("--cap-min", type=float, default=45)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--lock")
    ap.add_argument("--before")
    ap.add_argument("--after")
    args = ap.parse_args()
    args.tasks_of = args.tasks_of or args.machine
    if args.mode == "tasks":
        rows = listing(args.image)
        shown = blocks(rows, args.machine) if args.machine else [[r["id"] for r in rows]]
        print(json.dumps(shown))
        return 0
    if args.mode == "validate":
        code, out, _ = docker(args.image, {HERE: "/bench:ro"}, ["python3", "/bench/box.py", "validate"], timeout=3600)
        print(out)
        return code
    return every(args) if args.mode == "all" else locked(args)


if __name__ == "__main__":
    sys.exit(main())
