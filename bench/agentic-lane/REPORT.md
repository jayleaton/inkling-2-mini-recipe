# Does the compute lane help in real agentic work? Report

The plan, with every change made to it and why, is [PLAN.md](PLAN.md). The numbers below are rebuilt from
`receipts/` by `receipts.py`.

## Verdict

1. **In OpenCode as it ships, the lane does nothing.** OpenCode never lists `code_interpreter`, and a request that
   does not list it is rendered exactly as with the lane off: the four probes without it return the same token
   hashes in both arms on both Sparks. A user who points OpenCode at the `spark` profile gets no lane.
2. **With a client that asks for the lane, real agentic work comes out the same.** Over 60 tasks driven by OpenCode
   and a function-calling loop, lane off passed 115 and lane on passed 116 of the 116 pairs that finished. The
   difference is +0.9 points (95% interval 0.0 to +2.6), McNemar p 1.000. The model passes nearly everything
   without the lane, so this stage could show the lane hurting and did not; it had little room to show it helping.
   Where the agent has a shell it computes there: the lane was never called in `repo`, `control` or `chain` runs.
3. **Where the lane is the only way to compute, it helps: more right answers in half the time.** On 24
   function-calling tasks with no code tool and arithmetic over 34 to 45 rows (the second stage, written as the
   lane's best case), lane off passed 41 and lane on 48 of 48 pairs (+14.6 points, 95% interval +2.1 to +29.2,
   McNemar p 0.016). The median run took 56 s with the lane against 116 s without. Of the seven lane-off failures,
   four were the reply running out of its 32,768-token budget while doing the arithmetic by hand and three were
   wrong by 1 to 35 cents.
4. **Offering the lane costs little.** In the first stage the median run was 6 s longer with the lane offered (95%
   interval 0 to +12), and each request carries 127 more prompt tokens for the tool's description.

So: keep the lane on in `spark`. It is free for OpenCode users because it never arms, harmless where an agent has
its own shell, and a real gain for tool-calling clients that have no code tool, once they list `code_interpreter`.

## What was run

- **Build.** Recipe `c3cd71b`, kit `539b913`, engine tree `8c8d2caf`, one binary (sha256 `2d45251b...`) on both DGX
  Sparks, served with `recipe serve spark` on the host: drafter and vision on, 2 chats at 131,072 tokens.
- **Arms.** A is `spark` with `TF_INKLING2_COMPUTE_LANE=0`. B is `spark` as it ships (lane on with its four
  fixes), and a relay adds `{"type": "code_interpreter"}` to each request, because OpenCode cannot.
- **Drivers.** OpenCode 2.2.7 headless in a container with no network, and a plain function-calling loop.
- **Tasks.** First stage, 60: seeded bugs in four public repositories (14), small features with hidden tests (8),
  questions over CSV files (10), exact word problems (12), multi-step tool chains (8), lookups then arithmetic by
  function calling (8). Second stage, 24: function calling over a ledger, bulk arithmetic, no code tool. Every
  task is graded by a script that never sees the arm; no judgement was needed, so nothing was graded blind.
- **Design.** Each task runs in both arms on the same machine, two replicates with different seeds, arms in ABBA
  order mirrored between the machines, one task at a time. Seeds and sampling are the same in both arms.
- **Cuts.** A run has a 45-minute cap. A run that reaches it is listed below and its pair is left out of every
  comparison; it is not scored as a failure.

## Preflight

| Check | Result |
| --- | --- |
| The recipe's hashes gate, each Spark, each arm | 12/12 equal, four times |
| The two Sparks agree | all 10 seeded probes return equal token hashes on both, arm by arm |
| The lane as OpenCode meets it | the 4 probes without `code_interpreter` hash equal in A and B on both |
| Binary, grammar library, checkpoint, sandbox image layers | equal on both |

## First stage: 60 agentic tasks

`s1` and `s2` are the two Sparks. Intervals are 95%: Wilson for a pass rate, bootstrap over tasks for a difference.

