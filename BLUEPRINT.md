# RattleX 难题蓝图与阶段路线图（BLUEPRINT.md）

本文件以**有向无环依赖图（DAG）+ 原子任务表 + 版本发版硬门禁**的形式，把 [NORTH_STAR.md](./NORTH_STAR.md) 中的 v1.0 / v2.0 终局目标与 [GOVERNANCE.md](./GOVERNANCE.md) 中的上游合规吸收/审计双通道机制，拆解为社区与 AI Agent 可并行认领、逐个证明的可执行步骤。

---

## 一、验证分级定义（Verification Tiers）

每个节点都有明确的目标验证等级，并由 CI 强制守护（**绝不允许 Tier 2 节点退化降级**）：

- **Tier 0（契约冻结与原型跑通）**：接口 `.spec` 已冻结，参考 C/Python 原型可编译运行且通过压测/单测；允许显式登记在 `TRUST_LEDGER.md` 中的 `ASSUME_TODO(ASM-XXX)`（`--strict-tier2` CI 中禁止）。
- **Tier 0.5（独立数学模型验证）**：独立 `.antt` 数学模型在 AnTT 双核（`judge` + `proved`）与 `THEOREM_SIGNATURES.lock` 保护下零公理通过，但尚未与真实 `.rt` 源码或 MIR 机械精化连接。
- **Tier 1（源码与 MIR 层验证）**：真实 `.rt` 源码与 MIR 层契约已在 AnTT 双核（`judge` + `proved`）中完成证明，无空洞前置条件与新增未登记公理。
- **Tier 2（机器码闭环）**：端到端 `.rt` 机器码 `verdict` 通过 + 真机/内核差分模糊测试通过 + 双核验签通过 + **零临时债务**。

---

## 二、总体难题依赖图（Blueprint DAG：新特性主线 + 原版 Rattle 验证修复轨 Track U）

```mermaid
flowchart LR
    subgraph P0["Phase 0: 底座与审计基础设施"]
        P0_01["P0-01 合规 Fork 与基线构建"]
        P0_02["P0-02 四道证明门禁 CI 与假设扫描器"]
        P0_03["P0-03 目标机器抽象层 (RFC-0001)"]
        P0_04["P0-04 上游漏洞追踪与负向回归库 (贯穿全程)"]
    end

    subgraph TU["Track U: 原版 Rattle 语言核心验证与修复轨"]
        U0_01["U0-01 原版自举与全量未验证/漏洞基线摸底"]
        U1_01["U1-01 原版 stdlib 修复与首批 .rt 机器码 verdict"]
        U1_02["U1-02 AnTT/x86-model 双通道健全性持续审计"]
        U2_01["U2-01 编译器前端/MIR/代码生成受限解除"]
        U3_01["U3-01 原版遗留 TCB 清零与交叉审计"]
    end

    subgraph P1["Phase 1 -> v0.1 / v0.3+"]
        P1_01["P1-01 Arena/Slab >128 GiB 堆"]
        P1_02["P1-02 Tainted FFI (P1-02a: v0.1) 与 .so 守卫边界 (v0.3+)"]
        P1_03["P1-03 NUMA 透明性能提示建模"]
        V01["v0.1 发版门禁: .rt 前端差分 Fuzz + 首批高危上游消债"]
    end

    subgraph P2["Phase 2 -> v0.2 / v0.3+ (NS-1)"]
        P2_03a["P2-03a safetensors 文件头检查器 (v0.2)"]
        P2_01["P2-01 只读不可变 mmap 建模"]
        P2_02["P2-02 页对齐 O_DIRECT 同步读建模"]
        P2_03["P2-03 验证 safetensors 加载器"]
        V02["v0.2 发版门禁: .rt 前端差分 Fuzz + 第二批上游消债"]
    end

    subgraph P3["Phase 3 -> v0.3 (NS-2)"]
        P3_01["P3-01 参数化 f16/bf16/fp8 与误差界"]
        P3_02["P3-02 VNNI/SIMD 建模 + 硬件差分"]
        P3_03["P3-03 翻译验证管线 + 量化 GEMM 核"]
        V03["v0.3 发版门禁: .rt 前端差分 Fuzz + 第三批上游消债"]
    end

    subgraph P4["Phase 4 -> v1.0"]
        P4_01["P4-01 独立第三校验核与极简证明导出"]
        P4_02["P4-02 TCB 审计清零 + 撤销 Admin Bypass (v1.0)"]
    end

    subgraph P5["Phase 5 -> v2.0 (NS-3)"]
        P5_01["P5-01 ARM64 / RISC-V 目标机器模型"]
        P5_02["P5-02 Host-Device 契约 + PTX/SPIR-V 验证 (v2.0)"]
    end

    P0_01 --> P0_02
    P0_01 --> P0_03
    P0_02 --> P0_04
    P0_01 --> U0_01
    P0_04 --> U0_01
    P0_04 --> U1_02

    P0_02 --> P1_01
    P0_02 --> P1_02
    P0_02 --> P1_03

    U0_01 --> U1_01
    P1_01 --> U1_01
    U0_01 --> V01
    U1_02 --> V01
    P1_02 --> V01

    V01 --> P2_03a
    V01 --> P2_01
    V01 --> P2_02
    V01 --> U2_01
    P2_03a --> P2_03
    P2_01 --> P2_03
    P2_02 --> P2_03
    U2_01 --> P2_03
    P2_03a --> V02
    U1_02 --> V02

    V02 --> P3_01
    V02 --> P3_02
    U2_01 --> P3_03
    P3_01 --> P3_03
    P3_02 --> P3_03
    P1_02 --> P3_03
    P3_03 --> V03
    U1_02 --> V03

    V03 --> P4_01
    V03 --> U3_01
    P4_01 --> P4_02
    U3_01 --> P4_02
    P1_03 --> P4_02
    U1_01 --> P4_02
    P2_03 --> P4_02

    P4_02 --> P5_01
    P4_02 --> P5_02
    P0_03 --> P5_01
    P0_03 --> P5_02
```

