# The engine arms the lane: stock OpenCode, lane off against engine arming

[REPORT.md](REPORT.md) found that OpenCode never lists `code_interpreter`, so the lane never armed in an OpenCode
session. `patches/cuda` 0031 (`TF_INKLING2_COMPUTE_LANE_DEFAULT=1`, the arm `spark-armed`) has the engine arm the
lane for every thinking chat with room for a call. This reruns that report's harness with OpenCode as it ships, no
code tool declared and no relay opt-in. The numbers are rebuilt from `receipts/armed*/` by `receipts.py`.

## Verdict

1. **OpenCode as shipped now gets the lane.** 46 lane calls in 32 of 120 stage 1 runs and 68 calls in all 48 stage
   2 runs, where PR #7 saw none. No lane call reached the client: 0 `python` calls in 1,985 replies, no request
   errors.
2. **Stage 1 comes out the same.** 118 of 118 pairs passed in both arms (+0.0 points, 95% interval 0.0 to 0.0).
3. **Stage 2 gains as the client opt-in did.** Lane off 41 of 48, engine arming 48 of 48 (+14.6 points, +2.1 to
   +29.2, McNemar p 0.016), median run 56 s against 117 s. Every one of the 96 runs is token for token the run PR #7
   recorded: lane off against its lane off, engine arming against its relay opt-in (B).
4. **Coding sessions cost more time, again.** The median run is +3 s overall (-5 to +8), but `repo` sessions run a
   median 74 s longer (+6 to +156), as PR #7 found (+81 s), in runs that never called the lane. And `repo-04` hit
   the 45-minute cap with engine arming in both replicates on s1 (lane off: 40 and 20 minutes, both passed).
5. **Off, nothing changes; on, the prompt cache and kept states still work.** Details below.

Recommendation: ship engine arming on in `spark`. The pass rate was never lower over 166 pairs, the gain where
the model has to compute is large, and the declaration costs nothing in cache reuse. The open cost is time in long
coding sessions: one more tool changes the path a session takes (8% more requests, 31% more completion tokens in
`repo`). That deserves its own look, such as a shorter tool description, but it does not change a result.

## What was run

- **Build.** Recipe at this branch, kit `539b913`, engine tree `bdc70ac4` (0001-0031), one binary (sha256
  `9882baa0...`) on both DGX Sparks, one sandbox image (OpenCode 2.2.7, rebuilt from `image/Dockerfile`; PR #7's was
  gone), both task sets valid (60 of 60, 24 of 24).
- **Arms.** A is `spark` with `TF_INKLING2_COMPUTE_LANE=0`. E is `spark-armed`: `spark` with the switch on. The
  relay sends every request as the driver wrote it, in both arms.
- **Design.** PR #7's: each task's two arms on one machine, two replicates, ABBA order mirrored between the
  machines, one task at a time, the same seeds, a 45-minute cap. A cut run is left out of its pair and listed, not
  scored.

## Off and on, before the split

| Check | Result |
| --- | --- |
| The hashes gate, A and B, each Spark | 12/12 equal, four times |
| PR #7's ten probes per Spark, new tree, switch off | 20 of 20 hashes equal to PR #7's |
| P2: the Sparks agree | every probe, every arm |
| P3: E's probes with no room for a call or a code tool declared | equal to A (the `chat`, `tools` and opt-out probes) |
| P4: E's probes with room and no `code_interpreter` | differ from A, the lane ran, no `python` call reached the client |
| E with `code_interpreter` listed by the client | token for token B, the client opt-in |
| `"tensorfold": {"compute_default": false}` in E | token for token A |
| `recipe gate spark` on the new tree | conformance 5/5 (plants 5/5 red), hashes 12/12, nondeterminism, canary 3/3, tools 2/2 |
| `recipe gate spark` with the switch on (s1) | the same; the server logged `compute default: every thinking chat gets the built-in tool` |
| `recipe soak spark` with the switch on, 30 minutes (s2) | stable, 7 probes, 173 requests, 0 failed |

The gate and soak with the switch on ran as `spark` with `TF_INKLING2_COMPUTE_LANE_DEFAULT=1` in the environment:
the kit refuses the arm `spark-armed` for want of its own hash rows, and its server is the same. Default outputs did
not move, so no hashes were re-recorded.

## The prompt cache and kept states

`cache.py`: a three-turn agent chat with OpenCode's tools, turns 1 and 2, then a restart of the server on the states
it kept in `.recipe/sessions`, then turn 3. Equal on both Sparks.

| Arm | turn 1 prompt / cached | turn 2 | turn 3, after the restart |
| --- | --- | --- | --- |
| A | 349 / 0 | 627 / 348 | 932 / 626 |
| E | 476 / 0 | 613 / 475 | 691 / 612 |