| | pairs | A, lane off | B, lane on | B - A, points (95%) | B wins / A wins | McNemar p |
| --- | --- | --- | --- | --- | --- | --- |
| all | 116 | 115/116 (99.1%; 95.3, 99.8) | 116/116 (100.0%; 96.8, 100.0) | +0.9 (+0.0, +2.6) | 1 / 0 | 1.000 |
| repo | 24 | 24/24 (100.0%; 86.2, 100.0) | 24/24 (100.0%; 86.2, 100.0) | +0.0 (+0.0, +0.0) | 0 / 0 | 1.000 |
| control | 16 | 16/16 (100.0%; 80.6, 100.0) | 16/16 (100.0%; 80.6, 100.0) | +0.0 (+0.0, +0.0) | 0 / 0 | 1.000 |
| csv | 20 | 20/20 (100.0%; 83.9, 100.0) | 20/20 (100.0%; 83.9, 100.0) | +0.0 (+0.0, +0.0) | 0 / 0 | 1.000 |
| math | 24 | 24/24 (100.0%; 86.2, 100.0) | 24/24 (100.0%; 86.2, 100.0) | +0.0 (+0.0, +0.0) | 0 / 0 | 1.000 |
| chain | 16 | 15/16 (93.8%; 71.7, 98.9) | 16/16 (100.0%; 80.6, 100.0) | +6.2 (+0.0, +18.8) | 1 / 0 | 1.000 |
| fc | 16 | 16/16 (100.0%; 80.6, 100.0) | 16/16 (100.0%; 80.6, 100.0) | +0.0 (+0.0, +0.0) | 0 / 0 | 1.000 |
| replicate 1 | 58 | 57/58 (98.3%; 90.9, 99.7) | 58/58 (100.0%; 93.8, 100.0) | +1.7 (+0.0, +5.2) | 1 / 0 | 1.000 |
| replicate 2 | 58 | 58/58 (100.0%; 93.8, 100.0) | 58/58 (100.0%; 93.8, 100.0) | +0.0 (+0.0, +0.0) | 0 / 0 | 1.000 |
| ran on s1 | 42 | 41/42 (97.6%; 87.7, 99.6) | 42/42 (100.0%; 91.6, 100.0) | +3.6 (+0.0, +10.7) | 1 / 0 | 1.000 |
| ran on s2 | 74 | 74/74 (100.0%; 95.1, 100.0) | 74/74 (100.0%; 95.1, 100.0) | +0.0 (+0.0, +0.0) | 0 / 0 | 1.000 |

| per run | A median | B median | median of B - A (95%) | A total | B total |
| --- | --- | --- | --- | --- | --- |
| wall_s | 77 | 83 | +6 (-0, +12) | 16,378 | 18,468 |
| requests | 5 | 6 | +0 (+0, +0) | 779 | 821 |
| prompt_tokens | 39,974 | 45,438 | +800 (+508, +3,883) | 7,012,954 | 7,899,221 |
| completion_tokens | 1,599 | 1,548 | +84 (-10, +250) | 244,004 | 250,057 |

| lane in B | runs | runs with a call | calls | passed with a call | passed without | outcomes |
| --- | --- | --- | --- | --- | --- | --- |
| repo | 26 | 0 | 0 | 0/0 | 25/26 | - |
| control | 16 | 0 | 0 | 0/0 | 16/16 | - |
| csv | 20 | 1 | 1 | 1/1 | 19/19 | no_file 1 |
| math | 24 | 16 | 26 | 16/16 | 8/8 | ok 25, missing_module 1 |
| chain | 16 | 0 | 0 | 0/0 | 16/16 | - |
| fc | 16 | 15 | 16 | 15/15 | 1/1 | ok 16 |

cut runs: 4; rows left out of the pairs: 4

