# Credits

This recipe is a manifest, a few patches and the evidence for them. Almost everything that makes it work was built by
others.

## Mia's AI Lab: the Spark recipe this one is built on

The Spark engine is **Mia's AI Lab**'s ([MiaAI-Lab](https://github.com/MiaAI-Lab))
[Inkling 2 Mini DGX Spark recipe](https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold), v3.5 at
`3c1c460c`, Apache-2.0.

- **What we carry.** Her patches `0001`-`0050` are in [`patches/mia`](patches/mia), unmodified. Her default and
  lossless settings are the `spark-mia` profiles.
- **What it runs on.** **Jürgen Schmied**'s ([jschmied](https://github.com/jschmied)) Inkling 2 Mini CUDA engine
  ([TensorFold #4441](https://github.com/ashhart/TensorFold/pull/4441), `dc2ca8a1`).
- **Its own files.** Her LICENSE, NOTICE and CREDITS.md are carried unchanged in [`patches/mia/`](patches/mia).
- **Her speeds are hers.**

Her recipe credits the following, and so does this one:

- **professorpalmer** ([kintsugi-method](https://github.com/professorpalmer/kintsugi-method)): the stray-call rescue,
  her patch `0050`.
- **Jürgen Schmied**: the Mini CUDA engine "C4" (#4441), Mini's shapes on the attention kernels (#4364), the stored
  NVFP4 and MXFP8 experts (#4365), and the lead branch's fixes (#4640).
- **ajensenwaud**: Inkling 2's reply split (#4124), its CUDA attention kernels (#4125), and its embedding, mix, conv,
  router, SwiGLU and pick kernels (#4126). Also Inkling 2 Small's DSpark drafter kernels (#4128).
- **BlivionIaG**: Inkling 2 Mini on Metal with its DSpark drafter (#4337).
- **sethforprivacy**: the DSpark fixes on Metal (#4447) and Mini's serving fixes.
- **The TensorFold contributors**: the GLM-5.3-Flash CUDA DFlash2 drafter that her drafter ports.
- **tonyd2wild**: an independent Inkling 2 Mini DFlash2 patch
  ([Inkling-2-Mini-NVFP4-DGX-Spark](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark)).
- **gilby**: Mini's Metal kernels, the DSpark prompt cache and snapshot fixes.
- **akol1**: the plan for Inkling 2 Mini on CUDA and Metal (#4274).
- **SvangenStudios**: the reply-grammar leak fix.
- **plotarmordev**: the fused prompt loop gates and 8,192-row prompt chunks (her PRs #6 and #7).
- **knapcio** ([Inkling-2-Mini-1x-DGX-Spark](https://github.com/knapcio/Inkling-2-Mini-1x-DGX-Spark), MIT): the hot
  vocabulary list and the single-Spark speed levers her `0031`-`0042` adapt.
- **Andy Shu** ([blaesus](https://github.com/blaesus); [dsgb10](https://github.com/blaesus/dsgb10) /
  [pico](https://github.com/Picom-code/pico-dgx-ds4), MIT): the lossless 12-bit `bf16x` format.
- **Sun et al.**: "Block Verification Accelerates Speculative Decoding" (ICLR 2025).
- **[Basalt](https://github.com/jesdga95/basalt)** by jesdga95: the Blackwell prefill and chunking ideas.
- **Blackfrost**: `Inkling-2-Mini-Derisked`, the checkpoint behind her published speeds.
- **[xgrammar](https://github.com/mlc-ai/xgrammar)** (MLC-AI), **[libjpeg-turbo](https://libjpeg-turbo.org)**,
  **[libwebp](https://chromium.googlesource.com/webm/libwebp)**, **[Zig](https://ziglang.org)** and **NVIDIA** (the
  PyTorch container and Model Optimizer).

## Model

- **[Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini)** by Thinking Machines Lab: the looped
  mixture-of-experts model, with its checkpoint, chat template and MTP module. It is Apache-2.0, with Thinking Machines
  Lab's [Model Acceptable Use Policy](https://thinkingmachines.ai/model-acceptable-use-policy/).
- **[Inkling-2-Mini-DFlash2](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2)** by Inco AI
  ([incoai](https://huggingface.co/incoai)): the DFlash 2 draft model both platforms draft with, and the DFlash 2
  method ([DFlash 2: Keep Drafting Parallel](https://inco.ai/blog/dflash2/)). It is Apache-2.0 and is read unmodified.
- **[DFlash](https://github.com/z-lab/dflash)** by Jian Chen, Yesheng Liang and Zhijian Liu (z-lab, MIT): the
  block-diffusion drafting method that DFlash 2 builds on.

## Engine

**[TensorFold](https://github.com/ashhart/TensorFold)** by Ash ([ashhart](https://github.com/ashhart)) and the
TensorFold contributors. It provides:

- the engine;
- its lane host and drafter interface;
- the Inkling 2 family on Metal and CUDA.

It is Apache-2.0; code from before 0.6.0 is also MIT.

## This recipe's patches

- **`metal` 0001**: **Seth For Privacy** ([sethforprivacy](https://github.com/sethforprivacy)). The window fit that
  prices a drafted token at a token's bytes ([#4622](https://github.com/ashhart/TensorFold/pull/4622)), rebased onto
  main.
- **`metal` 0002**: **Christian Schröder** ([cwschroeder](https://github.com/cwschroeder)). The native Metal DFlash 2
  drafter ([#4917](https://github.com/ashhart/TensorFold/pull/4917)), rebased onto the pin.
- **`mia-lane` 0001-0012**: Jay Leaton. The Compute Lane and its fixes on Mia's AI Lab's engine.
  - **Origin.** It is ported from the
    [DeepSeek V4.1 Spark kit](https://github.com/jayleaton/deepseek-v41-tensorfold-spark) (its TensorFold commits
    `bc36b025f`, `7211fc665` and `3adb042bb`).
  - **What it builds on.** TensorFold's lane host, engine API and HTTP server, by Ash with
    [laudney](https://github.com/laudney), [BobClawblaw](https://github.com/BobClawblaw) and
    [plotarmordev](https://github.com/plotarmordev).
  - **0012.** It keeps her `0050`'s stray-call reading as it is, and adds the lane's case beside it under her switch
    name. That reading was designed by professorpalmer.

## The kit

The TensorFold recipe kit is by Jay Leaton. It is Apache-2.0, and its release is carried in `kit/`.
