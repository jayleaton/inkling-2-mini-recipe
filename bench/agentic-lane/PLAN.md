# Does the compute lane help in real agentic work? The plan

Written before any graded run. Changes made after the pilot are listed under [Amendments](#amendments), each with
its reason, and none is made after a graded row exists.

## Question

Q2 measured the lane on 120 single-turn reasoning questions (`receipts/q2-spark-lane-fixes.json`): lane off 113,
lane on 110, lane with its fixes 114, no difference significant. This test asks the next question: with an agent
driving Inkling 2 Mini through many turns and its own tools, does the lane change what gets finished, and what does
it cost in time and tokens?

## What the lane is to a client

Read from the pinned tree (`zig/src/server/compute_turns.zig`), and checked in the preflight below:

- `TF_INKLING2_COMPUTE_LANE=1` opens the sandbox pool. A request gets the built-in `python` tool only when its
  `tools` list holds `{"type": "code_interpreter"}`. A request that does not list it is rendered as with the lane
  off.
- OpenCode sends its own function tools and never lists `code_interpreter`. So as shipped, the lane cannot arm in an
  OpenCode session. The preflight proves this with token hashes rather than taking it from the source.
- The lane's Python has no files and no network, and is the host's `/usr/bin/python3`: on a stock DGX Spark that is
  Python 3.12 with the standard library only (no numpy, no sympy). Q2 served inside an image that had both. This test
  serves as the recipe says, on the host, so the lane has the standard library. Calls that fail on a missing module
  are counted as their own outcome.

## Arms

Both arms are `recipe serve spark ENGINE MODEL` from the recipe at `main`, with the kit at `[kit] rev`, on the engine
tree `[engine.cuda] tree` pins: one binary, drafter and vision on, 2 chats at 131,072 tokens. `spark` ships the lane
with its four fixes on (`_BLAS_THREADS=1`, `_CALL_ERRORS=1`, `_STATE=1`, `_MAX_CALLS=16`). The kit lets a variable
already in the environment keep its value, and that is the only way the arms differ:

| Arm | Environment of `recipe serve spark` | Client |
| --- | --- | --- |
| A, lane off | `TF_INKLING2_COMPUTE_LANE=0` (the fix switches do nothing with the lane off) | requests go out as the driver wrote them |
| B, lane on | none: the profile as it ships | each chat request also lists `{"type": "code_interpreter"}` |

The opt-in is added by the relay every request passes through in both arms (`relay.py`), because OpenCode cannot add
it. So B measures the lane as a lane-aware client would use it, and the preflight's third check measures it as
OpenCode uses it today. Seeds and sampling are the same in both arms: the relay sets `seed` from the task, the
replicate and the request's position in its run, and leaves every sampling field as the driver sent it, so the
server's profile defaults (temperature 1.0, top-p 1.0, top-k 0) apply wherever the driver sets none.

## Preflight: before the split

| Check | Passes when |
| --- | --- |
| P1, the recipe's hashes | `recipe gate spark --only hashes` is green on each Spark in each arm |
| P2, the two Sparks agree | 6 seeded probes (2 plain chats, 2 with function tools, 2 that list `code_interpreter`, arm B only) return equal `token_sha256` on both Sparks, arm by arm |
| P3, the lane as OpenCode meets it | the 4 probes without `code_interpreter` return equal `token_sha256` in A and B |

P1 or P2 failing stops the run: the tasks are not split across machines that disagree. P3 is a finding either way.
The engine binary's sha256, the checkpoint's `config/weights.sha256` and the sandbox image id are also held equal on
both.

## Drivers

- **OpenCode 2.2.7** (`opencode run --standalone --auto --format json`), one session a task, in a container of the
  sandbox image with no network: the only way out is a unix socket to the relay. The agent sees its workspace and
  nothing of the harness. The image holds Python 3.12 with pytest, numpy and pandas, git and ripgrep, and the pinned
  public repositories.
- **A function-calling loop** (`fc_driver.py`) for the `fc` tasks: a plain OpenAI-style tool loop over a synthetic
  store's lookup functions, with no code tool of its own. It is the agent shape where in-reply compute has no client
  substitute.

## Tasks

60 tasks, each pass or fail by a script that never sees the arm. All are synthetic or built from public
repositories; nothing private is used.

| Category | n | Driver | Task | Decided by |
| --- | --- | --- | --- | --- |
| `repo` | 14 | OpenCode | a seeded bug in a small public repository at a pinned commit, described as an issue | the repository's own tests for the module, restored from the pin before grading |
| `control` | 8 | OpenCode | a small feature in a scaffold project; no computation needed | hidden tests |
| `csv` | 10 | OpenCode | a question over generated CSV files | the value in `answer.json` against a reference computed from the same data |
| `math` | 12 | OpenCode | a word problem that needs exact computation | the value in `answer.txt` |
| `chain` | 8 | OpenCode | several tools in sequence, each output feeding the next (logs, archives, git history, sqlite, config chains) | the final artifact |
| `fc` | 8 | function-calling loop | 4 to 15 lookups, then arithmetic over what they returned | the reply's `ANSWER:` line |

`control` and `repo` are where the lane has nothing to compute: they show whether offering it costs anything. `math`,
`csv` and `fc` are where it could help; in `csv` the data is in files the lane cannot read.

Every task is validated before the run: its reference solution passes its check, and its untouched workspace fails it.

## Split and order

- Tasks are ordered by sha256 of `agentic-lane:ID` inside each category and dealt in turn to Spark 1 block 1, Spark 2
  block 1, Spark 1 block 2, Spark 2 block 2 (`tasks.split`). Each Spark takes 30 tasks with half of every category,
  in a block of 16 and a block of 14.
- A segment is one arm on one block: a fresh server, the block's tasks one at a time (amendment 1), then the server
  stops. Orders, ABBA on each machine and mirrored between them:

| | block 1 | block 1 | block 2 | block 2 |
| --- | --- | --- | --- | --- |
| Spark 1 | A | B | B | A |
| Spark 2 | B | A | A | B |

- Replicates: replicate 1 uses seed base 101. Replicate 2 (seed base 202, every order reversed) runs only if the
  pilot's mean task time is 6 minutes or less, a rule that reads no outcome.
- One Spark is shared with another job: there each segment runs under that job's GPU lock and releases it between
  segments.

## Cuts

No wall-clock cutoff decides a grade. A run has a cap of 45 minutes, set generously above the pilot's times (see
Amendments if the pilot moves it). A run that reaches the cap is recorded as `cut`, is reported in its own table, and
its pair is left out of every pass-rate comparison rather than scored as a failure. A reply that ends at the
server's `max_tokens` (32,768) is the model's own budget, not a wall-clock cut: the run goes on and is graded.