---

## 三、小版本发版前置硬检查项（把上游审计压力平摊到每个小版本）

为避免把原版 Rattle 的编译器与形式化健全性债务全部堆积到 `P4-02 (v1.0)` 集中爆发，**`v0.1`、`v0.2`、`v0.3` 三个里程碑发版前均强制执行以下两条硬检查项**（缺一不可打正式版本标签）：

1. **增量 `.rt` 前端差分 Fuzz 门禁**：针对本阶段新落地或改动的全部 `.rt` 模块，运行一轮面向 Rattle 前端（词法/解析/类型检查/MIR 降级/契约导出）的定向差分 Fuzz 与边界变异测试；凡发现可复现崩溃或健全性异常，按 [GOVERNANCE.md](./GOVERNANCE.md) 原则三立即登记通道 A 负向用例并阻断发版。CI 不运行这一项，由维护者发版前手动执行：[`fuzz_slice_guard_frontend.py`](./scripts/fuzz_slice_guard_frontend.py) 和 [`fuzz_safetensors_check_frontend.py`](./scripts/fuzz_safetensors_check_frontend.py) 查崩溃与契约/语义逃逸，后者还列出程序自带测试从未跑到的分支，[`compare_front_end.py`](./scripts/compare_front_end.py) 与 `rustc` 对拍查前端误读。
2. **上游高危已知缺陷分批消债**：每个小版本发版前，必须从 `P0-04` 长期 Tracking Issue 与 [`tests/soundness_regressions/known_fail/`](./tests/soundness_regressions/) 中**彻底清掉一批（按当期 Milestone 划定的）高危原版 Rattle/AnTT/`x86-model` 已知缺陷**，通过通道 B（回归迁入 `fixed/` 转绿 + 双核证明 + 核心维护者语义复核）闭环后再发版。

---

## 四、分阶段原子任务看板

