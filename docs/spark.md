# The DGX Spark: Mia's AI Lab's recipe as the base

The Spark profiles run [Mia's AI Lab's recipe](https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold)
v3.5 whole:

- **Patches.** Her 50 patches are in [`patches/mia`](../patches/mia), unmodified. They apply to Jürgen Schmied's
  engine (`jschmied/TensorFold` at `dc2ca8a1`, TensorFold PR #4441).
- **Build.** It is built as her `scripts/prepare.sh` builds it: `-Doptimize=fast`, `fatbins native` and
  `-Dnative-fp-decode`, which needs nvcc 13.2 or later. `NATIVE_FP_DECODE=false` builds the generic decode instead,
  with the same results.
- **Tree.** The kit's patched tree is the same as the one her own `git apply` gives.
- **Settings.** Her engine settings go in through the `mia` mode rows in [`recipe.toml`](../recipe.toml), exactly as
  her `start.sh` passes them.

## Engines and profiles

| Engine | What it is | Profiles |
| --- | --- | --- |
| `mia` | #4441 at `dc2ca8a1` plus `patches/mia` 0001-0050 | `spark-mia`, `spark-mia-lossless` |
| `mia-lane` | `mia` plus `patches/mia-lane` 0001-0012, the [Compute Lane](compute-lane.md) | `spark-mia-lane` (the default) |

- **`spark-mia`** is her default: 8 chats × 262,144 tokens, fp8 KV caches, the DFlash 2 drafter and images. It also
  turns on her three lossy switches: FP8 attention projections, tensor-core prompt experts, and FP8 tensor-core
  prompt projections.
- **`spark-mia-lossless`** is her exact serving: 4 chats, bf16 caches, and the three switches off.

`spark-mia-lane` is `spark-mia` plus the lane.

The drafter, `incoai/Inkling-2-Mini-DFlash2`, is read from the Hugging Face cache, so pull it first. Image support:

- PNG needs nothing extra.
- JPEG needs libjpeg-turbo 3.1.4.1 on the loader path.
- WebP needs libwebp 1.6.0 on the loader path.

## Her speeds, reproduced

We measured both profiles with sparkDash's own benchmarks, unmodified, on one GB10 with the upstream checkpoint.
Prefill is in prompt tokens a second at 1 stream:

| Prompt | `spark-mia` | hers | `spark-mia-lossless` | hers, lossless |
| ---: | ---: | ---: | ---: | ---: |
| 4,096 | 6,804 | 6,954 | 4,497 | 4,573 |
| 32,768 | 5,784 | 5,625 | 3,982 | 4,045 |
| 131,072 | 4,414 | 4,577 | 3,270 | 3,321 |

Every size from 4,096 to 131,072 is within 4% of hers. Where her numbers come from:

- **"Hers"** is her README's table, measured with her `Inkling-2-Mini-Derisked` checkpoint.
- **"Hers, lossless"** is her own image, measured by us.

Receipts are in [`bench/mia-base/receipts`](../bench/mia-base/receipts).

## Block Verification

Her Block Verification (her patches 0033 and 0041) keeps a sampled reply's distribution exact. But a seeded sampled
reply's tokens then depend on batching and drafting. So on these profiles:

- the kit gate's seeded sampled hashes fail;
- the drafted and concurrent conformance checks also fail;
- every greedy reply matches.

The gate receipts are [`receipts/gate-spark-mia.json`](../receipts/gate-spark-mia.json) and
[`receipts/gate-spark-mia-lossless.json`](../receipts/gate-spark-mia-lossless.json).
