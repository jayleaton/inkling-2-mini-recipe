# The Mac

`mac` serves Inkling 2 Mini on one Apple Silicon Mac with 64 GB or more:

- 2 chats × 131,072 tokens;
- the DFlash 2 drafter;
- images.

## Engine and patches

The engine is upstream TensorFold main plus [`patches/metal`](../patches/metal):

| Patch | What |
| --- | --- |
| 0001 | with a drafter, the window fit prices a drafted token at a token's bytes (after TensorFold #4622, Seth For Privacy) |
| 0002 | the native Metal DFlash 2 drafter (after TensorFold #4917, Christian Schröder) |

The build is `zig build native -Doptimize=ReleaseFast`, plus xgrammar's `libtfgrammar` for structured output and
required tool calls.

## Receipts

All three were run on an M5 Ultra:

| Receipt | Run | Result |
| --- | --- | --- |
| [`gate-mac.json`](../receipts/gate-mac.json) | `recipe gate mac` | conformance 5/5, hashes 12/12, nondeterminism, canary 3/3, tools 2/2 |
| [`gate-mac-hashes.json`](../receipts/gate-mac-hashes.json) | hashes and nondeterminism | 12/12 |
| [`soak-mac.json`](../receipts/soak-mac.json) | `recipe soak mac`, 30 minutes | stable, 223 requests, 0 failed |