### Phase 0：合规底座、门禁、抽象边界与上游回归库（`v0.1-alpha` 基线）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 文档/规格入口 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P0-01` | Fork `anthropics/rattle` (`3237c149`)、治理建账、基线冷/增量自举与编译器 307/307 证明测试验收 | 无 | `Done (af61b0992 Cold === Inc 2f959390... + 307/307 Compiler Proofs + 289/289 Errors + 13/13 antt-facade PASS)`（编译器本体判定只到 MIR，且以 141 条 AnTT 接口公理为条件） | 基线 | [NOTICE](./NOTICE) · [RFC-0006](./rfcs/0006-new-compiler-for-gate-4.md) · [审计记录](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md) · [Issue #2](https://github.com/rattlex-org/rattlex/issues/2) |
| `P0-02` | 上线 Proof-Gated CI 门禁（默认全审 `CODEOWNERS`、`SPEC_LOCK`、双核签名锁+禁未登记定理、隔离 Python + 禁 `.cargo/config*`、全套 Gate 3、检查机器码 `verdict` 的 Gate 4 及其双核复查） | `P0-01` | `Done`（CI 中 Gate 4 约 10 分钟，双核复查另约 15 分钟） | 基础设施 | [proof-gate.yml](./.github/workflows/proof-gate.yml) · [PR #1](https://github.com/rattlex-org/rattlex/pull/1) |
| `P0-03` | 落地目标机器抽象接口（Target Machine Interface）架构边界 | `P0-01` | `RFC Draft`（`v0.2` 没有任务用到它，暂不定稿） | 架构 | [rfcs/0001-target-machine-interface.md](./rfcs/0001-target-machine-interface.md) |
| **`P0-04`** | **上游漏洞追踪与前端/AnTT 负向回归库（贯穿 `v0.1`–`v1.0`）** | `P0-02` | `Active (Pinned #11; #1446/#1451/#1452 已修; PR #28 引入 12 项 AnTT 修复; PR #31 + RFC-0006 闭环 KD-007; PR #43 引入 7 项 AnTT 修复; RFC-0008 更换 v0.2 编译器并关闭 KD-008 的 8/10 + 根级 pub const)` | 基础设施 | [Issue #11](https://github.com/rattlex-org/rattlex/issues/11) · [tests/soundness_regressions/](./tests/soundness_regressions/) |

### Track U：原版 Rattle 语言核心验证与修复轨（贯穿 `v0.1` → `v1.0`）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标里程碑 | 说明与入口 |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **`U0-01`** | **原版全量自举摸底与未验证清查报告**：扫描上游 `rattle/`、`antt/`、`x86-model/` 中所有 `proved = False`、`--unproved`、未审公理与编译缺口并登记进 `TRUST_LEDGER.md` | `P0-01`, `P0-04` | `Done`（见 [UPSTREAM_AUDIT_BASELINE.md](./docs/UPSTREAM_AUDIT_BASELINE.md)） | `v0.1` | [Issue #12](https://github.com/rattlex-org/rattlex/issues/12) · [基线报告](./docs/UPSTREAM_AUDIT_BASELINE.md) · [Issue #11](https://github.com/rattlex-org/rattlex/issues/11) |
| **`U1-01`** | **原版标准库（`rattle/library/`）缺陷修复与后续 `.rt` 机器码 `verdict`**：针对 `alloc.rt` `>= 1.50 MiB` 交替块 VMA 碎片及 `core`/`heap`/`io` 脆弱路径落地端到端机器码证明 | `U0-01`, `P1-01` | `Open`（顺延，见下方 `v0.2` 的范围） | `v0.3`+ | [Issue #3](https://github.com/rattlex-org/rattlex/issues/3) · `rattle/library/heap/src/alloc.rt` |
| **`U1-02`** | **AnTT 内核与 `x86-model` 双通道健全性持续审计修复**：按 `GOVERNANCE.md` 原则三，承接社区独立审计 MRE → `known_fail/` → 通道 B 证明与语义复核 → `fixed/` | `P0-04` | `Active (Ongoing)` | `v0.1`–`v1.0` | [Issue #13](https://github.com/rattlex-org/rattlex/issues/13) · [Issue #11](https://github.com/rattlex-org/rattlex/issues/11) · [tests/soundness_regressions/](./tests/soundness_regressions/) |
| **`U2-01`** | **原版编译器前端 / MIR / 代码生成受限解除**：打通低精度类型、VNNI 指令生成限制、只读 `mmap` 与 `Tainted<T>` 守卫在 `.rt` 编译与证明管线中的原生支持 | `v0.1` | `Open`（`v0.2` 只清缺陷，不解除限制） | `v0.3`+ | [Issue #14](https://github.com/rattlex-org/rattlex/issues/14) · 支撑 `P1–P3` 全面跃迁至 `.rt` 机器码 `verdict` |
| **`U3-01`** | **原版遗留 TCB 清零与全链路交叉审计收口** | `v0.3` | `Planned` | `v1.0` | 协同 `P4-01`/`P4-02` 摘除“未审计研究预览”标签 |

### Phase 1：工程止血与首个 `.rt` 机器码闭环（`v0.1` 收敛交付 + 重型编译器改造顺延）

> **上游复用原则（禁止重复造轮子）**：经核查上游源码，`x86-model/` **已内置** `mbind`/`set_mempolicy`（`X86User/Linux/Mm/Mlock`）、`mmap`（`X86User/Linux/Mm/Mmap`）、`VPDPBUSD`/`BF16`/`FP16`/`FP8` 语义（`X86/Arith/{Fp8,Convert,Matrix}`）以及 `x86-64-v4+vnni` 内联 `asm fn` 支持。Phase 1–3 不重复建模已有指令/系统调用，集中攻克上游真正缺失的 **`rattle/library/os`、`Executable.antt` 白名单、带 `verdict` 的 `.so` FFI 导出、`std` `O_DIRECT`/`mmap` 与大块堆池化**。**第一条端到端双核 `Tier 2` 机器码程序是 `SliceGuard`（`P1-02a`）**，见 [RFC-0005](./rfcs/0005-machine-code-gate.md) 与 [双核复查记录](./docs/audit_logs/2026-12-25-recheck-with-both-kernels.md)。
>
> **`v0.1` 里程碑收敛说明（2026-12-25）**：`v0.1.0` 聚焦交付**四道加固门禁 + 上游 `U0-01` 摸底 + 首批上游 AnTT/编译器健全性修复与单趟冷/增量自举（`RFC-0006`）+ 首个真 `Tier 2` 程序 `slice_guard`**。涉及重写 5,025 行验证堆（`P1-01`/`U1-01`）、新增 `.so` 自动包装编译器 Pass（`P1-02b`）以及修改 `rattle/logic/linux/calls` 放开 `mbind`（`P1-03`）的重型改造，统一清晰排入 **`v0.2`**，避免 `v0.1` 无限期拖延。
>
> **`v0.2` 的范围（2026-12-28）**：`v0.2` 只做两件事。
>
> 1. **第二个 `Tier 2` 程序 `safetensors_check`**（`P2-03a`，[RFC-0007](./rfcs/0007-safetensors-header-check.md)）：检查 `safetensors` 文件的文件头。
> 2. **清掉第二批高危缺陷**：引入 AnTT 的 7 项修复，修好 `KD-008`，自举一次并更换 Gate 4 的编译器（[RFC-0008](./rfcs/0008-v0-2-compiler-for-gate-4.md)）。
>
> 另有两件小事：发版检查扩到 `safetensors_check`，并检查有没有分支从未跑到；用一天摸清放开文件映射（`P2-01`）要改多少证明，结果不影响发版。
>
> 上一段排入 `v0.2` 的三项改造（`P1-01`/`U1-01`、`P1-02b`、`P1-03`），连同 `P2-01`、`P2-02` 和 `P2-03` 的其余部分，**一律顺延到 `v0.3` 或以后**。它们都是 [NORTH_STAR](./NORTH_STAR.md) 对 `v1.0` 的要求，所以在依赖图里连到 `P4-02`。顺延的原因：Linux 模型目前不允许文件映射，放开它要改动编译器自带的逻辑，工作量还没有估清；堆的碎片是上游有意的取舍，也还没有真实程序受影响，需要时可以先[调高映射上限](./blueprint/phase1/P1-01-arena-heap.md#11-遇到上限时怎么办)。

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标里程碑 / 等级 | 任务包与切片目录 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P1-01` | 大块连续 Arena/Slab 堆改造（已完成 17 组真实 `.rt` `library/heap` VMA 实测，确认 `O(N)` 碎片：`65,530` 上限下约 65,520 块后分配可能失败；下一步确定最小补丁或 64 MiB 属性分区 $O(W/S)$ 区段池方案） | `P0-02` | `In Progress (Tier 0.5/0 + Real .rt Probe Done; .rt 堆改造顺延)` | `v0.3`+ · Tier 0.5 $\rightarrow$ Tier 2 | [P1-01-arena-heap.md](./blueprint/phase1/P1-01-arena-heap.md) · [4 个切片](./tasks/P1-01-arena-heap/README.md) · [Issue #3](https://github.com/rattlex-org/rattlex/issues/3) |
| `P1-02` | 污点边界类型与 `.so` 自动守卫包装器（**首个 `Tier 2` `.rt` 程序：[`slice_guard`](./verified_libs/slice_guard/)**） | `P0-02` | `P1-02a 程序已达 Tier 2` + `Tier 0.5 AnTT + Tier 0 C/Py Done`（`P1-02b` `.so` 包装 Pass 顺延） | `P1-02a: v0.1 (Tier 2)` · `P1-02b: v0.3+` | [P1-02-ffi-guard.md](./blueprint/phase1/P1-02-ffi-guard.md) · [3 个切片](./tasks/P1-02-ffi-guard/README.md) · [Issues #4/#5](https://github.com/rattlex-org/rattlex/issues) |
| `P1-03` | NUMA 亲和性运行时接线（复用上游 `X86User.Linux.Mm.Mlock.mbind`，打通 `rattle/logic/linux/calls` 与 `rattle/library/os`） | `P0-02` | `In Progress (Tier 0.5/0 Done; 因 Calls.antt 禁 mbind，.rt 接线顺延)` | `v0.3`+ · Tier 2 | [P1-03-numa-hints.md](./blueprint/phase1/P1-03-numa-hints.md) · [2 个切片](./tasks/P1-03-numa-hints/README.md) |
| **`v0.1` 发版门禁** | 对 `slice_guard` 执行 `.rt` 前端/变异测试 + 清零首批高危上游 AnTT/编译器缺陷 + `RFC-0006` 新编译器冷/增量自举验收 | `P0-02/04`, `U0-01`, `U1-02`, `P1-02a` | `Done`（首批为维护者划定的 20 项，`KD-006`、`KD-008` 顺延至 `v0.2`+；见 [RFC-0006](./rfcs/0006-new-compiler-for-gate-4.md) 与 [前端检查及首批缺陷清单](./docs/audit_logs/2026-12-26-v0-1-frontend-mutation-fuzz.md)） | `v0.1` · Tier 2 | [GOVERNANCE.md](./GOVERNANCE.md) · `P0-04` Tracker · [UPSTREAM_AUDIT_BASELINE.md](./docs/UPSTREAM_AUDIT_BASELINE.md) |

### Phase 2：最小安全 OS 子集与零拷贝权重加载（`v0.2` 起，`NS-1`）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 核心参考设计与入口 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`P2-03a`** | **`safetensors` 文件头检查器**：从标准输入读一个文件，判断文件头写得对不对，张量是否恰好铺满数据区 | `v0.1` | `Done`（程序已达 Tier 2，随 `v0.2` 发布） | Tier 2 | [safetensors_check](./verified_libs/safetensors_check/) · [RFC-0007](./rfcs/0007-safetensors-header-check.md) · [切片](./tasks/P2-03-safetensors/README.md) |
| `P2-01` | 只读不可变 `mmap` 标准库接线（复用上游 `X86User/Linux/Mm/Mmap`，补齐 `rattle/library/std` 安全封装） | `v0.1` | `In Progress (Tier 0.5/0 Done; .rt 顺延到 v0.3+)` | Tier 2 | [SafeTensors.antt](./verified_libs/rattlex_core/src/SafeTensors.antt) + `ASM-002` |
| `P2-02` | 页对齐同步 `O_DIRECT` 块读取抽象与 `std/os/unix.rt` 限制解除 | `v0.1` | `Open`（顺延到 `v0.3`+） | Tier 2 | MIT `FSCQ` · [Issue #6](https://github.com/rattlex-org/rattlex/issues/6) |
| `P2-03` | 端到端机器码级验证的零拷贝 `safetensors` 权重加载器 | `P2-03a`, `P2-01`, `P2-02`, `U2-01` | `In Progress (Tier 0.5/0 Done; .rt 顺延到 v0.3+)` | Tier 2 | [SafeTensors.antt](./verified_libs/rattlex_core/src/SafeTensors.antt) · [test_safetensors_mmap.c](./verified_libs/safetensors/test_safetensors_mmap.c) |
| **`v0.2` 发版门禁** | 对 `v0.2` 新增的 `.rt` 模块（`safetensors_check`）执行前端差分 Fuzz，并检查分支覆盖 + 清零第二批高危上游已知缺陷（AnTT 的 7 项修复和 `KD-008`） | `P2-03a`, `P0-04`, `U1-02` | `Done`（`KD-008` 的 12 种写法中，编译器拒绝 10 种，其余 2 种由 Gate 1/4 拒绝；见 [发版检查记录](./docs/audit_logs/2026-12-31-v0-2-front-end-checks.md)） | Tier 2 | [GOVERNANCE.md](./GOVERNANCE.md) · `P0-04` Tracker |

### Phase 3：低精度量化、VNNI 运行时接线与翻译验证（目标 `v0.3` / `NS-2`）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 核心参考设计与入口 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P3-01` | 编译器前端/MIR `f16`/`bf16`/`fp8` 类型与误差上界契约（复用上游 `X86/Arith/{Fp8,Convert}` 模型） | `v0.2` | `In Progress (Tier 0.5/0 Partial; 编译器前端 Open)` | Tier 0.5 $\rightarrow$ Tier 2 | [QuantMath.antt](./verified_libs/rattlex_core/src/QuantMath.antt) · [Issue #7](https://github.com/rattlex-org/rattlex/issues/7) |
| `P3-02` | 基于上游既有 `VPDPBUSD`/`VDPBF16PS` 语义构建可验证量化内建核与真机差分测试 | `v0.2` | `In Progress (Tier 0.5/0 Done; .rt asm fn 接线 Open)` | Tier 2 | [test_quant_vnni_diff.c](./verified_libs/quant_kernels/test_quant_vnni_diff.c) · [Issue #8](https://github.com/rattlex-org/rattlex/issues/8) |
| `P3-03` | 逐次翻译验证管线 + PyTorch 可调用量化 GEMM 微内核 | `P3-01`, `P3-02`, `P1-02`, `U2-01` | `Planned` | Tier 2 | `CompCert`/`Alive2` + `Jasmin`/`HACL*` |
| **`v0.3` 发版门禁** | 对 `v0.3` 新增 `.rt` 数值/SIMD 模块执行前端差分 Fuzz + 清零第三批高危上游已知缺陷 | `P3-01/02/03`, `U2-01` | `Release Gate` | Tier 2 | [GOVERNANCE.md](./GOVERNANCE.md) · `P0-04` Tracker |

### Phase 4：独立第三校验核与生产级 TCB 审计收口（目标 `v1.0`）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 核心参考设计与入口 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P4-01` | 极简证明项导出格式 + 独立第三校验内核（完全独立实现） | `v0.3` | `Open` | Tier 2 | `lean4lean`/`nanoda` · [Issue #9](https://github.com/rattlex-org/rattlex/issues/9) |
| `P4-02` | `TRUST_LEDGER.md` 债务清零 + 撤销 Admin Bypass + 公开第三方审计赏金 | `P4-01`, `U3-01` | `Planned` | Tier 2 | `seL4` / `CakeML` · [GOVERNANCE.md](./GOVERNANCE.md) |

### Phase 5：真正的多机器与异构验证（目标 `v2.0` / `NS-3`）

> 根据 [GOVERNANCE.md](./GOVERNANCE.md) 原则二与原则四，`v2.0` 正式发布后，Non-Goals 硬冻结自动解除，后续方向交由社区 RFC 共识治理。

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 核心参考设计 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P5-01` | ARM64（NEON/SVE）与 RISC-V（RVV）机器模型及后端 | `P4-02`, `P0-03` | `Future` | Tier 2 | `Sail` |
| `P5-02` | Host-Device 协处理器契约 + PTX/SPIR-V GPU Kernel 验证后端 | `P4-02`, `P0-03` | `Future` | Tier 2 | `GPUVerify`/`Faial` + `MLIR` |

---

## 五、认领流程

1. 从看板或 [GitHub Milestones](https://github.com/rattlex-org/rattlex/milestones) 中选择状态为 `Open` 的任务，阅读对应任务包文档；
2. 若提交外部独立审计发现，请先阅读 [GOVERNANCE.md](./GOVERNANCE.md) 原则三并附带最小可复现反例（MRE）提交至 `P0-04` Tracking Issue（未公开高危漏洞请走 [SECURITY.md](./SECURITY.md) 私密渠道）；
3. 严禁私自修改已冻结契约，按照 [CONTRIBUTING.md](./CONTRIBUTING.md) 提交带 DCO 签名的 PR。
