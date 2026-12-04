# The Compute Lane

The Compute Lane runs Inkling 2 Mini's `code_interpreter` calls inside its reply. Each call runs in a sandbox that uses
Landlock and seccomp. Its output goes back into the reply, and the model goes on thinking. With the lane armed by the
engine, every thinking chat gets exact arithmetic, even when the client offers no code tool, and no lane call ever
reaches the client.

`[engine.mia-lane]` is Mia's AI Lab's engine (`[engine.mia]`, [spark.md](spark.md)) plus
[`patches/mia-lane`](../patches/mia-lane) 0001-0012. `spark-mia-lane`, the Spark default, is `spark-mia` with the
lane armed by the engine.

## What it costs and what it gives

All of this was measured on one GB10, `spark-mia` against `spark-mia-lane`.

- **No tools, the same tokens.** Greedy replies hash the same with the lane as without it, and every `recipe bench`
  cell has equal tokens.
- **No decode cost.**
  - `recipe bench spark-mia spark-mia-lane` found no difference, with every cell within 0.2%.
  - `dec.py` greedy was within 0.9% at 1, 2 and 8 streams.
- **Compute-heavy agent tasks.**
  - The test: stock OpenCode on 24 function-calling tasks with bulk arithmetic and no code tool, each task twice per
    arm.
  - The lane passes 48 of 48, against 44 of 48 without it.
  - The median task takes 17 s against 46 s, with a fifth of the completion tokens.
- **No leaks.** All 68 lane calls were clean. No reply named a tool the client had not offered, and no reply held call
  markup in its content. Every reply after a tool result went on thinking.


## Behaviour

`TF_INKLING2_COMPUTE_LANE_DEFAULT=1` makes the engine offer the built-in tool to every thinking chat that has room for
a call. Room means `max_tokens` of 1024 or more, and no stop strings, logprobs or structured output.

- **Where it goes.** The built-in tool is offered after the client's own tools, and its calls never reach the client.
- **A client that lists `code_interpreter` itself** gets the same single declaration. A call with no token room left
  ends the reply at `length` instead of going out as a `python` call.
- **A client's own function named `python`** keeps its name, and no built-in is offered.
- **Opting out.** A request opts out with `"tensorfold": {"compute_default": false}`. A server opts out with
  `--no-compute-default`.
- **The short declaration.** `TF_INKLING2_COMPUTE_LANE_SHORT_TOOL=1` declares the tool in one line: "Run Python for
  exact computation; print() the result.", with a bare `code` parameter.

To turn the lane off, set both `TF_INKLING2_COMPUTE_LANE=0` and `TF_INKLING2_COMPUTE_LANE_DEFAULT=0`. The engine refuses
the default without the lane.

## Switches

`spark-mia-lane` sets seven product switches under the kit's switch policy. Each one names its reason, its doc, the
hardware it applies to and its receipt.

| Switch | What | Receipt |
| --- | --- | --- |
| `TF_INKLING2_COMPUTE_LANE=1` | `code_interpreter` calls run in a Landlock and seccomp sandbox inside the reply (0001-0004) | [`w29-bench-mia-lane-receipt.json`](../bench/mia-lane/receipts/w29-bench-mia-lane-receipt.json) |
| `TF_INKLING2_COMPUTE_LANE_BLAS_THREADS=1` | a lane job's numpy starts its BLAS with one thread, so the import fits the sandbox's 1 GiB (0006) | [`q2-spark-lane-fixes.json`](../receipts/q2-spark-lane-fixes.json) |
| `TF_INKLING2_COMPUTE_LANE_CALL_ERRORS=1` | a lane call whose JSON is broken gets a tool error, where the reply used to end (0007) | [`q2-spark-lane-fixes.json`](../receipts/q2-spark-lane-fixes.json) |
| `TF_INKLING2_COMPUTE_LANE_STATE=1` | a lane call sees what the reply's earlier clean calls defined (0008) | [`q2-spark-lane-fixes.json`](../receipts/q2-spark-lane-fixes.json) |
| `TF_INKLING2_COMPUTE_LANE_MAX_CALLS=16` | 16 lane calls a reply, not 8 (0009) | [`q2-spark-lane-fixes.json`](../receipts/q2-spark-lane-fixes.json) |
| `TF_INKLING2_COMPUTE_LANE_DEFAULT=1` | the engine arms the lane for every thinking chat (0010) | [`short/result.json`](../bench/agentic-lane/receipts/short/result.json) |
| `TF_INKLING2_COMPUTE_LANE_SHORT_TOOL=1` | the built-in tool declared in one line: 80 prompt tokens a request, not 127 (0011) | [`short/result.json`](../bench/agentic-lane/receipts/short/result.json) |

The fixes, the engine arming and the short tool all began as experiments. They were measured with the same lane code
on an earlier upstream-main CUDA engine.

- **The fixes.** On Q2's 120 reasoning-heavy questions with no deadline, the lane with the fixes answered 114 against
  110 without them. The fixes also cut:
  - `NameError` calls from 61 to 5;
  - numpy import failures from 20 to 0;
  - calls refused at the cap from 21 to 10.
- **The engine arming and the short tool.** Stock OpenCode lists no code tool. Against the lane off
  ([`bench/agentic-lane/receipts/short`](../bench/agentic-lane/receipts/short)):
  - agentic tasks came out the same in both arms;
  - the 24 bulk-arithmetic tasks passed 48 of 48 against 41;
  - no lane call reached the client.

  Coding sessions ran a median 45 s longer with the one-line tool (95% interval -27 to +119 s).

0012 also carries `TF_INKLING2_STRAY_CALLS`. No profile here sets it, so Mia's AI Lab's `0050` behaviour stays as
she ships it.

## Patches

| Patch | What |
| --- | --- |
| 0001-0004 | the sandboxed executor, the lane, niceness, and Inkling 2's calls to the built-in tool |
| 0005 | the compute default |
| 0006-0011 | the lane's fixes: `_BLAS_THREADS`, `_CALL_ERRORS`, `_STATE`, `_MAX_CALLS`, the engine-armed `_DEFAULT`, `_SHORT_TOOL` |
| 0012 | `TF_INKLING2_STRAY_CALLS` as her `0050` reads it, plus, set to 1, code calls on a chat whose only tool is the lane's |

The lane was ported from the [DeepSeek V4.1 Spark kit](https://github.com/jayleaton/deepseek-v41-tensorfold-spark). It
runs on TensorFold's lane host. See [CREDITS.md](../CREDITS.md).

## Evidence

- [`bench/mia-lane/receipts`](../bench/mia-lane/receipts): the `recipe bench` receipt, the three gates, and each
  step's line (`win29.txt`, `win30.txt`).
- [`bench/agentic-lane/receipts/mia-lane`](../bench/agentic-lane/receipts/mia-lane): the agentic run's rows,
  segments, result and tables, and `checks.txt` with the leak and thinking counts.
- [`bench/agentic-lane`](../bench/agentic-lane): the harness. It uses OpenCode in a sandbox image built from
  `image/Dockerfile`, runs each task's two arms in ABBA order, and scores them with McNemar's test.