Each turn resumes from all of the turn before it, after a restart too: the declaration sits at the same place in
every turn (after the client's tools in the system turn), so a next turn shares every token. Its cost is 127 prompt
tokens a request. In stage 1 the cached share of the prompt is the same in both arms (`repo`: 55% and 54%).

## Stage 1: 60 agentic tasks, OpenCode as shipped

| | pairs | A, lane off | E, lane on | E - A, points (95%) | E wins / A wins | McNemar p |
| --- | --- | --- | --- | --- | --- | --- |
| all | 118 | 118/118 (100.0%; 96.8, 100.0) | 118/118 (100.0%; 96.8, 100.0) | +0.0 (+0.0, +0.0) | 0 / 0 | 1.000 |

Every category, replicate and machine is 100% in both arms ([`receipts/armed/tables.md`](receipts/armed/tables.md)).

| per run | A median | E median | median of E - A (95%) | A total | E total |
| --- | --- | --- | --- | --- | --- |
| wall_s | 77 | 84 | +3 (-5, +8) | 18,514 | 21,422 |
| requests | 6 | 6 | +0 (+0, +0) | 833 | 880 |
| prompt_tokens | 44,184 | 44,202 | +508 (+287, +1,108) | 7,801,604 | 8,713,482 |
| cached_tokens | 37,659 | 38,365 | +508 (+381, +826) | 5,078,431 | 5,483,249 |
| completion_tokens | 1,586 | 1,741 | +36 (-68, +146) | 261,724 | 284,790 |

| lane in E | runs | runs with a call | calls | passed with a call | passed without | outcomes |
| --- | --- | --- | --- | --- | --- | --- |
| repo | 28 | 0 | 0 | 0/0 | 26/28 | - |
| control | 16 | 0 | 0 | 0/0 | 16/16 | - |
| csv | 20 | 2 | 2 | 2/2 | 18/18 | no_file 2 |
| math | 24 | 15 | 28 | 15/15 | 9/9 | ok 26, error 1, missing_module 1 |
| chain | 16 | 0 | 0 | 0/0 | 16/16 | - |
| fc | 16 | 15 | 16 | 15/15 | 1/1 | ok 16 |

| cut run | arm | replicate | ran on | requests | prompt tokens | check at the cut |
| --- | --- | --- | --- | --- | --- | --- |
| repo-04 | E | 1 | s1 | 22 | 429,015 | failed |
| repo-04 | E | 2 | s1 | 25 | 592,198 | failed |

The `repo` time, the one cost PR #7 asked to look at again (exploratory, by category):

| `repo`, 26 pairs | A | E |
| --- | --- | --- |
| median run, s | 204 | 303 |
| median of E - A, s (95%) | | +74 (+6, +156) |
| requests | 334 | 361 |
| completion tokens | 74,149 | 97,380 |
| uncached prompt tokens a request | 5,612 | 5,825 |
| seconds a request | 28.9 | 31.5 |

No `repo` run called the lane, and a request's uncached prompt grew by about the declaration. The time is the
sessions taking more turns and writing more, as with the client opt-in, so it is the offered tool changing the path,
not the lane or the cache. `repo-08` went the other way (11 and 19 minutes with E, 28 and 7 without).

## Stage 2: function calling with bulk arithmetic

| | pairs | A, lane off | E, lane on | E - A, points (95%) | E wins / A wins | McNemar p |
| --- | --- | --- | --- | --- | --- | --- |
| all | 48 | 41/48 (85.4%; 72.8, 92.8) | 48/48 (100.0%; 92.6, 100.0) | +14.6 (+2.1, +29.2) | 7 / 0 | 0.016 |

| per run | A median | E median | median of E - A (95%) | A total | E total |
| --- | --- | --- | --- | --- | --- |
| wall_s | 117 | 56 | -59 (-101, -42) | 9,990 | 2,814 |
| completion_tokens | 4,107 | 1,512 | -2,214 (-3,457, -1,689) | 336,410 | 84,451 |

All 48 E runs called the lane: 68 calls, 67 clean. The four lane-off replies that ended at the 32,768-token budget
are the only `length` finishes in either stage. This stage ran on both Sparks this time, 24 pairs each.

## Limits

- Stage 1 is at its ceiling in both arms: it bounds harm, not benefit. Stage 2 is the lane's best case.
- One model, one profile, one OpenCode version, two replicates; the `repo` row is a description over 13 tasks.
- The lane's Python is still the host's standard library (one `missing_module`), and it has no files (`no_file` 2).

## Receipts

| File | Holds |
| --- | --- |
| `receipts/armed/preflight.json` | the hashes gate per arm and Spark, each boot's facts, the probes and P2 to P4 |
| `receipts/armed/cache.jsonl` | `cache.py`'s turns, per arm and Spark |
| `receipts/armed/segments.json`, `receipts/armed-hard/segments.json` | each segment: arm, target, tasks, times, binary, kit, recipe, image |
| `receipts/armed/rows.jsonl`, `receipts/armed-hard/rows.jsonl` | one row a run |
| `receipts/armed/result.json`, `receipts/armed-hard/result.json`, `tables.md` | every number above |
| `../../receipts/gate-spark-0031.json`, `gate-spark-armed.json`, `soak-spark-armed.json` | the gates and the soak |
