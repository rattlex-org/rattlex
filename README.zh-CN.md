<p align="center">
  <img src="./assets/rattlex-logo.svg" alt="RattleX Logo" width="128" height="128" />
</p>

<h1 align="center">RattleX</h1>

<p align="center">
  <strong>Many Machines. One Contract. Verified by Design.</strong>
</p>

<p align="center">
  <a href="https://github.com/rattlex-org/rattlex/actions/workflows/proof-gate.yml"><img src="https://github.com/rattlex-org/rattlex/actions/workflows/proof-gate.yml/badge.svg" alt="Proof-Gate CI" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-Apache--2.0-blue.svg" alt="License: Apache-2.0" /></a>
  <a href="https://github.com/rattlex-org/rattlex/releases/tag/v0.2.0"><img src="https://img.shields.io/badge/Release-v0.2.0-brightgreen.svg" alt="Release: v0.2.0" /></a>
  <a href="https://github.com/rattlex-org/rattlex/issues"><img src="https://img.shields.io/badge/PRs-Humans%20%26%20AI%20Agents-E8792A.svg" alt="PRs Welcome: Humans & AI Agents" /></a>
</p>

<p align="center">
  <a href="./README.md">English</a> | <strong>简体中文</strong>
</p>

---

**RattleX** 是基于 Anthropic 开源研究预览项目 [`anthropics/rattle`](https://github.com/anthropics/rattle)（Apache-2.0，基线提交 `3237c149`）建立的**独立社区演进分支（Community Fork）**。

我们完整继承原版 Rattle 最核心的技术突破——**类 Rust 系统编程体验 + AnTT 立方类型论证明助手 + 端到端穿透至机器码字节的形式化验证**——并聚焦攻克现代 AI 与大内存系统负载的关键契约：**>128 GiB 内存 Arena 堆、受守卫的 Python/C `.so` FFI 边界、零拷贝只读 `mmap` SafeTensors、以及 `FP16`/`BF16`/`FP8` + AVX2/VNNI 量化算力**；全流程由**加密锁定的冻结契约（`SPEC_LOCK.sha256`）**、**双核 CI 交叉验证**与**有界微任务协议（上下文 $\le$ 1,500 行、本地验证 `< 5` 秒）**驱动。

> [!NOTE]
> **独立社区分支，与 Anthropic 无官方隶属关系。**
> RattleX 的治理、证明、运行时契约与 CI 门禁均由开源社区在 Apache-2.0（新增运行时与验证库附加 LLVM-exception）协议下独立维护。原版上游文档归档于 [`docs/UPSTREAM_RATTLE_README.md`](./docs/UPSTREAM_RATTLE_README.md)。

---

## 快速导航（Start Here）

| 如果你是…… | 直接前往 |
| :--- | :--- |
| **初次了解 RattleX** | 先看下方 [本地试跑](#本地试跑无需高配编译服务器) 与 [能力与验证状态矩阵](#能力与验证状态矩阵) |
| **准备提交首个 PR（人类或 AI Agent）** | 阅读 [`docs/DEVELOPING.md`](./docs/DEVELOPING.md)，再从 [`P1-01c`](./tasks/P1-01-arena-heap/P1-01c-segment-addr/CONTEXT.md) 或[其他可做的任务](#适合上手的贡献方向)开始 |
| **使用 AI 编程助手（Claude / Gemini / Codex）** | 引导它阅读 [`AGENTS.md`](./AGENTS.md)（[`CLAUDE.md`](./CLAUDE.md) 已自动引用）与 [`skills/rattlex/SKILL.md`](./skills/rattlex/SKILL.md) |
| **审计可信计算基（TCB）与治理章程** | 直接检查 [`TRUST_LEDGER.md`](./TRUST_LEDGER.md)（`ASM-001`–`ASM-005`）、[`SPEC_LOCK.sha256`](./SPEC_LOCK.sha256)、[`GOVERNANCE.zh-CN.md`](./GOVERNANCE.zh-CN.md) 与 [`docs/audit_logs/`](./docs/audit_logs/) |
| **了解总目标与多架构路线图** | 阅读 [`NORTH_STAR.md`](./NORTH_STAR.md)、[`BLUEPRINT.md`](./BLUEPRINT.md) 与 [`rfcs/0001-target-machine-interface.md`](./rfcs/0001-target-machine-interface.md) |
| **阅读项目创立声明** | [`MANIFESTO.md`](./MANIFESTO.md) · [`MANIFESTO.en.md`](./MANIFESTO.en.md) (English) |

---

## 本地试跑（无需高配编译服务器）

完整从源码冷自举 `rattle/bootstrap.sh` 实测需 **约 3.4–4.3 小时**、12 核内存峰值 **`20.28 GiB`**（`682e71a06`；带种子增量自举仅需 **`48m 37s` / `9.97 GiB`**，冷热两者逐字节完全一致，见 Release [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06)），而**参与、验证并向 RattleX 提交 PR 甚至不需要自己编编译器**。在普通笔记本或标准 Linux x86-64 环境上即可直接运行：

```bash
git clone https://github.com/rattlex-org/rattlex.git
cd rattlex

# 1. Gate 1（约 0.05s，隔离 Python 3）：校验冻结契约 SPEC_LOCK.sha256、零 .cargo/config* 与严格 Tier-2 假设扫描
python3 -I scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root . --strict-tier2

# 2. Gate 3（约 20s，Linux x86-64 + gcc + 隔离 Python 3）：实跑 bitmap64、VMA 模拟、mmap F_SEAL_WRITE、NUMA、守卫 FFI 与 AVX2/VNNI 测试
python3 -I scripts/run_c_suites.py
python3 -I scripts/run_unittest_guarded.py --root-dir prototypes/ffi_guard_python_demo --min-tests 13 test_adversarial_ffi.py
python3 -I scripts/run_unittest_guarded.py --root-dir verified_libs/safetensors --min-tests 5 test_safetensors_parser.py

# 3. Gate 2（Linux 或 macOS + Rust/Cargo）：用两个内核检查全部 AnTT 证明，并核对已锁定的定理和待证目标
#    4 核机器上构建约 5 分钟，检查不到一分钟
cargo build --manifest-path antt/Cargo.toml --bin antt --bin antt-core
python3 -I scripts/check_proofs.py

# 4. Gate 4（Linux x86-64、8 GiB 内存、gcc）：把 verified_libs/ 里的程序一直证明到机器码，并实际运行测试
#    会自动下载自举得到的编译器。2 核机器上首次约 20 分钟，之后不到一分钟
python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts
```

在 CI（[`proof-gate.yml`](./.github/workflows/proof-gate.yml)）中，Gate 2 通过 **`antt-core --kernel both --allow-native-ext nat`**（快核 `judge` + 慢核 `proved`，上游宣称后者的核心规则经 Aeneas 验证，但 Lean 证明未随仓库公开）交叉复核每条定理，并将全部定理签名及其传递引用的定义与 [`THEOREM_SIGNATURES.lock`](./THEOREM_SIGNATURES.lock) 逐字比对（彻底堵死“掏空定理结论”绕过），借助精确哈希缓存全程约 1 分钟；修改 `antt/` 时还会强制运行 AnTT 自身的 Rust 单测（`cargo test`）。

---

## 能力与验证状态矩阵

我们对“已经证完什么”和“还在做什么”保持 100% 透明：

- 🟢 **CI 已机器验证通过** — 每次 PR 与 Merge Queue 提交自动全量核验
- 🟡 **形式化模型 + 真机参比测试全绿** — AnTT 双核定理与 Linux x86-64 C 参比基准已全绿，下一步接入 `.rt` 机器码 `verdict`
- 🔵 **契约与微任务包已就绪** — `tasks/` 已有冻结 `.spec` 与自包含验证脚本，可直接认领
- 🔴 **已规划** — 排期见 [`BLUEPRINT.md`](./BLUEPRINT.md)

| 核心支柱 | 治理与 AnTT 双核证明（Gate 1–2） | 真机内核与硬件差分（Gate 3） | `.rt` 机器码 `verdict` |
| :--- | :---: | :---: | :---: |
| **冻结契约与签名锁**（`SPEC_LOCK.sha256`、`THEOREM_SIGNATURES.lock`、默认全审 `CODEOWNERS`） | 🟢 147 份锁定文件 + 默认全审 + 全部公开名称及其含义锁定（`333` 个） | 🟢 137/137 受保护扫描器、`.cargo` 软链、防 RCE 与防掏空单测 | — |
| **AnTT 双核交叉验签**（`judge` + `proved`；上游宣称 `proved` 核心规则经 Aeneas 验证，Lean 证明未公开） | 🟢 **47 条实质零公理定理** + 2 条边界定义桩（Tier 0.5 模型） | 🟢 精确哈希缓存 + `antt/` 变更强制 `cargo test`（含 `books.rs`/`rows.rs` 修复） | 🔵 第三独立校验内核（`P4-01`） |
| **编译器自举与证明**（`rattle/`，`682e71a06`） | 🟢 无种子冷自举 === 增量自举逐字节一致（`7793d22c...`，[`RFC-0008`](./rfcs/0008-v0-2-compiler-for-gate-4.md)） | 🟢 `//tests/programs/cat` + `13/13` `antt-facade` + `simplify_test` + **289/289** `rattle/tests/errors`（已接入 Gate 4）+ `4,092/4,095` `bazel test --define checked=off //...`（`long_tuples` 已由 PR `#47` 修复并补测 `6/6` 通过）+ 17 组真实 `.rt` 堆 VMA 实测（于 `a88499978` 完成） | 🟢 **307/307** `//compiler:proved` + `//compiler:verdicts` 通过（`51m 58s`，峰值 `19.61 GiB`）。编译器本体的判定是有条件的：只覆盖到 MIR，不覆盖可执行文件，并[假设 141 条公理](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md#what-these-results-cover)（关于 AnTT 接口） |
| **>128 GiB Arena 堆**（`Bitmap64`、`SegmentAddr`、`vma_128gib_stress`） | 🟢 15 条定理（`P1-01b/c`，Tier 0.5） | 🟢 真实 `.rt` `library/heap` VMA 实测（`>= 1.50 MiB` 交替块每块占一个映射，`max_map_count=65,530` 下[约 65,520 块后分配可能失败](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md#whether-an-allocation-fails-varies-from-run-to-run-added-2026-12-23)）+ C `test_bitmap64.c` | 🔵 尚未开始（Issue `#3`） |
| **受守卫 Python / C `.so` FFI**（`SliceGuard`、`Tainted<T>`） | 🟢 10 条定理（`P1-02a`，Tier 0.5） | 🟡 C `slice_guard.h` + Python RLE (`RXZ1`) 原型 | 🟢 **首个 verdict：[`slice_guard`](./verified_libs/slice_guard/)**，对任意输入都有证明，又由两个内核在不信任编译器的前提下复查过的程序，同时用来测试 C 版守卫（Gate 4，`Tier 2`）。下一步是 `.so` 包装器 |
| **NUMA `SYS_mbind` 白名单**（`NumaModel`、`ASM-003`） | 🟢 5 条定理（`P1-03a`，严格 `< 2^64`）+ 1 条 `ASM-003` 定义桩 | 🟡 278 组真机用例，逐条读回内核策略，32 MiB 零变更 | 🔵 接入运行时系统调用白名单 |
| **零拷贝只读 `mmap` SafeTensors**（`SafeTensors`、`SafeTensorsHeader`、`ASM-002`） | 🟢 11 条定理（`P2-01/03`）+ 1 条 `ASM-002` 定义桩 | 🟡 C 解析器与另一套读取器在近 18 万个文件上结论一致；`F_SEAL_WRITE` EPERM | 🟢 **[`safetensors_check`](./verified_libs/safetensors_check/)**，判断一个文件的文件头写得对不对的程序，对任意输入都有证明，又由两个内核复查过（Gate 4，`Tier 2`）。它只读输入，不映射文件。下一步是加载器 |
| **低精度 `FP16/BF16/FP8` 与 AVX2/VNNI**（`QuantMath`） | 🟢 6 条定理（`P3-01/02`，全称符号误差界） | 🟡 C 参比：65,536 维 `i32` 零溢出 + 1,000 组 VNNI 差分 | 🔴 编译器内建指令下沉 |
| **多架构目标机器抽象**（`RFC-0001`：ARM64 / GPU） | 🔵 契约草案见 `rfcs/0001` | 🔴 规划中（v2.0） | 🔴 规划中（v2.0） |

> **诚实边界声明**：RattleX 编译器本体（`682e71a06`，`7793d22c...`）已完成无种子冷自举与增量自举逐字节一致验证（`Stage 4 === Stage 5`），并通过全部 **307** 项 `//compiler:proved` 测试与 **289** 项 `rattle/tests/errors/` 测试（见 [`RFC-0008`](./rfcs/0008-v0-2-compiler-for-gate-4.md)）。按上游的设计，编译器本体的判定只到 MIR，并[假设 141 条公理](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md#what-these-results-cover)（关于它调用的 AnTT 函数），因此没有定理覆盖 `build/rattle` 这个可执行文件。这些自举和 307 项证明在审计机器上跑过，CI 不会重跑。此外，目前只有两个 RattleX 程序有机器码 `verdict`，即 [`slice_guard`](./verified_libs/slice_guard/) 和 [`safetensors_check`](./verified_libs/safetensors_check/)，也只有它们达到 `Tier 2`：AnTT 的两个内核已在不信任编译器的前提下[重新检查过它们](./docs/DEVELOPING.md#the-recheck-with-both-kernels)。`verified_libs/rattlex_core/` 里的其他证明仍为独立 `Tier 0.5` 数学模型，Gate 3 中的 C/Python 套件为未形式化验证的参考原型与差分测试。剩余已知缺陷（含 `KD-008` 编译器侧剩余 2 类私有常量边界，已由 Gate 1/4 兜底）均在 [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) 公开追踪。RattleX 目前尚不可作为生产级“已验证基础库”直接使用。

---

## 适合上手的贡献方向

[`tasks/`](./tasks/) 里的任务均按原子微任务硬预算切分（必读上下文 $\le$ 1,500 行，预期产出 50–250 行，本地单次验证 `< 5` 秒）。

| 任务 | 今天能开始吗 | 需要 Rattle 编译器吗 | 从这里开始 |
| :--- | :--- | :---: | :--- |
| **从地址反查槽位（`P1-01c`）** | **能。** 目标已上锁，只要写一个约 80 行的 AnTT 文件 | 否 | [任务卡](./tasks/P1-01-arena-heap/P1-01c-segment-addr/CONTEXT.md) |
| **给现有模型补定理** | 能，随时可以 | 否 | [`docs/DEVELOPING.md` 第 6 节](./docs/DEVELOPING.md#6-adding-a-theorem-or-a-public-definition) |
| **复现自举** | 能，需要 32 GiB 内存（`682e71a06`：冷自举 `20.28 GiB`、`4h15m`，种子增量 `9.97 GiB`、`49m`） | 自举就是在构建它 | [RFC-0008](./rfcs/0008-v0-2-compiler-for-gate-4.md) · [审计记录](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md) |
| **找出 Gate 3 抓不到的错误** | 随时可以：在受测的 C 头文件里改错一处，看有没有测试失败 | 否 | [`docs/DEVELOPING.md` 的 Gate 3 一节](./docs/DEVELOPING.md#gate-3--real-kernel-cpu-differential--guarded-ffi-suites-20s-on-linux-x86-64) |
| **再加一个证明到机器码的程序** | 可以，需 8 GiB 内存；请先到 [Discussions](https://github.com/rattlex-org/rattlex/discussions) 商量它该保证什么 | 会自动下载 | [`verified_libs/slice_guard/`](./verified_libs/slice_guard/) |
| **堆、直接 I/O、8 位浮点、VNNI 内核** | 还不能：各议题写明了在等什么 | 大多需要 | [#3](https://github.com/rattlex-org/rattlex/issues/3) · [#6](https://github.com/rattlex-org/rattlex/issues/6) · [#7](https://github.com/rattlex-org/rattlex/issues/7) · [#8](https://github.com/rattlex-org/rattlex/issues/8) |

`v0.x` 阶段，每个 PR 都要先通过 DCO 和 Gate 1–4，再由维护者审阅批准，没有自动合入。

> [!TIP]
> **从 Fork 提 PR 之前**：
> 1. 所有提交都要带 DCO 签名（`git commit -s`）。
> 2. 确认 **base repository** 是 **`rattlex-org/rattlex` 的 `main`**，不是上游 `anthropics/rattle`。
> 3. 到 [`CONTRIBUTING.zh-CN.md`](./CONTRIBUTING.zh-CN.md#一你的-pr-适用哪条规则) 查一下你的改动要不要先提 RFC。代码、证明和新增定理都不用。

---

## 创立声明与上游对比

> 完整创立声明见 **[MANIFESTO.md](./MANIFESTO.md)**（[English](./MANIFESTO.en.md)）。

面对 AI 生成代码泛滥、人工审查与传统测试难以验证的现实，Rattle 给出了穿透至机器码字节的形式化证明范式；但原版明确不再维护，且在真实 `.rt` `library/heap` 实测中证实：对 `>= 1.50 MiB`（`1,532 KiB`）清零/未清零大块常驻交替分配会产生 `O(N)` VMA 碎片（每块一个映射），在经典 `vm.max_map_count = 65,530` 下约 65,520 块后分配可能失败，例如 `480 KiB` + `1,533 KiB` 时在 `62.89 GiB`，`8 MiB` 时约在 `512 GiB`；同时存在跨 `.so` FFI 必须 `proved = False`、以及 `rattle/library/os` / `std` 缺少安全只读 `mmap`、`O_DIRECT` 与编译器低精度类型封装等局限（上游 `x86-model/` 本身已包含 `mbind`、`mmap`、`VPDPBUSD`、`BF16`、`FP16` 与 `FP8` 模型）。

我们相信技术应当服务于人，而非成为限制人的工具。尊重真实的安全责任，不意味着可以将安全对齐的不足转嫁给守法的普通开发者，或借此抬高技术准入门槛、将前沿能力集中于少数大机构。RattleX 选择独立与全面开源，希望在有限资源与权限条件下，以可机器核验的工程成果证明个人与社区的能力，把个人创造沉淀为公共技术积累——**所有人共同服务一件事，而这件事反过来为所有人提供便利。**

| 维度 | 原版 `anthropics/rattle` | **RattleX（现状与路线图）** |
| :--- | :--- | :--- |
| **维护与协作状态** | 官方声明不维护、不接受 PR、未审计 | 社区持续维护、加密 `SPEC_LOCK` + `THEOREM_SIGNATURES.lock`、默认全审 `CODEOWNERS` 与 Proof-Gated CI |
| **信任与边界模型** | 全有或全无的封闭孤岛（`.so` FFI 须 `proved = False`） | **分层信任（Verified Core + Guarded Boundary）**：`SliceGuard` AnTT 模型、第一个带机器码 `verdict` 的程序，以及边界的 C/Python 原型 |
| **大内存与现代算力** | `>= 1.50 MiB` 交替常驻块产生 `O(N)` VMA 碎片（`max_map_count=65,530` 下约 65,520 块后分配可能失败）；`os`/`std` 缺安全 `mmap`/`O_DIRECT` 与 MIR 低精度类型 | 64 MiB 属性分区 Arena 池化（$O(W/S)$ 映射，VMA 数约缩小 64 倍）+ NUMA 亲和性（`v0.3`+）、只读 `mmap` SafeTensors（原型）、`O_DIRECT`（`P2-02`）及基于上游 `x86-model` 的 VNNI/低精度接线 |
| **公信力与多架构** | 单内核验证、硬绑定 x86-64 Linux | 双核（`judge` + `proved`，上游 Lean 证明未公开）+ 定理签名锁 CI + 真机差分测试 + `RFC-0001` 多架构接口 |

---

## 仓库目录与核心文档

- [`verified_libs/`](./verified_libs/)：双核 AnTT 形式化模块（`rattlex_core/`）、证明到机器码的程序（`slice_guard/`、`safetensors_check/`）与 Gate 3 C 参比测试套件（边界说明见 [`verified_libs/README.md`](./verified_libs/README.md)）
- [`prototypes/`](./prototypes/)：未形式化验证的实验原型（如 `ffi_guard_python_demo/` C RLE + Python `memoryview` 守卫边界原型；真实 `.rt` `rattle/examples/zlib` 绑定排入 `v0.3` 或以后）
- [`runtime/`](./runtime/)：大内存 Arena 堆（`arena_heap/`）、守卫 FFI C 头文件（`ffi_guard/`）与附带 LLVM-exception 的运行时代码
- [`tasks/`](./tasks/)：自包含原子微任务包（上下文 $\le$ 1,500 行、本地验证 `< 5` 秒；`NorthStar.spec`、`SPEC.spec`、`CONTEXT.md`、`verify_task.sh`）
- [`docs/UPSTREAM_AUDIT_BASELINE.md`](./docs/UPSTREAM_AUDIT_BASELINE.md)：上游 `rattle/`、`antt/`、`x86-model/` `U0-01` 机器盘点基线报告
- [`models/`](./models/)：系统调用迁移模型与真机内核差分模糊测试套件
- [`rattle/`](./rattle/)、[`antt/`](./antt/)、[`x86-model/`](./x86-model/)：上游编译器、立方类型论证明助手与形式化 x86-64 处理器模型
- 治理与规范：[`GOVERNANCE.zh-CN.md`](./GOVERNANCE.zh-CN.md)（[EN](./GOVERNANCE.md)） · [`MAINTAINERS.md`](./MAINTAINERS.md) · [`NORTH_STAR.md`](./NORTH_STAR.md) · [`BLUEPRINT.md`](./BLUEPRINT.md) · [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) · [`CONTRIBUTING.zh-CN.md`](./CONTRIBUTING.zh-CN.md)（[EN](./CONTRIBUTING.md)） · [`docs/DEVELOPING.md`](./docs/DEVELOPING.md) · [`docs/TASK_SLICING_GUIDE.md`](./docs/TASK_SLICING_GUIDE.md) · [`SUPPORT.md`](./SUPPORT.md) · [`SECURITY.md`](./SECURITY.md) · [`CODE_OF_CONDUCT.md`](./CODE_OF_CONDUCT.md) · [`CHANGELOG.md`](./CHANGELOG.md)

---

## 开源协议与声明

- 仓库主体遵循 **[Apache License 2.0](./LICENSE)**。
- 新增运行时与验证库组件（`runtime/`、`verified_libs/`）额外附加 **[LLVM Exception](./runtime/LLVM-EXCEPTION.txt)**（即 `Apache-2.0 WITH LLVM-exception`），确保下游商业闭源软件与 GPLv2 项目均无链接冲突。
- 上游版权归属、第三方声明与非官方隶属免责声明详见 **[`NOTICE`](./NOTICE)**。
