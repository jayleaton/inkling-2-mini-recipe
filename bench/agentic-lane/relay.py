"""The relay every request of both arms passes through: seeds it, opts arm B in to the lane, and records the reply.

A run reaches it on a unix socket at /r/RUN/v1/..., so a sandbox with no network has one way out. Standard library only.
"""

import hashlib
import http.client
import json
import socketserver
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler
from pathlib import Path

OPT_IN = {"type": "code_interpreter"}
LIMIT_NOTE = "[call limit reached"  # compute_turns.zig's limit_note, as a call past the cap is answered
SAMPLING = ("temperature", "top_p", "top_k", "max_tokens", "max_completion_tokens", "tool_choice")


def seed_for(key: str, ordinal: int) -> int:
    """The seed of a run's Nth request: the same in both arms, since the key names no arm."""
    return int(hashlib.sha256(f"{key}:{ordinal}".encode()).hexdigest()[:8], 16) & 0x7FFFFFFF


def outcome(call: dict) -> str:
    """One lane call's outcome, from the report the server streams for it."""
    status, output = call.get("status"), call.get("output") or ""
    if LIMIT_NOTE in output:
        return "refused_cap"
    if status == "ok":
        return "ok"
    if status == "exit_error":
        for name, kind in (
            ("ModuleNotFoundError", "missing_module"),
            ("ImportError", "missing_module"),
            ("NameError", "name_error"),
            ("FileNotFoundError", "no_file"),
            ("PermissionError", "no_file"),
        ):
            if name in output:
                return kind
        return "error"
    return {"unavailable": "broken_call"}.get(status or "", status or "unknown")


def read_reply(raw: bytes, streamed: bool) -> dict:
    """Usage, finish, tool calls, lane calls and the token hash of one reply, streamed or whole."""
    out: dict = {
        "usage": None,
        "finish": None,
        "tools": [],
        "lane": [],
        "token_sha256": None,
        "chars": 0,
        "thinking_chars": 0,
    }
    chunks = []
    if streamed:
        for line in raw.split(b"\n"):
            line = line.strip()
            if line.startswith(b"data:") and line[5:].strip() not in (b"", b"[DONE]"):
                try:
                    chunks.append(json.loads(line[5:]))
                except ValueError:
                    out["broken_chunks"] = out.get("broken_chunks", 0) + 1
    else:
        try:
            chunks.append(json.loads(raw))
        except ValueError:
            return out
    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue
        out["usage"] = chunk.get("usage") or out["usage"]
        fold = chunk.get("tensorfold") or {}
        out["token_sha256"] = fold.get("token_sha256") or out["token_sha256"]
        if not streamed:
            out["lane"] += [
                {"outcome": outcome(c), "exec_ms": c.get("exec_ms")}
                for c in (fold.get("compute") or {}).get("calls") or []
            ]
        for choice in chunk.get("choices") or []:
            part = choice.get("delta") or choice.get("message") or {}
            out["chars"] += len(part.get("content") or "")
            out["thinking_chars"] += len(part.get("reasoning_content") or part.get("reasoning") or "")
            out["tools"] += [
                c["function"]["name"] for c in part.get("tool_calls") or [] if (c.get("function") or {}).get("name")
            ]
            if part.get("compute"):
                out["lane"].append({"outcome": outcome(part["compute"]), "exec_ms": part["compute"].get("exec_ms")})
            out["finish"] = choice.get("finish_reason") or out["finish"]
    return out


class Run:
    """One run's seed key, capture folder and request count."""

    def __init__(self, key: str, folder: Path) -> None:
        self.key, self.folder, self.count, self.lock = key, folder, 0, threading.Lock()
        folder.mkdir(parents=True, exist_ok=True)

    def next(self) -> int:
        with self.lock:
            self.count += 1
            return self.count