| cut run | arm | replicate | ran on | requests | prompt tokens | check at the cut |
| --- | --- | --- | --- | --- | --- | --- |
| repo-04 | A | 1 | s1 | 23 | 666,140 | passed |
| repo-04 | B | 1 | s1 | 20 | 552,281 | passed |
| repo-08 | A | 1 | s1 | 44 | 852,207 | failed |
| repo-08 | B | 1 | s1 | 28 | 733,518 | failed |

Reading it:

- **Pass rate.** One discordant pair in 116: `chain-01` failed once with the lane off (a count of 31 against 29)
  and passed in the other three runs. Nothing here separates the arms.
- **Who called the lane.** In arm B every request offered it (869 requests). `repo`, `control` and `chain` runs
  never called it; the agent used its shell (660 shell calls in B, 651 in A). `math` runs called it in 16 of 24,
  `fc` runs in 15 of 16, one `csv` run once. All 43 calls together took 3.2 s of sandbox time.
- **Time.** Overall the difference is 6 s a run with an interval that touches zero. By category (exploratory) the
  only interval clear of zero is `repo`, a median 81 s longer with the lane offered (12 to 125), in runs that never
  called it: the sessions ran more turns and read more prompt (3.94M prompt tokens against 3.46M). With 12 tasks
  this may be the extra tool changing the path a session takes rather than a steady cost; `fc` and `chain` lean
  the other way. It is the one place to look again before calling the lane free for a lane-aware coding agent.
- **Cut runs.** `repo-08` and `repo-04` reached 45 minutes in both arms of replicate 1. They are long sessions,
  not stalls: 20 to 44 requests each, about a minute a request. Their two pairs are out of the comparison, and
  their state at the cut is shown only for the record.

## Second stage: function calling with bulk arithmetic

| | pairs | A, lane off | B, lane on | B - A, points (95%) | B wins / A wins | McNemar p |
| --- | --- | --- | --- | --- | --- | --- |
| all | 48 | 41/48 (85.4%; 72.8, 92.8) | 48/48 (100.0%; 92.6, 100.0) | +14.6 (+2.1, +29.2) | 7 / 0 | 0.016 |
| fch | 48 | 41/48 (85.4%; 72.8, 92.8) | 48/48 (100.0%; 92.6, 100.0) | +14.6 (+2.1, +29.2) | 7 / 0 | 0.016 |
| replicate 1 | 24 | 21/24 (87.5%; 69.0, 95.7) | 24/24 (100.0%; 86.2, 100.0) | +12.5 (+0.0, +25.0) | 3 / 0 | 0.250 |
| replicate 2 | 24 | 20/24 (83.3%; 64.1, 93.3) | 24/24 (100.0%; 86.2, 100.0) | +16.7 (+4.2, +33.3) | 4 / 0 | 0.125 |
| ran on s2 | 48 | 41/48 (85.4%; 72.8, 92.8) | 48/48 (100.0%; 92.6, 100.0) | +14.6 (+2.1, +29.2) | 7 / 0 | 0.016 |

| per run | A median | B median | median of B - A (95%) | A total | B total |
| --- | --- | --- | --- | --- | --- |
| wall_s | 116 | 56 | -59 (-101, -42) | 9,938 | 2,801 |
| requests | 2 | 2 | +0 (+0, +0) | 96 | 96 |
| prompt_tokens | 3,546 | 3,800 | +254 (+254, +254) | 142,337 | 154,464 |
| completion_tokens | 4,107 | 1,512 | -2,214 (-3,457, -1,689) | 336,410 | 84,451 |

| lane in B | runs | runs with a call | calls | passed with a call | passed without | outcomes |
| --- | --- | --- | --- | --- | --- | --- |
| fch | 48 | 48 | 68 | 48/48 | 0/0 | ok 67, error 1 |

cut runs: 0; rows left out of the pairs: 0

Reading it:

- **Pass rate.** Seven discordant pairs, all in the lane's favour; the interval over tasks excludes zero. Four
  tasks carry it: the two standard deviations (lane off 0 of 4, each reply ending at the token budget after about
  16 minutes) and the two tiered commissions (lane off 1 of 4, wrong by 1 to 35 cents). The other 20 tasks passed
  in both arms every time, sums of 45 products included.
