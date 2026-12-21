# RattleX

> **Many Machines. One Contract. Verified by Design.**

**RattleX** 是基于 Anthropic 开源研究预览项目 [`anthropics/rattle`](https://github.com/anthropics/rattle)（Apache-2.0，基线提交 `3237c149`）建立的**独立社区演进分支（Community Fork）**。

我们完整继承原版 Rattle 最核心的技术突破——**类 Rust 系统编程体验 + AnTT 立方类型论证明助手 + 端到端穿透至机器码字节的形式化验证 + 原生面向 AI Agent 协作的极速反馈闭环**——并致力于将其从“封闭单进程研究预览版”推进为**可审计、支持大内存与现代量化算力、可无缝嵌入现有生态、面向多架构演进的工业级高保障系统语言**。

---

## 创立声明：为什么需要 RattleX？

> 完整声明见 **[MANIFESTO.md](./MANIFESTO.md)**（[English](./MANIFESTO.en.md)）。

Rattle 提出了一套极具意义的结构：面对 AI 生成代码泛滥、人工审查与传统测试难以验证的现实难题，它尝试用数学契约和机器码级证明重建底层软件的可信度。

然而，原版 Rattle **缺乏持续维护、部分核心愿景尚未完成独立验证与审计、且当前适用范围过于狭隘**，说明它必须继续向前演进。与此同时，当商业公司不断收紧普通开发者接触前沿智能与模型训练基础设施的边界时，开源社区必须保有属于自己的、中立且过硬的底层工具，并用可被机器核验的工程成果证明社区自身的能力。

RattleX 全部内容完全开源，公开每一条假设，以机器证明与真机测试为客观门禁。**所有人共同服务一件事，而这件事反过来为所有人提供便利。** 欢迎直接前往 [BLUEPRINT.md](./BLUEPRINT.md) 认领任务节点，或参与审计 [TRUST_LEDGER.md](./TRUST_LEDGER.md)。

---

## 与原版 Rattle 的关系与核心区别

RattleX 明确承认继承自 `anthropics/rattle`，但与原版存在四个本质定位差异：

| 维度 | 原版 `anthropics/rattle` | `RattleX` |
| :--- | :--- | :--- |
| **维护与协作状态** | 官方声明不维护、不接受 PR、未审计 | 社区持续维护、全开源治理、双轨 Proof-Gated CI 协作 |
| **信任与边界模型** | 全有或全无的封闭孤岛（跨 FFI 即 `--unproved`） | **分层信任（Verified Core + Guarded Boundary）**：污点类型 + 自动守卫 `.so` |
| **大内存与现代算力** | 受限于约 64 GiB VMA 碎片、缺只读 `mmap`/低精度/VNNI | Arena 堆分配器、只读 `mmap`、`O_DIRECT`、参数化 `f16`/`bf16`/`fp8` 与 VNNI 微内核 |
| **公信力与多架构** | 单内核验证、硬绑定 x86-64 Linux | 双核交叉验签 + 真机差分模糊测试 + 预留多 CPU / GPU 目标机器抽象 |

---

## 核心治理与蓝图文档

本项目采用**“以终为始 + 蓝图依赖图（Blueprint DAG）+ 机器证明门禁”**推进，所有设计与进度完全透明：

- **[MANIFESTO.md](./MANIFESTO.md)** / **[MANIFESTO.en.md](./MANIFESTO.en.md)**：RattleX 创立声明与开源精神宣言（中英双语）。
- **[docs/UPSTREAM_RATTLE_README.md](./docs/UPSTREAM_RATTLE_README.md)**：上游原版 `anthropics/rattle` 说明文档归档（源码位于 [`rattle/`](./rattle/)、[`antt/`](./antt/)、[`x86-model/`](./x86-model/)）。
- **[NORTH_STAR.md](./NORTH_STAR.md)**：v1.0 与 v2.0 的最终改进目标、量化验收标准（`NS-1` / `NS-2` / `NS-3`）与明确的 Non-Goals。
- **[BLUEPRINT.md](./BLUEPRINT.md)**：Verification Tiers（分级验证机制）、难题依赖图、Phase 0–Phase 5 阶段拆解及原子任务认领表。
- **[docs/TASK_SLICING_GUIDE.md](./docs/TASK_SLICING_GUIDE.md)**：5 小时 \$20 AI 套餐微任务切分标准、零探索启动包规范与协议兼容起步库清单（示范包见 [`tasks/P1-01-arena-heap/`](./tasks/P1-01-arena-heap/)）。
- **[TRUST_LEDGER.md](./TRUST_LEDGER.md)** & **[SPEC_LOCK.sha256](./SPEC_LOCK.sha256)**：公开可信计算基（TCB）清单、所有显式外部假设（`ASM-*`）与防篡改冻结契约哈希锁。
- **[CONTRIBUTING.md](./CONTRIBUTING.md)**：Spec RFC 与 Proof PR 双轨审批制度、DCO 要求、四道 CI 证明门禁与 AI Agent 协作规范。
- **[rfcs/0001-target-machine-interface.md](./rfcs/0001-target-machine-interface.md)**：从 Phase 0 开始预留的跨机器抽象层设计，防止 v1.0 形成架构债。
- **[skills/rattlex/SKILL.md](./skills/rattlex/SKILL.md)**：面向 AI Coding Agents（Claude / Gemini / Codex 等）的 RattleX 蓝图节点开发与证明约束指引。

---

## 阶段路线图速览

- **Phase 0（当前）**：合规 Fork、证明门禁 CI、假设扫描器与目标机器抽象层 RFC。
- **Phase 1（`v0.1`）**：大块 Arena 堆（突破 64 GiB 瓶颈）+ 污点类型与 Python 守卫 `.so` + NUMA 透明提示。
- **Phase 2（`v0.2` / NS-1）**：只读 `mmap` + 对齐 `O_DIRECT` $\rightarrow$ 经机器码级验证的零拷贝 `safetensors` 权重加载器。
- **Phase 3（`v0.3` / NS-2）**：参数化 `f16`/`bf16`/`fp8` 误差界 + `x86-model` VNNI 真机差分测试 + 翻译验证量化 GEMM 微内核。
- **Phase 4（`v1.0`）**：独立第二证明校验内核（双核验签）+ `TRUST_LEDGER.md` 审计清零，正式达到生产级公信力。
- **Phase 5（`v2.0` / NS-3）**：ARM64 / RISC-V 模型 + Host-Device 契约与 PTX / SPIR-V GPU Kernel 验证后端。

---

## 快速参与（人类贡献者 & AI Agent）

1. 查看 [BLUEPRINT.md](./BLUEPRINT.md) 中状态为 `Open` 的 Phase 1 原子任务包（位于 [`blueprint/phase1/`](./blueprint/phase1/)）。
2. 阅读 [CONTRIBUTING.md](./CONTRIBUTING.md) 与 [skills/rattlex/SKILL.md](./skills/rattlex/SKILL.md)。
3. 本地运行证明、冻结契约哈希锁与假设门禁检查：
   ```bash
   python3 scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root .
   ```
4. 提交带 DCO 签名（`git commit -s`）的 PR，通过 CI 四道门禁即可快速合入。

---

## 开源协议与声明

- 本仓库主体遵循 **[Apache License 2.0](./LICENSE)**。
- 静态链接进用户目标二进制文件的运行时与标准库组件（`runtime/`、`verified_libs/`）额外附加 **[LLVM Exception](./runtime/LLVM-EXCEPTION.txt)**（即 `Apache-2.0 WITH LLVM-exception`），确保用户使用 RattleX 编译出的闭源商业软件或 GPLv2 开源项目均无链接协议冲突。
- 上游版权归属与独立分支免责声明详见 [NOTICE](./NOTICE)。
