# LeanHardware: Bringing Formal Assurance to Vibe Hardware Development from Intent to RTL via Lean 4

[![Project Website](assets/readme/project.svg)](https://hkust-zhiyao.github.io/LeanHardware/) [![arXiv 2612.05355](assets/readme/arxiv.svg)](https://arxiv.org/abs/2612.05355) [![Paper PDF](assets/readme/paper.svg)](https://arxiv.org/pdf/2612.05355)

LeanHardware helps designers clarify natural-language hardware specifications and prove that generated RTL satisfies them. It uses concrete executions to expose ambiguities, incorporates designer feedback into an executable LeanSpec model, and checks refinement proofs in Lean 4.

This repository includes 329 clarified designs from four benchmarks, the two-stage implementation, and a five-stage RISC-V CPU case study. See the [project website](https://hkust-zhiyao.github.io/LeanHardware/) for the interactive workflow and the [paper](https://arxiv.org/abs/2612.05355) for the evaluation.

## 📋 Table of Contents

- [📖 Introduction](#introduction)
  - [Repository layout](#repository-layout)
- [🚀 Usage](#usage)
  - [Prerequisites](#prerequisites)
  - [Quick start](#quick-start)
- [📊 Clarified benchmarks](#clarified-benchmarks)
- [⚙️ Two-stage method](#two-stage-method)
- [💻 RISC-V CPU case study](#risc-v-cpu-case-study)
- [👥 Team](#team)
- [🔗 Citation](#citation)

<a name="introduction"></a>

## 📖 Introduction

LeanHardware addresses two questions. What behavior does the designer intend when the specification admits several interpretations? How can we establish that the generated RTL implements the clarified behavior?

The [interactive walkthrough](https://hkust-zhiyao.github.io/LeanHardware/#interactive-workflow) illustrates both steps with a counter whose specification leaves the priority of enable and clear unspecified.

### Repository layout

```text
LeanHardware/
├── benchmarks/                 VerilogEval / RTLLM / CVDP / ChipBench
├── method/
│   ├── stage1/                 LeanSpec: formalization, diagnosis, clarification / revision
│   ├── stage2/                 LeanRTL: RTL-to-Lean parser, agentic theorem proving
│   ├── check_package.py
│   ├── VALIDATION.md           Validation scope and historical records
│   └── MIGRATION.json          Sources, layout, and package hashes
├── case_cpu/                   Complete RISC-V CPU case study
├── LeanHardware.bib            BibTeX citation
├── README.md
├── lakefile.toml               Lean build configuration
├── lean-toolchain             Lean version
├── requirements.txt           Python dependencies
└── env.sh                     Python environment setup
```

<a name="usage"></a>

## 🚀 Usage

### Prerequisites

Requirements: Python 3.11+, Lean/Lake 4.29.0, Yosys, and Icarus. Python dependencies are listed in `requirements.txt`; optional pyslang dependencies are in `method/stage2/v2lean/requirements-slang.txt`. Configure agent backends and optional remote tools separately.

### Quick start

Run the following commands from the repository root.

```bash
source env.sh
lake build
python3 -m leanspec.cli --help
python3 -m leanrtl.frozen --help
python3 -m v2lean.import_refinement --help
python3 method/check_package.py
python3 case_cpu/memory/scripts/replay.py
```

Do not use `--reuse-shallow` for the first CPU replay. `LEANSILICON_*` environment variables and the Python/Lean namespaces remain compatibility interfaces. The method package excludes historical experiment workspaces and caches; new runs write to `data/` or the CPU's `evidence/` directories.

The [validation record](method/VALIDATION.md) and [migration manifest](method/MIGRATION.json) are stored within the method directory. They record validation scope, sources, directory mappings, and package hashes. Previous smoke-test `data/` artifacts have been removed and can be regenerated. Personal account, path, and private-host identifiers in repository content use `usr`.

<a name="clarified-benchmarks"></a>

## 📊 Clarified benchmarks

| Suite | Cases |
|---|---:|
| VerilogEval | 156 |
| RTLLM | 50 |
| CVDP | 78 |
| ChipBench | 45 |

The final specifications are in `benchmarks/<suite>/clarified/<design>/spec.clarified.txt`, with the public interface in the adjacent `interface.json`. Corrected testbenches, reference files, and necessary test data are included; model-generated candidates and scores are excluded. See the [benchmark guide](benchmarks/README.md).

<a name="two-stage-method"></a>

## ⚙️ Two-stage method

All method source code is under [method/](method/README.md):

1. [Stage 1 — LeanSpec](method/stage1/README.md): NL formalization, diagnosis over finite relational models, designer clarification, revision, and frozen outputs. The former SpecIR Lean types now belong here as an executable specification representation; their role differs from the partial LeanSpec namespace.
2. [Stage 2 — LeanRTL](method/stage2/README.md): RTL parsing, actual LeanRTL semantics, agentic implementation and theorem proving, fixed refinement targets, and independent proof replay.

Stage 1's designer decision protocol is the integration point for human input. The current default uses a designer agent and has no separate human interaction UI. Each stage's README distinguishes the implementation from its role in the method.

<a name="risc-v-cpu-case-study"></a>

## 💻 RISC-V CPU case study

The [self-contained HTML walkthrough](case_cpu/memory/method.html) presents the method and complete code. The [five-stage CPU README](case_cpu/memory/README.md) states the proof scope.

`case_cpu/memory/` includes the NL specification, 999 lines of Verilog, 38 instructions, native RAM, transaction ISA, cycle LeanSpec, actual imported LeanRTL, complete two-level refinement proofs, and reproduction scripts. `case_cpu/lean/` and `case_cpu/bridge/` retain the base CPU and shared proof dependencies.

Historical evidence and offline HTML retain paths from the original runs or snapshots. The `layout.old_to_new` mapping in `method/MIGRATION.json` records the directory changes. New runs use the current two-stage layout. Historical validation records do not mean the CPU proof was replayed during packaging.

<a name="team"></a>

## 👥 Team

Wenji Fang<sup>1†</sup>, Ziyi Yang<sup>2†</sup>, Peichen Xie<sup>3</sup>, Xian Zhang<sup>3</sup>, Ruize Tang<sup>3</sup>, Tianyu Chen<sup>3</sup>, Fan Yang<sup>3</sup><br>
Jing Wang<sup>1</sup>, Yao Lu<sup>1</sup>, Mengming Li<sup>1</sup>, Wenkai Li<sup>1</sup>, Zhiyuan Yan<sup>2</sup>, Hongce Zhang<sup>1,2</sup>, Zhiyao Xie<sup>1*</sup>

<sup>1</sup> HKUST &nbsp; <sup>2</sup> HKUST(GZ) &nbsp; <sup>3</sup> Microsoft Research<br>
† Equal contribution &nbsp; &middot; &nbsp; * Corresponding author

[![HKUST, HKUST(GZ), and Microsoft Research](assets/readme/institutions.svg)](https://hkust-zhiyao.github.io/LeanHardware/)

<a name="citation"></a>

## 🔗 Citation

If you use LeanHardware in your research, please cite our [paper](https://arxiv.org/abs/2612.05355). You can also [download the BibTeX entry](LeanHardware.bib).

```bibtex
@misc{fang2026leanhardware,
  title = {{LeanHardware}: Bringing Formal Assurance to Vibe Hardware
           Development from Intent to {RTL} via {Lean 4}},
  author = {Wenji Fang and Ziyi Yang and Peichen Xie and
            Xian Zhang and Ruize Tang and Tianyu Chen and
            Fan Yang and Jing Wang and Yao Lu and
            Mengming Li and Wenkai Li and Zhiyuan Yan and
            Hongce Zhang and Zhiyao Xie},
  year = {2026},
  eprint = {2612.05355},
  archivePrefix = {arXiv},
  primaryClass = {cs.AR},
  url = {https://arxiv.org/abs/2612.05355}
}
```
