# Inkling 2 Mini on TensorFold

> **Built on [Mia's AI Lab's Inkling 2 Mini DGX Spark recipe](https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold)
> (v3.5, Apache-2.0).** The Spark engine is her recipe, taken whole: her 50 patches on **Jürgen Schmied**'s Inkling 2
> Mini CUDA engine ([TensorFold #4441](https://github.com/ashhart/TensorFold/pull/4441)), drafting with **Inco AI**'s
> [DFlash 2 drafter](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2), serving **Thinking Machines Lab**'s
> [Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini). Her speeds are hers. What this recipe adds
> on the Spark is the **Compute Lane**. Everyone whose work this is, including everyone Mia's recipe credits, is in
> [CREDITS.md](CREDITS.md).

Serve Inkling 2 Mini through TensorFold's OpenAI-compatible server on one Apple Silicon Mac or one DGX Spark. With the
Compute Lane, the model's `code_interpreter` calls run in a sandbox inside its reply. The engine offers the lane to
every thinking chat, so any agent gets exact arithmetic without a code tool of its own, and no lane call ever reaches
the client.

## Quick start

The published tree carries the TensorFold recipe kit in [`kit/`](kit). `kit/recipe` checks it against
`kit/SHA256SUMS` and runs it, so nothing else needs cloning.

```sh
tensorfold pull thinkingmachines/Inkling-2-Mini     # check against config/weights.sha256
tensorfold pull incoai/Inkling-2-Mini-DFlash2       # the drafter; check against config/drafter.sha256
```

**Mac** (Apple Silicon, 64 GB or more):

```sh
kit/recipe prepare --engine metal engine
kit/recipe serve mac engine MODEL_DIR
```

**DGX Spark** (one GB10; the build needs nvcc 13.2 or later):

```sh
NVCC=/path/to/nvcc kit/recipe prepare --engine mia-lane engine
kit/recipe serve spark-mia-lane engine MODEL_DIR
```

`MODEL_DIR` is the pulled model folder. Both serve on port 8888. `kit/recipe gate PROFILE` checks a running server.

## Profiles

| Profile | Machine | What it serves |
| --- | --- | --- |
| **`mac`** | Apple Silicon | 2 chats × 131,072 tokens, the DFlash 2 drafter, images |
| **`spark-mia-lane`** | DGX Spark | **The Spark default.** Mia's default (8 chats × 262,144 tokens, FP8 caches, DFlash 2, images) plus the Compute Lane |
| `spark-mia` | DGX Spark | Mia's default, as she ships it |
| `spark-mia-lossless` | DGX Spark | Mia's exact serving: 4 chats, bf16 caches, her three lossy switches off |

## Results (one DGX Spark)

| | Mia's recipe (`spark-mia`) | + Compute Lane (`spark-mia-lane`) |
| --- | --- | --- |
| Prefill, 4,096 to 131,072 prompt tokens | 6,954 to 4,577 tok/s (hers) | the same |
| Decode, prose, 1 / 2 chats | 72.5 / 99.7 tok/s (hers) | the same: no decode cost (every bench cell within 0.2%) |
| Output with no tools | | identical (equal token hashes) |
| Compute-heavy OpenCode tasks, passed | 44 / 48 | **48 / 48** |
| Time per task, median | 46 s | **17 s**, about 3× faster |

Mia's speeds are from her README (her `Inkling-2-Mini-Derisked` checkpoint). We reproduced them on our kit within 4%
on prefill; see [docs/spark.md](docs/spark.md). The lane results are ours: 24 function-calling tasks with bulk
arithmetic and no code tool, run with stock OpenCode, each task twice per arm. See
[docs/compute-lane.md](docs/compute-lane.md).

## More

- [docs/spark.md](docs/spark.md): Mia's recipe as the base, the build, her speeds reproduced, and Block Verification.
- [docs/compute-lane.md](docs/compute-lane.md): what the lane does, its switches, its patches, and the evidence.
- [docs/mac.md](docs/mac.md): the Mac's engine, patches and receipts.
- [CREDITS.md](CREDITS.md): everyone whose work this is.

## License

Apache-2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)). The patches modify TensorFold's source, which keeps its own
licenses. Mia's AI Lab's LICENSE, NOTICE and CREDITS are carried unchanged in [`patches/mia/`](patches/mia).
