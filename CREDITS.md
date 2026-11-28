# Credits

This recipe is a manifest and a few patches. Almost everything that makes it work was built by others.

## The reference recipe

**Mia's AI Lab** ([MiaAI-Lab](https://github.com/MiaAI-Lab)) built the
[Inkling 2 Mini DGX Spark recipe](https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold) this one follows. It
showed what Mini on one Spark can do and which features matter, and its patches are the reference for the CUDA features
this recipe still lacks. It was built on **Jürgen Schmied**'s ([jschmied](https://github.com/jschmied)) Inkling 2 Mini
CUDA engine ([#4441](https://github.com/ashhart/TensorFold/pull/4441), closed), the first to serve Mini on one GB10.
None of its patches or scripts are carried here, because upstream main does not hold #4441; see
[the recipe before this one](#the-recipe-before-this-one).

## Model

- **[Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini)** by Thinking Machines Lab: the looped mixture-of-experts model,
  its ModelOpt NVFP4/MXFP8 checkpoint, chat template and MTP module. Apache-2.0, with Thinking Machines Lab's
  [Model Acceptable Use Policy](https://thinkingmachines.ai/model-acceptable-use-policy/).
- **[Inkling-2-Mini-DFlash2](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2)** by Inco AI ([incoai](https://huggingface.co/incoai)):
  the DFlash 2 draft model `mac` drafts with, and the DFlash 2 method ([DFlash 2: Keep Drafting Parallel](https://inco.ai/blog/dflash2/)).
  Apache-2.0, read unmodified.
- **[DFlash](https://github.com/z-lab/dflash)** by Jian Chen, Yesheng Liang and Zhijian Liu (z-lab, MIT): the block-diffusion drafting method
  DFlash 2 builds on.

## Engine

- **[TensorFold](https://github.com/ashhart/TensorFold)** by Ash ([ashhart](https://github.com/ashhart)) and the TensorFold
  contributors: the engine, its lane host and drafter interface, and the Inkling 2 family on Metal and CUDA that both profiles serve
  unpatched apart from the series below. Apache-2.0 (code before 0.6.0 also MIT).
- **[xgrammar](https://github.com/mlc-ai/xgrammar)** by the MLC-AI team (Apache-2.0): `libtfgrammar`, the kit's addon, for structured output.
- **[Zig](https://ziglang.org)** by the Zig Software Foundation and contributors.

## Patches

- `metal` 0001: **Seth For Privacy** ([sethforprivacy](https://github.com/sethforprivacy)), the window fit that prices a drafted token at a
  token's bytes ([#4622](https://github.com/ashhart/TensorFold/pull/4622), open upstream), rebased onto main.
- `metal` 0002: **Christian Schröder** ([cwschroeder](https://github.com/cwschroeder)), the native Metal DFlash 2 drafter for
  `DFlash2DraftModel` folders, its weights and config validation, kernels and adaptive depth timing
  ([#4917](https://github.com/ashhart/TensorFold/pull/4917), merged upstream after this recipe's pin), rebased onto the pin.
- `cuda` 0001: Jay Leaton, Mini's kept states on disk, written for main's Mini engine. It joins TensorFold's NVMe session tier: Ash's
  ([ashhart](https://github.com/ashhart)) kept states written behind to disk (`native/cuda_disk.zig`) and Jürgen Schmied's
  ([jschmied](https://github.com/jschmied)) one kept image for states in device buffers (`native/cuda_kept.zig`,
  [#3135](https://github.com/ashhart/TensorFold/pull/3135)).
- `cuda` 0002: Jay Leaton, masked rows for main's Mini engine, drawn by TensorFold's shared host row sampler (`lanes.sampling_row`).
- `cuda` 0003-0006: Jay Leaton, the compute lane, ported from the
  [DeepSeek V4.1 Spark kit](https://github.com/jayleaton/deepseek-v41-tensorfold-spark) (its TensorFold commits `bc36b025f`, `7211fc665` and
  `3adb042bb`), served for any lane-hosted family. It builds on TensorFold's lane host, engine API and HTTP server, by Ash with
  [laudney](https://github.com/laudney), [BobClawblaw](https://github.com/BobClawblaw) and [plotarmordev](https://github.com/plotarmordev).
- `cuda` 0007: Jay Leaton, undeclared function calls as vLLM returns them, on main's Inkling 2 reply reader.
- `cuda` 0008-0009: Jay Leaton, the in-model runner and S3, the tool-full range `3adb042bb..01a62132c` of the DeepSeek V4.1 branch without
  its family wiring. The runner's circuit and graph bank are compiled from **[Qwenputer](https://github.com/divagr18/qwenputer)** by Divyansh
  Agrawal ([divagr18](https://github.com/divagr18)), MIT, revision `bec1a0c`; its notice ships in the patched tree's `LICENSES/`.
- `cuda` 0010-0016: **netrunner** ([plotarmordev](https://github.com/plotarmordev)), Mini's DSpark serving on CUDA
  ([#5197](https://github.com/ashhart/TensorFold/pull/5197), open upstream), on **Anders** ([ajensenwaud](https://github.com/ajensenwaud))'s
  batched DSpark kernels ([#4858](https://github.com/ashhart/TensorFold/pull/4858), merged upstream after this recipe's pin), cherry-picked
  onto this series.
- `cuda` 0017-0024: **Anders** ([ajensenwaud](https://github.com/ajensenwaud)), the CUDA vision tower sized and normed from the config, its attention on the core ViT kernel and one
  image-rows module, from [#5059](https://github.com/ashhart/TensorFold/pull/5059) (open upstream); 0018 keeps only its image refusal tests.
- `cuda` 0025-0026: Jay Leaton, images on main's one-GPU Mini engine: the tower at Mini's widths, spliced into each prompt chunk as Metal's
  Mini does.
- `cuda` 0027-0030: Jay Leaton, the compute lane's fixes, on the lane of 0003-0006.

## The recipe before this one

This recipe replaces a fork of **Mia's AI Lab**'s ([MiaAI-Lab](https://github.com/MiaAI-Lab))
[Inkling 2 Mini DGX Spark recipe](https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold). None of its patches or scripts are
carried here: they were built on **Jürgen Schmied**'s Inkling 2 Mini CUDA engine
([#4441](https://github.com/ashhart/TensorFold/pull/4441), closed), which upstream main does not hold. Mia's DFlash 2, vision, fp8 KV and
structured-output patches, and the work her recipe credits, are the reference for the CUDA features this recipe still lacks:
**Anders** ([ajensenwaud](https://github.com/ajensenwaud)), the Inkling 2 kernels and reply parser; **Tech2wild**
([tonyd2wild](https://github.com/tonyd2wild)), the
[Inkling 2 Mini DFlash2 patch](https://github.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark) and the NVFP4 head; **Jesús Gulfo**
([jesdga95](https://github.com/jesdga95)), [Basalt](https://github.com/jesdga95/basalt)'s Blackwell prefill and chunking ideas;
[SvangenStudios](https://github.com/SvangenStudios), the reply-grammar leak fix; and [BlivionIaG](https://github.com/BlivionIaG),
**Seth For Privacy** ([sethforprivacy](https://github.com/sethforprivacy)), [gilby](https://github.com/gilby) and
[akol1](https://github.com/akol1).
