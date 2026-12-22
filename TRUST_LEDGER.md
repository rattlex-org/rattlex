# 可信计算基与外部假设账本（TRUST_LEDGER.md）

> **原则**：形式化验证的公信力不在于宣称“零假设”，而在于**把每一行仍在 TCB 里的代码、每一项依赖外部环境的假设全部摆在阳光下，由 CI 自动监控并持续燃尽**。

本文件同时作为机器门禁 `scripts/check_assumptions.py` 的**唯一权威注册表（Single Source of Truth）**。任何代码中出现的 `ASSUME_ID(ASM-XXX)` 或 `ASSUME_TODO(ASM-XXX)`，其编号必须在下方“已登记外部假设注册表”中处于 `ACTIVE` 状态，否则 CI 自动拒绝合入。

---

## 一、当前可信计算基（TCB）清单

| 组件路径 | 职责描述 | 实测规模与审计状态 | 目标收紧计划 |
| :--- | :--- | :--- | :--- |
| `rattle/compiler/frontend/` | 词法、语法、类型检查与源码到 MIR 降级 | `UNAUDITED`（见 [THREAT_MODEL.md](./rattle/docs/THREAT_MODEL.md)） | Phase 4 实施精简与前端回归测试扩充 |
| `antt/kernels/judge/` | AnTT 主快速立方类型论内核 | `UNAUDITED`（`antt/kernels/` 合计 ~43,925 LOC Rust） | 保持开发期快检，Gate 2 发布模式由 `antt-core --kernel both` 复核 |
| `antt/kernels/proved/` | AnTT 慢核（上游宣称经 Aeneas 验证核心规则） | 核心 `src/` 仅 **2,093 LOC Rust**；外围包装代码未独立审计 | Gate 2 已启用 `--kernel both`；`P4-01` 增补完全独立语言的外部第三核 |
| `x86-model/` | x86-64 处理器与 Linux 进程形式化模型（Lean + AnTT） | `PARTIALLY_TESTED`（见 [x86 CLAIM](./x86-model/x86/docs/CLAIM.md)、[Linux CLAIM](./x86-model/x86-user/docs/CLAIM.md)） | `P3-02` 全量接入 Intel XED 百万级真机差分模糊测试 |
| `rattle/library/heap/src/` | 上游 Mimalloc 风格多线程验证堆（~5,025 LOC `.rt`） | 大块（`> MAX_BLOCK = 252 KiB`）按 `MAPPING_UNIT = 512 KiB` 独立 `mmap`，`alloc.rt:79-86,250-255,279-281` 通过 `DECLINING = 4096` 切换巨页策略阻止 VMA 合并，默认 `vm.max_map_count = 65,530` 下视块大小于 ~32–128 GiB 撞墙 | `P1-01` 实施属性分区段池改造，突破 >128 GiB 且 VMA < 4,096（Issue `#3`） |
| `runtime/ffi_guard/` | 自动生成的 `.so` ABI 入口校验包装器 | `IN_PROGRESS`（`P1-02a` AnTT 数学核心已入 `verified_libs/rattlex_core/`） | 保持极简无循环逻辑，纳入端到端机器码证明（Tier 2） |
| 物理硅片与宿主内核 | 实际 CPU 微架构与 Linux 内核实现 | `EXTERNAL_TRUST` | 永久处于形式化软件边界之外（仅做差分测试缓解） |

---

## 二、已登记外部假设注册表（Machine-Parsed Registry）

> 注意：`scripts/check_assumptions.py` 会解析下表中形如 `` `ASM-NNN` `` 且状态为 `ACTIVE` 的编号。新增或放宽任意一条必须走 **Spec RFC + 核心维护者双人签字**。

