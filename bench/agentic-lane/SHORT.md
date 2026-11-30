# The engine arms the lane with a one-line tool: stock OpenCode, lane off against `spark` as it ships

[ARMED.md](ARMED.md) found the engine arming free in pass rate and a large gain in stage 2, with coding sessions a
median 74 s longer. `patches/cuda` 0032 (`TF_INKLING2_COMPUTE_LANE_SHORT_TOOL=1`) declares the built-in tool as
"Run Python for exact computation; print() the result." with a bare `code` parameter, in place of the full
description of the sandbox's limits. This reruns the repo tasks, a handful of other stage 1 tasks and stage 2, lane
off (A) against the engine arming with the one-line tool (S), OpenCode as it ships. The numbers are rebuilt from
`receipts/short*/` by `receipts.py`.

## Verdict

1. **The one-line tool costs 80 prompt tokens a request, not 127.** The rest is the template's tool wrapper and the
   parameter schema.
2. **Coding sessions cost less.** `repo`: a median 45 s longer than lane off (95% interval -27 to +119), where the
   full description gave +74 s (+6 to +156). Requests are equal (+0, -2 to +3).
3. **Stage 2 holds.** Lane off 41 of 48, S 48 of 48 (+14.6 points, +2.1 to +29.2, McNemar p 0.016), the median run 48
   s against 117 s; S wrote 70,590 completion tokens where the full description wrote 84,451 and lane off 336,410.
4. **Stage 1 comes out the same.** 46 of 46 pairs in both arms.
5. **No lane call reached the client.** 0 `python` calls in 1,136 replies, no request errors.

So `spark` ships both switches.

## What was run

Recipe at this branch, kit `539b913`, engine tree `15e0e007` (0001-0032), one binary (sha256 `c8275373...`) on both
DGX Sparks, the sandbox image of PR #8 rebuilt to the same layers. A is `spark` with `TF_INKLING2_COMPUTE_LANE=0`; S
was the arm `spark-armed-short` (`spark` with both switches, as `spark` now ships). Each machine ran the repo tasks
PR #8 gave it (14 in all) and the first task of each other category (10 in all), A and S paired on that machine, two
replicates, the order mirrored between the machines. Stage 2's 24 tasks ran on s2, both arms of each task together,
when s1 was still in stage 1.

| Check | Result |
| --- | --- |
| The hashes gate, A and S, each Spark | 12/12 equal, four times |
| PR #8's probes, A | every hash equal to PR #8's |
| P2, P3, P4 | the Sparks agree; the probes S cannot arm equal A; those it arms differ, the lane ran, no `python` reached the client |
| The opt-out probe in S | token for token A |
| `cache.py` in S: prompt / cached tokens, turns 1, 2 and 3 after a restart | 429 / 0, 525 / 428, 689 / 524 on both Sparks |

## Stage 1: the repo tasks and five other categories

| | pairs | A, lane off | S, lane on | S - A, points (95%) | S wins / A wins | McNemar p |
| --- | --- | --- | --- | --- | --- | --- |
| all | 46 | 46/46 | 46/46 | +0.0 (+0.0, +0.0) | 0 / 0 | 1.000 |
| repo | 26 | 26/26 | 26/26 | +0.0 (+0.0, +0.0) | 0 / 0 | 1.000 |

| `repo`, 26 pairs | A median | S median | median of S - A (95%) | A total | S total |
| --- | --- | --- | --- | --- | --- |
| wall_s | 234 | 216 | +45 (-27, +119) | 8,901 | 10,248 |
| requests | 12 | 12 | +0 (-2, +3) | 328 | 333 |
| completion_tokens | 1,566 | 2,860 | +653 (-1, +1,142) | 67,339 | 83,591 |

The lane was called in `math` (8 calls) and `fc` (4), never in `repo`, `control`, `csv` or `chain`. Every table is in
[`receipts/short/tables.md`](receipts/short/tables.md).

| cut run | arm | replicate | ran on | requests | prompt tokens | check at the cut |
| --- | --- | --- | --- | --- | --- | --- |
| repo-04 | A | 2 | s1 | 15 | 336,371 | failed |
| repo-04 | S | 1 | s1 | 20 | 380,633 | failed |
| repo-04 | S | 2 | s1 | 18 | 494,529 | passed |

## Why `repo-04` runs to the cap

It reached the 45-minute cap in all three armed runs of PR #8 and this test and in one lane-off run here; the lane
off took 40, 20 and 37 minutes when it finished. It never called the lane. From the captured requests of A and S in
replicate 1:

- **Each turn reads the whole session again.** Every request after the first resumes the prompt cache only up to the
  first user turn (6,408 of 6,569 tokens at turn 2, 6,408 of 40,951 at turn 18), in both arms. OpenCode sends the
  earlier turns back with their reasoning, so the re-rendered first assistant turn differs from the tokens the model
  wrote and nothing after it is reused. A turn of 30,000 to 40,000 tokens takes 85 to 150 s however short its reply.
- **One reply can run long.** In S replicate 1 request 19 thought for 25,315 tokens (1,010 s); the cap fell in the
  next.

So the cap is set by the prompt cache's miss on OpenCode's history, in both arms, with arming only shifting where a
long session ends. That miss is the largest cost in every OpenCode session on this profile and is its own fix in the
engine.

## Stage 2: function calling with bulk arithmetic

| | pairs | A, lane off | S, lane on | S - A, points (95%) | S wins / A wins | McNemar p |
| --- | --- | --- | --- | --- | --- | --- |
| all | 48 | 41/48 (85.4%; 72.8, 92.8) | 48/48 (100.0%; 92.6, 100.0) | +14.6 (+2.1, +29.2) | 7 / 0 | 0.016 |

| per run | A median | S median | median of S - A (95%) | A total | S total |
| --- | --- | --- | --- | --- | --- |
| wall_s | 117 | 48 | -70 (-102, -45) | 9,972 | 2,508 |
| completion_tokens | 4,107 | 1,210 | -2,644 (-3,838, -1,687) | 336,410 | 70,590 |

Lane off is token for token PR #8's lane off again.

## Limits

- Two replicates; the `repo` row is 13 tasks, and its interval is wide. The +45 s against +74 s is two runs of the
  same design, not one paired comparison of the two descriptions.
- The client's own `code_interpreter` now also gets the one-line declaration; Q2 measured that path with the full
  description.

## Receipts

`receipts/short/` (preflight, cache, segments, rows, result, tables) and `receipts/short-hard/`;
`../../receipts/gate-spark-short.json` and `soak-spark-short.json` for `spark` as it ships.