class Relay(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """Listens on a unix socket and forwards to the engine at `upstream`; `opt_in` lists the lane's tool (arm B)."""

    daemon_threads = True

    def __init__(self, socket_path: Path, upstream: str, opt_in: bool) -> None:
        socket_path.unlink(missing_ok=True)
        super().__init__(str(socket_path), Handler)
        socket_path.chmod(0o666)
        self.upstream, self.opt_in, self.runs = urllib.parse.urlsplit(upstream), opt_in, {}
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def open(self, run: str, key: str, folder: Path) -> None:
        self.runs[run] = Run(key, folder)

    def prepare(self, body: dict, run: Run, ordinal: int) -> dict:
        """The request as it goes to the engine, and what the driver had set."""
        sent = {name: body[name] for name in SAMPLING if name in body}
        body["seed"] = seed_for(run.key, ordinal)
        if body.get("stream"):
            body["stream_options"] = {**(body.get("stream_options") or {}), "include_usage": True}
        if self.opt_in and body.get("tool_choice") in (None, "auto"):
            tools = body.get("tools") or []
            if OPT_IN not in tools:
                body["tools"] = [*tools, OPT_IN]
        return sent


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_: object) -> None:
        pass

    def address_string(self) -> str:
        return "unix"

    def relay(self) -> None:
        server: Relay = self.server
        parts = self.path.split("/", 3)
        run = server.runs.get(parts[2]) if len(parts) == 4 and parts[1] == "r" else None
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        if run is None:
            self.send_error(404, "no such run")
            return
        path, ordinal = "/" + parts[3], run.next()
        note: dict = {"n": ordinal, "path": path, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        streamed = False
        if body and path.endswith("/chat/completions"):
            try:
                request = json.loads(body)
                note["sent"] = server.prepare(request, run, ordinal)
                note["seed"], note["messages"] = request["seed"], len(request.get("messages") or [])
                note["offered"] = [
                    (t.get("function") or {}).get("name") or t.get("type") for t in request.get("tools") or []
                ]
                streamed = bool(request.get("stream"))
                body = json.dumps(request).encode()
            except (ValueError, AttributeError):
                note["unread_request"] = True
        if body:
            (run.folder / f"{ordinal:04d}-req.json").write_bytes(body)
        started, raw = time.monotonic(), bytearray()
        link = http.client.HTTPConnection(server.upstream.hostname, server.upstream.port or 80, timeout=7200)
        skip = ("host", "connection", "content-length", "accept-encoding")
        headers = {k: v for k, v in self.headers.items() if k.lower() not in skip}
        headers["Content-Length"] = str(len(body))
        try:
            link.request(self.command, path, body=body or None, headers=headers)
            reply = link.getresponse()
            note["status"] = reply.status
            self.send_response(reply.status)
            for name, value in reply.getheaders():
                if name.lower() not in ("transfer-encoding", "connection", "content-length"):
                    self.send_header(name, value)
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            while chunk := reply.read1(65536):
                raw += chunk
                self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError):
            note["client_left"] = True
        except (OSError, http.client.HTTPException) as error:
            note["relay_error"] = repr(error)[:300]
        finally:
            link.close()
            self.close_connection = True
            note["seconds"] = round(time.monotonic() - started, 2)
            (run.folder / f"{ordinal:04d}-resp.raw").write_bytes(bytes(raw))
            if "sent" in note:
                note.update(read_reply(bytes(raw), streamed))
            with run.lock, open(run.folder / "relay.jsonl", "a", encoding="utf-8") as log:
                log.write(json.dumps(note) + "\n")

    do_GET = do_POST = relay


def summary(folder: Path) -> dict:
    """A run's totals from its relay log: requests, tokens, finishes, the driver's tool calls and the lane's calls."""
    out: dict = {
        "requests": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "finishes": {},
        "tools": {},
        "lane": {},
        "errors": 0,
        "cached_tokens": 0,
    }
    out.update({"lane_ms": 0.0, "engine_seconds": 0.0, "offered_lane": 0, "sent": []})
    log = folder / "relay.jsonl"
    for line in log.read_text(encoding="utf-8").splitlines() if log.exists() else []:
        note = json.loads(line)
        if "sent" not in note:
            continue
        out["requests"] += 1
        out["engine_seconds"] += note.get("seconds") or 0
        out["errors"] += 1 if note.get("status") != 200 or note.get("relay_error") else 0
        out["offered_lane"] += 1 if "code_interpreter" in (note.get("offered") or []) else 0
        usage = note.get("usage") or {}
        out["prompt_tokens"] += usage.get("prompt_tokens") or 0
        out["completion_tokens"] += usage.get("completion_tokens") or 0
        out["cached_tokens"] += (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        finish = note.get("finish") or "none"
        out["finishes"][finish] = out["finishes"].get(finish, 0) + 1
        for name in note.get("tools") or []:
            out["tools"][name] = out["tools"].get(name, 0) + 1
        for call in note.get("lane") or []:
            out["lane"][call["outcome"]] = out["lane"].get(call["outcome"], 0) + 1
            out["lane_ms"] += call.get("exec_ms") or 0
        if note["sent"] not in out["sent"]:
            out["sent"].append(note["sent"])
    out["engine_seconds"], out["lane_ms"] = round(out["engine_seconds"], 1), round(out["lane_ms"], 1)
    return out
