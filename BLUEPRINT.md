# RattleX 难题蓝图与阶段路线图（BLUEPRINT.md）

本文件以**有向无环依赖图（DAG）+ 原子任务表**的形式，把 [NORTH_STAR.md](./NORTH_STAR.md) 中的 v1.0 / v2.0 终局目标拆解为社区与 AI Agent 可并行认领、逐个证明的可执行步骤。

---

## 一、验证分级定义（Verification Tiers）

每个节点都有明确的目标验证等级，并由 CI 强制守护（**绝不允许 Tier 2 节点退化降级**）：

- **Tier 0（契约冻结与跑通）**：接口 `.spec` 已冻结，工程可编译运行且通过压测/单测；允许显式登记在 `TRUST_LEDGER.md` 中的 `ASSUME_TODO(ASM-XXX)`。
- **Tier 1（逻辑与 MIR 验证）**：源码与 MIR 层契约已在 AnTT 中完成证明，无空洞前置条件与新增未登记公理。
- **Tier 2（机器码闭环）**：端到端机器码证明通过 + 真机/内核差分模糊测试通过 + 双核验签通过（Phase 4 启用）+ **零临时债务**。

---

## 二、总体难题依赖图（Blueprint DAG）

```mermaid
flowchart LR
    P0_01["P0-01 合规 Fork 与基线构建"]
    P0_02["P0-02 证明门禁 CI 与假设扫描器"]
    P0_03["P0-03 目标机器抽象层 (RFC-0001)"]

    P1_01["P1-01 Arena/Slab 大内存堆分配器"]
    P1_02["P1-02 污点类型与 .so 守卫边界"]
    P1_03["P1-03 NUMA 透明性能提示建模"]
    V01["发布 v0.1: >128 GiB 堆 + Python 可调用验证 zlib"]

    P2_01["P2-01 只读不可变 mmap 建模"]
    P2_02["P2-02 页对齐 O_DIRECT 同步读建模"]
    P2_03["P2-03 验证 safetensors 加载器 (NS-1)"]

    P3_01["P3-01 参数化 f16/bf16/fp8 与误差界"]
    P3_02["P3-02 VNNI/SIMD 建模 + XED 差分测试"]
    P3_03["P3-03 翻译验证管线 + 量化 GEMM 核 (NS-2)"]

    P4_01["P4-01 极简证明导出 + 独立第二校验核"]
    P4_02["P4-02 TCB 审计与信任账本清零 (v1.0)"]

    P5_01["P5-01 ARM64 / RISC-V 目标机器模型"]
    P5_02["P5-02 Host-Device 契约 + PTX/SPIR-V 验证 (v2.0)"]

    P0_01 --> P0_02
    P0_01 --> P0_03

    P0_02 --> P1_01
    P0_02 --> P1_02
    P0_02 --> P1_03
    P0_03 --> P1_01
    P0_03 --> P1_02

    P1_01 --> V01
    P1_02 --> V01
    P1_03 --> V01

    P1_01 --> P2_01
    P1_01 --> P2_02
    P2_01 --> P2_03
    P2_02 --> P2_03
    P1_03 --> P2_03

    P0_03 --> P3_01
    P0_03 --> P3_02
    P3_01 --> P3_03
    P3_02 --> P3_03
    P1_02 --> P3_03

    P2_03 --> P4_01
    P3_03 --> P4_01
    P4_01 --> P4_02

    P4_02 --> P5_01
    P4_02 --> P5_02
```

---

## 三、分阶段原子任务看板

### Phase 0：合规底座、门禁与抽象边界（v0.0）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 文档/规格入口 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P0-01` | Fork `anthropics/rattle` (`3237c149`) 并复现基线构建与 `zlib` 验证 | 无 | `In Progress` | 基线 | [NOTICE](./NOTICE) |
| `P0-02` | 上线四道 Proof-Gated CI 门禁与假设/公理防偷渡扫描器 | `P0-01` | `Ready` | 基础设施 | [scripts/check_assumptions.py](./scripts/check_assumptions.py) |
| `P0-03` | 落地目标机器抽象接口（Target Machine Interface）架构边界 | `P0-01` | `RFC Draft` | 架构 | [rfcs/0001-target-machine-interface.md](./rfcs/0001-target-machine-interface.md) |

