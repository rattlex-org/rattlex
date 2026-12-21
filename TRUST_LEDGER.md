# 可信计算基与外部假设账本（TRUST_LEDGER.md）

> **原则**：形式化验证的公信力不在于宣称“零假设”，而在于**把每一行仍在 TCB 里的代码、每一项依赖外部环境的假设全部摆在阳光下，由 CI 自动监控并持续燃尽**。

本文件同时作为机器门禁 `scripts/check_assumptions.py` 的**唯一权威注册表（Single Source of Truth）**。任何代码中出现的 `ASSUME_ID(ASM-XXX)` 或 `ASSUME_TODO(ASM-XXX)`，其编号必须在下方“已登记外部假设注册表”中处于 `ACTIVE` 状态，否则 CI 自动拒绝合入。

---

## 一、当前可信计算基（TCB）清单

| 组件路径 | 职责描述 | 当前审计状态 | 目标收紧计划 |
| :--- | :--- | :--- | :--- |
| `compiler/frontend/` | 词法、语法、类型检查与源码到 MIR 降级 | `UNAUDITED`（继承自 Rattle 基线） | Phase 4 实施精简与翻译验证前移 |
| `prover/antt/` | 主立方类型论证明检查内核 | `UNAUDITED`（单内核） | `P4-01` 引入独立第二校验内核实现双核交叉验签 |
| `models/x86_64/` | x86-64 指令集形式化模型 | `PARTIALLY_TESTED` | `P3-02` 全量接入 Intel XED 百万级真机差分模糊测试 |
| `models/linux_syscalls/` | Linux 单进程最小 syscall 形式化子集 | `IN_DESIGN` | `P1-03`/`P2-01`/`P2-02` 配套真实内核差分回归套件 |
| `runtime/ffi_guard/` | 自动生成的 `.so` ABI 入口校验包装器 | `PLANNED`（Phase 1） | 保持极简无分支复杂逻辑，纳入独立机器码证明（Tier 2） |
| 物理硅片与宿主内核 | 实际 CPU 微架构与 Linux 内核实现 | `EXTERNAL_TRUST` | 永久处于形式化软件边界之外（仅做差分测试缓解） |

---

## 二、已登记外部假设注册表（Machine-Parsed Registry）

> 注意：`scripts/check_assumptions.py` 会解析下表中形如 `` `ASM-NNN` `` 且状态为 `ACTIVE` 的编号。新增或放宽任意一条必须走 **Spec RFC + 核心维护者双人签字**。

| Assumption ID | 状态 | 适用范围 | 假设内容与边界条件 | 违背后果与缓解措施 | 计划清零/长期属性 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `ASM-001` | `ACTIVE` | `models/x86_64/` | 宿主物理 x86-64 CPU 忠实实现 Intel/AMD SDM 架构规范（不考虑物理宇宙射线翻转或未公开硅片勘误） | 若芯片存在硬件 Bug，机器码证明可能偏离真实执行；通过真机差分测试缓解 | 永久外部边界 |
| `ASM-002` | `ACTIVE` | `models/linux_syscalls/` (`P2-01`) | 通过只读 `mmap`（`PROT_READ \| MAP_PRIVATE`）映射的底层权重文件，在映射生命周期内不被外部进程修改或截断（SIGBUS） | 外部恶意篡改文件将破坏不可变视图假设；推荐配合只读挂载、文件哈希校验或 `memfd`/`F_SEAL_WRITE` 文件封条 | 长期显式契约 |
| `ASM-003` | `ACTIVE` | `models/linux_syscalls/` (`P1-03`) | NUMA 内存策略系统调用（`mbind`/`set_mempolicy`）仅影响物理页分布与访存延迟，不改变进程虚拟内存的功能语义 | 依赖 Linux 内核遵循 POSIX/Linux 语义承诺；通过真机内核差分测试检验 | 永久外部边界 |
| `ASM-004` | `ACTIVE` | `runtime/ffi_guard/` (`P1-02`) | 通过守卫边界传入的外部指针，在本次 RattleX 函数执行期间不被外部其他线程并发释放或发生数据竞争 | 外部不可信宿主若并发破坏内存，将破坏内存隔离；在导出 API 文档与 Python 绑定中强制持有 GIL/缓冲锁（Buffer Protocol） | 长期边界契约 |
| `ASM-005` | `ACTIVE` | `verified_libs/` (Tier 0 过渡) | 仅允许 Phase 1–3 在 **Tier 0** 开发阶段临时使用的显式验证占位符，必须在升级至 Tier 2 前全部消除 | 标记为 `ASM-005` 的模块不得宣称已达 Tier 2，且禁止进入 `v1.0` 正式发行核心库 | **临时债务（v1.0 前必须归零）** |

---

## 三、验证债务燃尽追踪（Burn-down Ledger）

每次合并变更 Tier 等级或消除 `ASM-005` 临时假设时，同步更新下表：

| 蓝图节点 | 模块路径 | 当前等级 | 活跃 `ASM-005` 计数 | 上次真机差分测试 |
| :--- | :--- | :--- | :--- | :--- |
| `P0-01` | `verified_libs/zlib/`（上游基线） | `Baseline` | `0` | 待接入 CI |
| `P1-01` | `runtime/arena_heap/` | `Not Started` | `0` | 待建立 |
| `P1-02` | `runtime/ffi_guard/` | `Not Started` | `0` | 待建立 |
| `P1-03` | `models/linux_syscalls/numa` | `Not Started` | `0` | 待建立 |
| `P2-03` | `verified_libs/safetensors/` | `Planned` | `0` | 待建立 |
| `P3-03` | `verified_libs/quant_kernels/` | `Planned` | `0` | 待建立 |
