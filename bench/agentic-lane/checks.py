"""checks.py, run in a run folder: pass rates and McNemar by pair, lane calls and outcomes, tools a reply named that the
client did not offer, call markup in content, and whether replies think after a tool result and after a lane call.
Arms N and M (spark-mia-lane off and on). Standard library only."""
import json, glob, os, re, math, collections
rows = [json.loads(l) for l in open("rows.jsonl")]
by = collections.defaultdict(dict)
for r in rows: by[(r["task"], r["rep"])][r["arm"]] = r
pN = sum(r["pass"] for r in rows if r["arm"] == "N"); pM = sum(r["pass"] for r in rows if r["arm"] == "M")
b = sum(1 for v in by.values() if v["N"]["pass"] and not v["M"]["pass"]); c = sum(1 for v in by.values() if v["M"]["pass"] and not v["N"]["pass"])
n = b + c; p = min(1, 2 * sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n) if n else 1
print(f"pairs {len(by)} N {pN}/48 M {pM}/48 discordant N-only {b} M-only {c} McNemar p {p:.4f}")
med = lambda a: sorted(a)[len(a)//2]
for arm in "NM":
    rr = [r for r in rows if r["arm"] == arm]
    print(arm, "median wall", med([r["wall_s"] for r in rr]), "cut", sum(1 for r in rr if r["cut"]), "errors", sum(r["errors"] or 0 for r in rr if isinstance(r["errors"], int)), "lane runs", sum(1 for r in rr if r["lane"]), "requests", sum(r["requests"] for r in rr))
stats = collections.Counter(); leaks = []; after_tool = collections.Counter(); after_lane = collections.Counter(); outcomes = collections.Counter()
for d in sorted(glob.glob("runs/*/cap")):
    arm = d.split("/")[1].split(".")[1]
    for line in open(f"{d}/relay.jsonl"):
        e = json.loads(line); stats[arm, "replies"] += 1
        for t in e["tools"]:
            if t not in e["offered"]: leaks.append((d, e["n"], t))
        for l in e["lane"]: stats[arm, "lane_calls"] += 1; outcomes[arm, l["outcome"]] += 1
        req = json.load(open(f"{d}/{e['n']:04d}-req.json"))
        last = req["messages"][-1]["role"]
        if last == "tool":
            after_tool[arm, "replies"] += 1
            if e["thinking_chars"] > 0: after_tool[arm, "thinking"] += 1
        raw = open(f"{d}/{e['n']:04d}-resp.raw", "rb").read().decode("utf-8", "replace")
        chunks = []
        for x in raw.split("\n"):
            if x.startswith("data:") and x[5:].strip() not in ("", "[DONE]"):
                try: chunks.append(json.loads(x[5:]))
                except ValueError: pass
        if not chunks:
            try: chunks = [json.loads(raw)]
            except ValueError: pass
        content = ""; seen = False; more = False
        for ch in chunks:
            for cc in (ch.get("choices") or []) if isinstance(ch, dict) else []:
                dl = cc.get("delta") or cc.get("message") or {}
                content += dl.get("content") or ""
                if dl.get("compute"): seen = True
                elif seen and (dl.get("reasoning_content") or dl.get("reasoning")): more = True
        if re.search(r"<\|[a-z_]*(call|tool)|code_interpreter|<tool_call|\"name\"\s*:\s*\"python\"", content):
            leaks.append((d, e["n"], "markup in content"))
        if seen: after_lane[arm, "replies"] += 1; after_lane[arm, "thinking"] += more
print("replies", dict(stats)); print("lane outcomes", dict(outcomes))
print("leaks", len(leaks), leaks[:5])
print("after a tool result: thinking", dict(after_tool))
print("after a lane call in the reply: thinking", dict(after_lane))