### Phase 1：工程止血与首个破圈里程碑（目标 `v0.1`）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 任务包与 5h 切片目录 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P1-01` | 大块连续 Arena/Slab 堆分配器（彻底消除 64 GiB VMA 耗尽） | `P0-02`, `P0-03` | `Open` | Tier 0 $\rightarrow$ Tier 2 | [P1-01-arena-heap.md](./blueprint/phase1/P1-01-arena-heap.md) · [4 个 5h 切片](./tasks/P1-01-arena-heap/README.md) |
| `P1-02` | 污点边界类型与 `.so` 自动守卫包装器（Python 安全调用验证核心） | `P0-02`, `P0-03` | `Open` | Tier 0 $\rightarrow$ Tier 2 | [P1-02-ffi-guard.md](./blueprint/phase1/P1-02-ffi-guard.md) · [3 个 5h 切片](./tasks/P1-02-ffi-guard/README.md) |
| `P1-03` | NUMA 亲和性系统调用语义透明化（`mbind`/`set_mempolicy`） | `P0-02` | `Open` | Tier 2 | [P1-03-numa-hints.md](./blueprint/phase1/P1-03-numa-hints.md) · [2 个 5h 切片](./tasks/P1-03-numa-hints/README.md) |

### Phase 2：最小安全 OS 子集与零拷贝权重加载（目标 `v0.2` / `NS-1`）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 核心参考设计 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P2-01` | 只读不可变 `mmap` 形式化语义建模 + 真机内核差分测试 | `P1-01` | `In Progress (Gate 2+3)` | Tier 2 | [SafeTensors.antt](./verified_libs/rattlex_core/src/SafeTensors.antt) + `ASM-002` |
| `P2-02` | 页对齐同步 `O_DIRECT` 块读取抽象建模 | `P1-01` | `Planned` | Tier 2 | MIT `FSCQ` |
| `P2-03` | 端到端机器码级验证的零拷贝 `safetensors` 权重加载器 | `P2-01`, `P2-02`, `P1-03` | `In Progress (Gate 2+3)` | Tier 2 | [SafeTensors.antt](./verified_libs/rattlex_core/src/SafeTensors.antt) · [test_safetensors_mmap.c](./verified_libs/safetensors/test_safetensors_mmap.c) |

### Phase 3：低精度量化、VNNI 硬件建模与翻译验证（目标 `v0.3` / `NS-2`）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 核心参考设计 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P3-01` | 参数化 `f16`/`bf16`/`fp8` 浮点模型与误差上界契约 | `P0-03` | `In Progress (Gate 2+3)` | Tier 1 $\rightarrow$ Tier 2 | [QuantMath.antt](./verified_libs/rattlex_core/src/QuantMath.antt)（`Flocq` 启发） |
| `P3-02` | `x86-model` AVX-512/VNNI (`vpdpbusd`) 扩充 + 真机差分测试 | `P0-03` | `In Progress (Gate 2+3)` | Tier 2 | [QuantMath.antt](./verified_libs/rattlex_core/src/QuantMath.antt) · [test_quant_vnni_diff.c](./verified_libs/quant_kernels/test_quant_vnni_diff.c) |
| `P3-03` | 逐次翻译验证管线 + PyTorch 可调用量化 GEMM 微内核 | `P3-01`, `P3-02`, `P1-02` | `Planned` | Tier 2 | `CompCert`/`Alive2` + `Jasmin`/`HACL*` |

### Phase 4：双核交叉验证与生产级 TCB 审计（目标 `v1.0`）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 核心参考设计 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P4-01` | 极简证明项导出格式 + 独立第二校验内核（双核验签） | `P2-03`, `P3-03` | `Planned` | Tier 2 | `lean4lean`/`nanoda` + `Metamath` |
| `P4-02` | `TRUST_LEDGER.md` 债务清零 + 公开第三方审计赏金 | `P4-01` | `Planned` | Tier 2 | `seL4` / `CakeML` |

### Phase 5：真正的多机器与异构验证（目标 `v2.0` / `NS-3`）

| 任务 ID | 任务名称 | 前置依赖 | 当前状态 | 目标等级 | 核心参考设计 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `P5-01` | ARM64（NEON/SVE）与 RISC-V（RVV）机器模型及后端 | `P4-02`, `P0-03` | `Future` | Tier 2 | `Sail` |
| `P5-02` | Host-Device 协处理器契约 + PTX/SPIR-V GPU Kernel 验证后端 | `P4-02`, `P0-03` | `Future` | Tier 2 | `GPUVerify`/`Faial` + `MLIR` |

---

## 四、认领流程

1. 从看板中选择状态为 `Open` 的任务，阅读对应任务包文档；
2. 在 Issue 中留言认领，明确拟交付的验证等级（如先交 Tier 0 压测基线，还是直达 Tier 2）；
3. 严禁私自修改已冻结契约，按照 [CONTRIBUTING.md](./CONTRIBUTING.md) 提交带 DCO 签名的 PR。
