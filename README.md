# Inkling 2 Mini on TensorFold

Serves [Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini) through TensorFold's OpenAI-compatible
server on one Apple Silicon Mac or one DGX Spark. The recipe is [`recipe.toml`](recipe.toml) plus the model's own
files; the TensorFold recipe kit at the revision `[kit] rev` names fetches, patches, builds, serves, gates, benches and
soaks it. The published tree carries that kit release in [`kit/`](kit): `kit/recipe` checks it against
`kit/SHA256SUMS`, unpacks it into `kit/.release/` and runs it, so nothing else needs cloning.

| Profile | Hardware | Engine | Serves |
| --- | --- | --- | --- |
| `mac` | `apple-silicon`, 64 GB or more | upstream main + `patches/metal` | 2 chats × 131,072 tokens, the DFlash 2 drafter, images |
| `spark` | `gb10x1` | upstream main + `patches/cuda` | 2 chats × 131,072 tokens, kept states on the NVMe, DSpark, images, the compute lane and its fixes, armed by the engine for every thinking chat |
| `spark-plain` | `gb10x1` | as `spark` | `spark` without its drafter, the base `recipe bench spark-plain spark` measures DSpark against |

## Run

```sh
tensorfold pull thinkingmachines/Inkling-2-Mini     # then check it against config/weights.sha256
tensorfold pull incoai/Inkling-2-Mini-DFlash2       # the Mac's drafter; check it against config/drafter.sha256
kit/recipe prepare --engine metal engine            # or --engine cuda on the Spark
kit/recipe serve mac engine MODEL                   # or spark
kit/recipe gate mac                                 # against the running server
```

`kit/recipe soak spark engine MODEL` runs the 30-minute soak. Every command and flag is in the kit's README
(`kit/.release/*/README.md` once `kit/recipe` has run).

## Patches

Each series is `git format-patch` output on the pinned upstream commit, our own work, credited in
[CREDITS.md](CREDITS.md).