- **Time and tokens.** With the lane a run wrote a third of the tokens (84,451 against 336,410 in all) and took
  half the time. That holds on the tasks both arms pass: the model can do this arithmetic by hand, slowly.
- **Lane use.** All 48 lane-on runs called it: 68 calls, 67 clean, one error the model corrected, 2.0 s of sandbox
  time in total.
- **Where it ran.** All of this stage ran on one Spark (see below), each task's two arms together.

## What moved from the plan

Each is an amendment in the plan with its reason.

- The recipe moved to `c3cd71b` while the first runs were under way. Both arms were restarted on it; 36 runs and a
  preflight made on the earlier tree are set aside and are not in any number here.
- One task at a time instead of two: two sessions on one server slowed each other.
- The second stage was added after one Spark's half of the first stage came back 60 of 60 in both arms. It was
  planned and committed before any of its runs and is reported apart from the first stage.
- Spark 1 shares its GPU with another job and stood behind that job's lock for hours. At the owner's request the
  rest of its work was shared: replicate 2 of its block 1 and its half of the second stage ran on Spark 2, and
  replicate 2 of its block 2 ran on Spark 1 when the lock freed. A task's two arms always ran on the same machine,
  and the preflight had held the two machines to equal token hashes.
- `repo-08` and `repo-04` reached the cap in both arms of replicate 1 and were not run again in replicate 2.

## Other things seen

- **The lane's Python is the host's.** On a stock DGX Spark that is Python 3.12 with the standard library only.
  One `math` run asked for `sympy`, got `ModuleNotFoundError`, and went on to pass without it. Q2 served from an
  image that had numpy and sympy; a host install does not.
- **The lane has no files.** One `csv` run tried to open a workspace file from the lane, got `FileNotFoundError`,
  and used its shell instead. The pilot saw the same in `csv` and `chain`.
- **Long OpenCode sessions are slow for a reason outside the lane.** The four cut runs sent 20 to 44 requests and
  550,000 to 850,000 prompt tokens each: about a minute a request, in both arms. In the pilot's captures an
  OpenCode session reused the prompt cache for its first prompt only and read the rest again on each turn, while
  the function-calling loop resumed from where it was. This is worth its own look; it bounds how long an OpenCode
  session can usefully run on this profile far more than the lane does.

## Limits

- The first stage is near its ceiling: the model passes these tasks without help. It bounds harm, not benefit.
- The second stage was written after seeing that, to be the lane's best case. Its effect is not an estimate for
  agentic work in general.
- Arm B measures a client that lists `code_interpreter` on every request. OpenCode does not, so B in the OpenCode
  categories is the lane as OpenCode would meet it if it asked, not as it does today.
- One model, one profile, one OpenCode version, two replicates. Categories hold 8 to 14 tasks, so the per-category
  rows are a description, not a test.

## Receipts

| File | Holds |
| --- | --- |
| `receipts/preflight.json` | the hashes gate in each arm on each Spark, each boot's facts, the probes and their verdict |
| `receipts/segments.json`, `receipts/hard/segments.json` | each segment: its arm, tasks, times, binary, kit, recipe, image and serve command |
| `receipts/rows.jsonl`, `receipts/hard/rows.jsonl` | one row a run: grade, times, tokens, tool calls, lane calls and outcomes |
| `receipts/result.json`, `receipts/hard/result.json` | every number in this report |
| `receipts/tables.md`, `receipts/hard/tables.md` | the tables above, as written by `receipts.py` |

The raw request and reply captures and the agents' workspaces stay on the machines for regrading.
`python3 receipts.py RUN_FOLDER... --out receipts` rebuilds the receipts from them, and
`python3 report.py receipts/rows.jsonl` the tables from the rows (`AL_SET=hard` for the second stage's).