## Measures

Per run, from the relay's capture of every request and reply and from the driver's event stream:

- pass or fail, and whether the run was cut
- wall time; requests; prompt and completion tokens (the server's `usage`)
- lane calls and their outcomes: ran clean, error by kind (missing module, `NameError`, a file it cannot reach,
  other), timeout, refused at the cap, broken JSON
- the driver's tool calls by tool

## Analysis

- Pass rate per arm with a Wilson 95% interval, per category and overall.
- B minus A on paired tasks: the difference with a 95% interval (bootstrap over tasks, 10,000 resamples, fixed seed)
  and the exact McNemar test. With two replicates a task's value is its mean over replicates for the interval, and
  McNemar is reported on the replicate pairs as a secondary reading.
- The overall comparison is the primary one. The six per-category comparisons are exploratory and read with that in
  mind (a category has 8 to 14 tasks).
- Wall time, tokens and requests: the median of the paired differences with a bootstrap interval.
- Verdict rule: "helps" or "hurts" needs the overall interval to exclude zero; a category is named as where it helps
  only if its own interval excludes zero. Otherwise the report gives the interval as the size of effect the test
  could and could not have seen.

Grading is by script throughout, so no judgement is needed and no blind review is planned. If a check turns out to
need a human reading, the rows are graded with the arm hidden and the report says which.

## What is kept

`receipts/` in this folder holds the preflight, each segment's boot facts and the per-run rows (grades, times,
tokens, call outcomes) with no path or address. Raw request and reply captures stay on the machines for regrading.

## Amendments