| Assumption ID | 状态 | 适用范围 | 假设内容与边界条件 | 违背后果与缓解措施 | 计划清零/长期属性 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `ASM-001` | `ACTIVE` | `models/x86_64/`, `verified_libs/quant_kernels/` | 宿主物理 x86-64 CPU 忠实实现 Intel/AMD SDM 架构规范（不考虑物理宇宙射线翻转或未公开硅片勘误） | 若芯片存在硬件 Bug，机器码证明可能偏离真实执行；通过真机差分测试缓解 | 永久外部边界 |
| `ASM-002` | `ACTIVE` | `models/linux_syscalls/`, `verified_libs/safetensors/`, `verified_libs/rattlex_core/src/SafeTensors.antt` | 通过只读 `mmap`（`PROT_READ \| MAP_PRIVATE`）映射的底层权重文件，在映射生命周期内不被外部进程修改或截断（SIGBUS） | 外部恶意篡改文件将破坏不可变视图假设；推荐配合只读挂载、文件哈希校验或 `memfd`/`F_SEAL_WRITE` 文件封条 | 长期显式契约 |
| `ASM-003` | `ACTIVE` | `models/linux_syscalls/`, `models/diff_fuzz/`, `verified_libs/rattlex_core/src/NumaModel.antt`, `tasks/P1-03-numa-hints/` | NUMA 内存策略系统调用（`mbind`/`set_mempolicy`）仅影响物理页分布与访存延迟，不改变进程虚拟内存的功能语义 | 依赖 Linux 内核遵循 POSIX/Linux 语义承诺；通过真机内核差分测试检验 | 永久外部边界 |
| `ASM-004` | `ACTIVE` | `runtime/ffi_guard/`, `prototypes/ffi_guard_python_demo/`, `verified_libs/rattlex_core/src/SliceGuard.antt`, `tasks/P1-02-ffi-guard/` | 通过守卫边界传入的外部指针，在本次 RattleX 函数执行期间不被外部其他线程并发释放或发生数据竞争 | 外部不可信宿主若并发破坏内存，将破坏内存隔离；在导出 API 文档与 Python 绑定中强制持有 GIL/缓冲锁（Buffer Protocol） | 长期边界契约 |
| `ASM-005` | `ACTIVE` | `verified_libs/`, `runtime/` (Tier 0 过渡) | 仅允许 Phase 1–3 在 **Tier 0** 开发阶段临时使用的显式验证占位符，必须在升级至 Tier 2 前全部消除 | 标记为 `ASM-005` 的模块不得宣称已达 Tier 2，且禁止进入 `v1.0` 正式发行核心库 | **临时债务（v1.0 前必须归零）** |

---

## 三、验证债务燃尽追踪（Burn-down Ledger）

每次合并变更 Tier 等级或消除 `ASM-005` 临时假设时，同步更新下表：

| 蓝图节点 | 模块路径 | 当前等级 | 活跃 `ASM-005` 计数 | 上次真机差分测试 |
| :--- | :--- | :--- | :--- | :--- |
| `P0-01` | `rattle/examples/zlib/`（上游基线） | `Baseline` | `0` | 上游已验证 AVX-512 汇编 |
| `P1-01b` | `verified_libs/rattlex_core/src/Bitmap64.antt` | `Tier 1 (AnTT 双核 · 11 实质定理，签名锁保护)` | `0` | Gate 2 CI (`antt-core --kernel both` + `THEOREM_SIGNATURES.lock`) |
| `P1-01c` | `verified_libs/rattlex_core/src/SegmentAddr.antt` | `Tier 1 (AnTT 双核 · 3 实质定理，签名锁保护)` | `0` | Gate 2 CI (`antt-core --kernel both` + `THEOREM_SIGNATURES.lock`) |
| `P1-02a` | `verified_libs/rattlex_core/src/SliceGuard.antt` + `runtime/ffi_guard/` | `Tier 1 (AnTT 双核 · 10 实质定理，含 validate_slice / validate_disjoint_pair) + Gate 3 C/Python 对抗原型` | `0` | Gate 2 + Gate 3 (`test_slice_guard.c` + `prototypes/ffi_guard_python_demo/`) |
| `P1-03a` | `verified_libs/rattlex_core/src/NumaModel.antt` | `Tier 1 (AnTT 双核 · 4 实质定理 + 1 条 ASM-003 定义桩)` | `0` | Gate 2 CI（严格 `< 2^64` 边界，`THEOREM_SIGNATURES.lock` 锁定） |
| `P1-01d` | `runtime/arena_heap/bench/vma_128gib_stress.c`（C 模拟对比 `alloc.rt`） | `Tier 0 (Gate 3 原型实测，.rt 未改造)` | `0` | 128 GiB 活跃 / 256 GiB 累计，峰值 VMA < 4,096 |
| `P1-03b` | `models/diff_fuzz/test_numa_kernel_diff.c`（真机内核差分） | `Tier 1 (Gate 3 实测，.rt 未接线)` | `0` | 265 组真实 `SYS_mbind` 差分通过（含 `2^64` 边界），32 MiB 零篡改 |
| `P2-01/P2-03` | `verified_libs/rattlex_core/src/SafeTensors.antt` + `test_safetensors_mmap.c` | `Tier 1 (AnTT 双核 · 5 实质定理 + 1 条 ASM-002 定义桩) + Gate 3 C 参比` | `0` | `F_SEAL_WRITE` 强制不可变 + 8/8 畸形权重攻击拦截 |
| `P3-01/P3-02` | `verified_libs/rattlex_core/src/QuantMath.antt` + `test_quant_vnni_diff.c` | `Tier 1 (AnTT 双核 · 6 实质定理) + Gate 3 C 参比` | `0` | 65,536 维 `i32` 零溢出 + 1,000 组 AVX2/VNNI 逐位差分 |