| Series | Patch | What |
| --- | --- | --- |
| `metal` | 0001 | with a drafter, the window fit prices a token at a token's bytes (after TensorFold #4622) |
| | 0002 | the native Metal DFlash 2 drafter (after TensorFold #4917) |
| `cuda` | 0001 | Mini's kept states on disk (`--prompt-cache-disk`) |
| | 0002 | structured output and required or named tool calls: main advertises them on CUDA but refused every masked row |
| | 0003-0006 | the compute lane: `code_interpreter` calls run in a Landlock and seccomp sandbox inside the reply (`TF_INKLING2_COMPUTE_LANE`, on in `spark`) |
| | 0007 | a call to an undeclared function goes out as a call, as vLLM returns it |
| | 0008-0009 | the in-model runner and S3 (`TF_INKLING2_RUNNER`, opt-in) |
| | 0010-0016 | DSpark: the checkpoint's `mtp.safetensors` drafts for Mini on CUDA, batched across streams (after TensorFold #4858 and #5197) |
| | 0017-0024 | the CUDA vision tower sized and normed from the config, on the core ViT kernels (from TensorFold #5059) |
| | 0025-0026 | images on Mini's one-GPU CUDA engine under `--vision` |
| | 0027 | lane jobs start numpy's BLAS with one thread, so it fits the sandbox's 1 GiB (`TF_INKLING2_COMPUTE_LANE_BLAS_THREADS`, on in `spark`) |
| | 0028 | a lane call whose JSON is broken gets a tool error instead of ending the reply (`TF_INKLING2_COMPUTE_LANE_CALL_ERRORS`, on in `spark`) |
| | 0029 | a lane call sees what the reply's earlier clean calls defined (`TF_INKLING2_COMPUTE_LANE_STATE`, on in `spark`) |
| | 0030 | the lane's call cap, 8 by default, as `TF_INKLING2_COMPUTE_LANE_MAX_CALLS` (16 in `spark`) |
| | 0031 | the engine arms the lane for every thinking chat, whether or not the client lists `code_interpreter` (`TF_INKLING2_COMPUTE_LANE_DEFAULT`, on in `spark`) |
| | 0032 | the built-in tool declared in one line (`TF_INKLING2_COMPUTE_LANE_SHORT_TOOL`, on in `spark`) |

## Receipts

[`receipts/`](receipts) holds the kit's receipts from real runs: `mac` on an M5 Ultra, `spark` on one DGX Spark.

| Receipt | Run | Result |
| --- | --- | --- |
| `gate-mac.json` | `recipe gate mac` | conformance 5/5, hashes 12/12, nondeterminism, canary 3/3, tools 2/2 |
| `gate-mac-hashes.json` | hashes and nondeterminism, after the chat prompt's thinking flag was dropped | 12/12 |
| `soak-mac.json` | `recipe soak mac`, 30 minutes | stable, 223 requests, 0 failed |
| `gate-spark.json` | `recipe gate spark` | hashes, nondeterminism, canary, tools pass; conformance's `drafted` and `concurrent` are equal on every reply (10/10, 76/76) but unproven without a drafter |
| `gate-spark-hashes.json` | hashes and nondeterminism, after the chat flag change | 12/12 |
| `bench-spark-lane.json` | `recipe bench spark spark-lane --control spark` on the DSpark and vision tree, before the lane went on | no difference, equal tokens (33.5 tok/s code and 32.5 chat at 1 stream, 63.2 and 55.5 at 2) |
| `gate-spark-plain.json` | hashes and nondeterminism on the DSpark tree, without the drafter | 12/12, equal to `spark` on PR #1's tree |
| `gate-spark-dspark.json` | `recipe gate spark` with DSpark | conformance 5/5 (plants 5/5 red), hashes 12/12, nondeterminism, canary 3/3, tools 2/2 |
| `bench-spark-dspark.json` | `recipe bench spark-plain spark --control spark-plain` | better: code +39.2%, chat +32.7% at 1 stream; +45.3%, +24.7% at 2; equal tokens |
| `vision-spark.json` | two image prompts with known answers, drafted and plain | 2/2 right, drafted == plain |
| `gate-spark-vision.json` | `recipe gate spark` with DSpark and images | conformance 5/5 (plants 5/5 red), hashes 12/12 (text unchanged), nondeterminism, canary 3/3, tools 2/2 |
| `gate-spark-lane.json` | `recipe gate spark` with the compute lane on (the server's environment held `TF_INKLING2_COMPUTE_LANE=1`) | conformance 5/5 (plants 5/5 red), hashes 12/12 (unchanged), nondeterminism, canary 3/3, tools 2/2 |
| `gate-spark-lane-fixes.json` | `recipe gate spark` with the lane's fixes on (tree `8c8d2caf`) | conformance 5/5 (plants 5/5 red), hashes 12/12 (unchanged), nondeterminism, canary 3/3, tools 2/2 |
| `soak-spark.json` | `recipe soak spark` with the lane and its fixes on, 30 minutes | stable, 6 probes, 123 requests, 0 failed |
| `parity-spark-lane-fixes.json` | 16 Q2 prompts (6 without tools) on tree `b5138495` (0027-0031, with the note since dropped), every switch off and each on alone, against the tree without them | off: 16/16 and 6/6 equal; on: blas, errors, calls16 16/16 equal, state 11/16 (the 5 whose calls hit a `NameError`), note 0/16 (it changes the prompt); the 4 LS prompts equal on two GB10s |
| `q2-spark-lane-fixes.json` | Q2's 120 reasoning-heavy questions, no deadline: P (no lane), L (lane), LN (fixes + note), LS (fixes + state) | P 113, L 110, LN 114, LS 114; LS - L +3.3 pts (95% +0.0, +7.5), p 0.219; `NameError` calls 61 → 5 with state, numpy import failures 20 → 0, calls refused at the cap 21 → 10 |
| `gate-spark-0031.json` | `recipe gate spark` on tree `bdc70ac4` (0001-0031), the engine arming off | conformance 5/5 (plants 5/5 red), hashes 12/12 (unchanged), nondeterminism, canary 3/3, tools 2/2 |
| `gate-spark-armed.json` | the same with `TF_INKLING2_COMPUTE_LANE_DEFAULT=1` in the server's environment | conformance 5/5 (plants 5/5 red), hashes 12/12, nondeterminism, canary 3/3, tools 2/2 |
| `soak-spark-armed.json` | `recipe soak spark` with the engine arming on, 30 minutes | stable, 7 probes, 173 requests, 0 failed |
| `gate-spark-short.json` | `recipe gate spark` on tree `15e0e007` (0001-0032), the lane armed by the engine with the one-line tool | conformance 5/5 (plants 5/5 red), hashes 12/12 (unchanged), nondeterminism, canary 3/3, tools 2/2 |
| `soak-spark-short.json` | `recipe soak spark` on that tree, 30 minutes | stable, 6 probes, 126 requests, 0 failed |

`gate-mac.json` and `soak-mac.json` ran on kit `8560073`; its `kit/` and `testkit/` are identical to `539b913`'s.

## Known gaps

- On CUDA a picture over `--vision-image-tokens` (default 4096) is refused, where Metal resizes it.
- `spark` keeps states in `.recipe/sessions` under the directory `recipe serve` runs from; run it from a checkout on
  the NVMe.
- The tool-full runner needs its circuit and graph bank files by path, which a manifest cannot name yet; it is not an
  arm.

## Switches

`spark` sets seven product switches, under the kit's switch policy (`docs/switch-policy.md` in the kit: a product switch
names its reason, its doc, the hardware it applies to and its receipt):

| Switch | Set by | What | Hardware | Receipt |
| --- | --- | --- | --- | --- |
| `TF_INKLING2_COMPUTE_LANE=1` | `spark` (and `spark-plain`, which inherits it) | `code_interpreter` calls run in a Landlock and seccomp sandbox inside the reply (`patches/cuda` 0003-0006) | `gb10x1` | `bench-spark-lane.json` |
| `TF_INKLING2_COMPUTE_LANE_BLAS_THREADS=1` | `spark`, `spark-plain` | a lane job's numpy starts its BLAS with one thread, so the import fits the sandbox's 1 GiB (0027) | `gb10x1` | `q2-spark-lane-fixes.json` |
| `TF_INKLING2_COMPUTE_LANE_CALL_ERRORS=1` | `spark`, `spark-plain` | a lane call whose JSON is broken gets a tool error, where the reply ended (0028) | `gb10x1` | `q2-spark-lane-fixes.json` |
| `TF_INKLING2_COMPUTE_LANE_STATE=1` | `spark`, `spark-plain` | a lane call sees what the reply's earlier clean calls defined (0029) | `gb10x1` | `q2-spark-lane-fixes.json` |
| `TF_INKLING2_COMPUTE_LANE_MAX_CALLS=16` | `spark`, `spark-plain` | 16 lane calls a reply, not 8 (0030) | `gb10x1` | `q2-spark-lane-fixes.json` |
| `TF_INKLING2_COMPUTE_LANE_DEFAULT=1` | `spark`, `spark-plain` | the engine arms the lane for every thinking chat, whether or not the client lists `code_interpreter` (0031) | `gb10x1` | `bench/agentic-lane/receipts/short/result.json` |
| `TF_INKLING2_COMPUTE_LANE_SHORT_TOOL=1` | `spark`, `spark-plain` | the built-in tool declared in one line: 80 prompt tokens a request, not 127 (0032) | `gb10x1` | `bench/agentic-lane/receipts/short/result.json` |

It began as an experiment that only a bench arm set; its ABBA against `spark` on the shipped tree, with DSpark and
images (tree `f10722db`), found no difference on any cell (+0.1% to -0.1%) with equal tokens, so `spark` ships it and the arm is gone.

The four fixes began as experiments, one arm each. Every switch off, the tree's tokens equalled the tree's without
them (`parity-spark-lane-fixes.json`); on Q2's 120 reasoning-heavy questions with no deadline, the lane with them
answered 114 against 110 without (`q2-spark-lane-fixes.json`), so `spark` ships them and the arms are gone. A fifth,
a note in the tool's description that calls keep nothing, lost to kept state (`NameError` calls 85 against 5) and is
deleted.

In agentic work ([`bench/agentic-lane`](bench/agentic-lane/REPORT.md)): OpenCode never lists `code_interpreter`, so
the lane does not arm there. With a client that lists it, 60 agentic tasks came out the same with the lane and
without (116 of 116 pairs against 115). On 24 function-calling tasks with no code tool and arithmetic over dozens
of rows, the lane passed 48 of 48 against 41 and took half the time.

With `TF_INKLING2_COMPUTE_LANE_DEFAULT=1` (0031) the engine offers the built-in tool to every thinking chat that has
room for a call (max_tokens 1024 or more, no stop strings, logprobs or structured output), after the client's own
tools, and its calls never reach the client. A client that lists `code_interpreter` itself gets the same single
declaration, so a call with no token room left ends the reply at `length` rather than going out as a `python` call.
A client's own function named `python` keeps the name and no built-in is offered. A request opts out with
`"tensorfold": {"compute_default": false}`, a server with `--no-compute-default`. `TF_INKLING2_COMPUTE_LANE_SHORT_TOOL=1`
(0032) declares the tool as "Run Python for exact computation; print() the result." with a bare `code` parameter.

Both began as experiments. With stock OpenCode, which lists no code tool, against the lane off
([`bench/agentic-lane/ARMED.md`](bench/agentic-lane/ARMED.md), [`SHORT.md`](bench/agentic-lane/SHORT.md)): agentic
tasks came out the same (118 of 118 and 46 of 46 pairs in both arms), the 24 bulk-arithmetic tasks 48 of 48 against
41 in less than half the time, and no lane call reached the client. Coding sessions ran a median 74 s longer with the
full description and 45 s with the one line (95% -27, +119), so `spark` ships both and the arms are gone.

## License

Apache-2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)). The patches modify TensorFold's source, which keeps its own licenses.