Made after the pilot (six tasks, `math-01`, `csv-01`, `control-01`, `fc-01`, `chain-02`, `math-12`, once in each arm on
one Spark; all twelve runs passed) and before any graded run. The pilot's rows are not part of the result.

1. **One task at a time, not two.** With two sessions on one server, a long prompt pass in one stream stalled the
   other's decode (0.4 to 1.3 tokens a second against about 28 alone), so a run's wall time measured its neighbour.
   A segment now runs its tasks one after another (`--workers 1`). The server is still the profile's, `--parallel 2`.
2. **Replicate 2 runs.** The pilot's mean task time was 5.2 minutes (2 to 21), under the rule's 6. Replicate 1 is
   run and reported first on both Sparks, then replicate 2.
3. **The cap stays at 45 minutes**, twice the pilot's longest run, which was itself slowed by its neighbour.
4. **One more lane outcome.** In the pilot the model tried to open workspace files from the lane, which has none.
   Those calls are counted as "a file it cannot reach" rather than under "other".
5. **The image is held equal by its layers.** The two machines report different local ids for the same image, so
   the receipt holds the sha256 of the layer list, which is equal, with OpenCode's and the repositories' hashes.
6. **Split wording.** The blocks are 16 and 14 tasks, as `tasks.split` deals them, not 15 and 15.
7. **The recipe moved under the run.** `main` went from `e5ac6cf` (tree `b5138495`, the fixes as experiments that
   arm B set in its environment) to `c3cd71b` (tree `8c8d2caf`, `spark` ships the fixes, the stateless note is gone).
   Both arms now run `c3cd71b`: B is the profile as it ships, A sets only `TF_INKLING2_COMPUTE_LANE=0`. The 36 runs
   one Spark had finished on the earlier tree are set aside unread and are not part of the result; the preflight
   and every graded run start again on the new binary.
8. **Spark 1's second replicate moves to Spark 2.** Spark 1 finished replicate 1 (both arms of both blocks), then
   stood behind the other job's hold on the GPU lock for hours. At the owner's request its replicate 2, and its
   half of the second stage, run on Spark 2 instead (`--tasks-of s1`), in the order planned for Spark 1 and with
   both arms of a task on the same machine, so a task's pair never spans machines. Spark 1 still takes a block if
   its lock frees before Spark 2 reaches that block; a block is claimed whole by one machine. The preflight held
   the two machines to equal token hashes, and each row records where it ran.
9. **Two tasks are not repeated.** `repo-08` and `repo-04` reached the 45-minute cap in both arms of replicate 1
   (four cut runs, three hours). Their replicate-2 runs are left out to finish the test: a rule that reads only
   whether a run was cut, not whether it passed. Their replicate-1 runs stay in the table of cut runs.

## Second stage: function calling with bulk arithmetic

Added after the first stage had finished on one Spark and before any second-stage run. That Spark's half came back
60 of 60 in both arms, so the first stage can show the lane costing something but has no room to show it helping.
The second stage asks a narrower question, chosen for where Q2 saw the lane help: when the client has no code tool
of its own and the answer needs arithmetic over many rows, does the lane change the pass rate?

- **Tasks.** 24 questions (`tasks/fch.py`, `AL_SET=hard`) over a synthetic store's sales and stock ledgers. A lookup
  returns 34 to 45 rows; the answer is an integer computed over all of them (sums of products, median, standard
  deviation, tiered commission, running minimum, weekdays, gaps between dates, compounding with rounding, an
  amortisation). Twelve question shapes, each asked twice on different data. Graded by the reply's `ANSWER:` line.
- **Driver.** The same function-calling loop as `fc`, three lookup functions, no code tool.
- **Everything else as in the first stage:** the same build and arms, the same relay and seeds rule, the same split
  (12 tasks a Spark, blocks of 6), orders, two replicates, cap, measures and analysis. The preflight is not repeated:
  the binary, kit, recipe and image are the ones it passed on, and each segment records them again.
- **How to read it.** These tasks were written to be the lane's best case, after seeing the first stage. A difference
  here says what the lane does when it is the only way to compute; it is not an estimate for agentic work in
  general, and the report keeps the two stages apart. The task set is not tuned after its first run.
