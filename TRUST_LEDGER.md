# 可信计算基与外部假设账本（TRUST_LEDGER.md）

> **原则**：形式化验证的公信力不在于宣称“零假设”，而在于**把每一行仍在 TCB 里的代码、每一项依赖外部环境的假设以及每一个已知缺陷全部摆在阳光下，由 CI 自动监控并持续燃尽**。

本文件同时作为机器门禁 `scripts/check_assumptions.py` 的**唯一权威注册表（Single Source of Truth）**。任何代码中出现的 `ASSUME_ID(ASM-XXX)` 或 `ASSUME_TODO(ASM-XXX)`，其编号必须在下方“已登记外部假设注册表”中处于 `ACTIVE` 状态且位于其登记的适用路径范围内，否则 CI 自动拒绝合入。

---

## 一、当前可信计算基（TCB）清单

| 组件路径 | 职责描述 | 实测规模与审计状态 | 目标收紧计划 |
| :--- | :--- | :--- | :--- |
| `rattle/compiler/{syntax,resolve,typeck,lower}/` | 词法、语法、名称解析、类型检查与源码到 MIR 降级 | `UNAUDITED`（见 [THREAT_MODEL.md](./rattle/docs/THREAT_MODEL.md)） | Phase 4 实施精简与前端回归测试扩充 |
| `antt/kernels/judge/` | AnTT 主快速立方类型论内核 | `UNAUDITED`（非测试代码 **20,411 LOC Rust**，31 个文件，不含 `src/raw/tests.rs`；详见 [U0-01 基线报告](./docs/UPSTREAM_AUDIT_BASELINE.md)） | 保持开发期快检，Gate 2 与 Gate 4 双核复查均由 `antt-core --kernel both` 交叉验证 |
| `antt/kernels/proved/` | AnTT 慢核（上游宣称经 Aeneas 验证核心规则，Lean 证明未随仓库公开） | 非测试代码合计 **19,741 LOC Rust**（69 个文件，不含 `store/src/{raw,life}/tests.rs`）：未验证外围包装层 `src/` **2,205 LOC**（已修 `#1446/#1451/#1452` 与 `u32` 溢出）、Aeneas 翻译核 `kernel/src/` **15,781 LOC**（上游 Lean 证明未随仓库公开）、`unsafe` 存储层 `store/src/` **1,698 LOC** 及 `wide/src/` **57 LOC** | Gate 2 与 Gate 4 双核复查已启用 `--kernel both`；`P4-01` 增补完全独立语言的外部第三核 |
| `antt/crates/antt-native/` | AnTT 原生计算扩展（`nat`、`char`、`string`、`list`） | `UNAUDITED`（**1,685 LOC Rust**：`nat.rs` 1,002、`string.rs` 442、`char.rs` 166、`lib.rs` 47、`list.rs` 28）。Gate 2 开启 `nat`，Gate 4 与双核复查开启 `nat,char,string`；其求值结果被两个内核直接信任（对应 `soundness-record.md` 的 `N1–N3`） | 纳入公开 TCB 边界；`P4-01` 第三校验核需独立实现或逐项校验原生运算 |
| `rattle/compiler/antt/src/facade.rt`、`rattle/compiler/antt-facade/` | 编译器以外部函数方式调用 AnTT 的接口 | 其函数契约在编译器本体判定中是 **141 条公理**，没有证明；由于调用了外部代码，该判定也只到 MIR，不覆盖 `build/rattle` 可执行文件（上游设计，见 [THREAT_MODEL_DETAILS.md](./rattle/docs/THREAT_MODEL_DETAILS.md#what-the-compilers-own-proofs-say) 与 [审计记录](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md#what-these-results-cover)） | 跟随上游；`//compiler/cli/verified`（不含证明器的编译器）的判定没有此条件 |
| `x86-model/` | x86-64 处理器与 Linux 进程形式化模型（Lean + AnTT） | `PARTIALLY_TESTED`（上游已含 `mbind`/`mmap`/`VPDPBUSD`/`BF16`/`FP16`/`FP8` 语义；见 [x86 CLAIM](./x86-model/x86/docs/CLAIM.md)、[Linux CLAIM](./x86-model/x86-user/docs/CLAIM.md)） | `P3-02` 复用既有模型并接通运行时/编译器降级与真机差分测试 |
| `rattle/library/heap/src/` | 上游 Mimalloc 风格多线程验证堆（~5,025 LOC `.rt`） | `alloc.rt:83,254` 设 `LEAST_DECLINING = 3 * 512 KiB - 4096 = 1,532 KiB`（约 **1.50 MiB**）。真实 `.rt` 堆实测（`a88499978`，Linux 6.12，见 [审计记录](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md)）：`< 1.50 MiB` 合并为 1–2 个 VMA；`>= 1.50 MiB` 清零/未清零常驻交替产生 `1.00 VMA/块` 碎片，经典 `vm.max_map_count = 65,530` 下约 65,520 块后**分配可能失败**（`480 KiB + 1,533 KiB` 时在 `62.89 GiB`，`8 MiB` 时约在 `512 GiB`）；因 `pages.rt` 忽略 `madvise` 失败，是否失败取决于触顶时最后一个 VMA 的标志，同一程序多次运行结果也会不同。滑动释放（64 块窗口 + `release_kept`）回落至基线 `9` VMA；隔一块释放一块 `480 KiB` 则使映射数升至上限 | `v0.2` 不改堆，需要时先[调高映射上限](./blueprint/phase1/P1-01-arena-heap.md#11-遇到上限时怎么办)。`v0.3` 或以后决定 `P1-01` 最小补丁或 64 MiB 属性分区区段池改造（将 VMA 数从每块 1 个降为 $O(W/S)$，约缩小 64 倍，见 Issue `#3`） |
| 自举得到的 `rattle` 可执行文件（发布页 [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06)，`7793d22c...`） | Gate 4 用它证明并编译 `verified_libs/` 里的程序，包括其中的证明内核、前端与驱动 | 没有定理覆盖它；`scripts/check_verdicts.py` 固定了它的 SHA-256，且已在 `682e71a06` 上完成无种子冷自举与增量自举逐字节一致验证（[RFC-0008](./rfcs/0008-v0-2-compiler-for-gate-4.md)，含第二批 7 项 AnTT 修复与 `KD-008` 前端加固）。**双核复查不信任它**：`scripts/recheck_verdicts.py` 只取它找到的证明，在另一台机器上用两个内核重查 | 已接入 CI（见下一行）；Gate 4 自己产出的可执行文件仍依赖它 |
| `rattle/bootstrap/recheck/` 及它调用的 `../{assemble,modules,steps}.sh`、`../mounts/generate.sh` | 双核复查：从源码检查保证，用两个内核核对全部证明，再用已证明的小后端在 `antt` 里编译 | 上游脚本，未独立审计；RattleX 只改了 `claim.sh` 两行，并加入 `slice_guard` 和 `safetensors_check` 的保证。整个文件夹由 `SPEC_LOCK.sha256` 锁定。上游自己列出的可信部分见其 [README](./rattle/bootstrap/recheck/README.md#what-is-trusted) | 跟随上游；[`P4-01`](./BLUEPRINT.md) 增加第三个独立内核 |
| `runtime/ffi_guard/` | C 参考守卫边界头文件与原型（计划升级为 `.rt` 自动生成包装器） | `PROTOTYPE`：没有证明；Gate 4 用已证明的 `slice_guard` 程序与它对拍 6,000 组输入 | `P1-02b`：自动生成带证明的 `.so` 包装器 |
| 物理硅片与宿主内核 | 实际 CPU 微架构与 Linux 内核实现 | `EXTERNAL_TRUST` | 永久处于形式化软件边界之外（仅做差分测试缓解） |

---

## 二、已登记外部假设注册表（Machine-Parsed Registry）

> 注意：`scripts/check_assumptions.py` 会解析下表中状态为 `ACTIVE` 的 `` `ASM-NNN` `` 编号及其第三列（适用范围）中的反引号路径前缀。在 `v0.x` 启动阶段（单维护者，见 [MAINTAINERS.md](./MAINTAINERS.md)），任何修改受默认全审 `.github/CODEOWNERS` 与 `SPEC_LOCK.sha256` 保护并需附公开审计记录；自 `v1.0` 多维护者阶段起强制升级为 **Spec RFC + 核心维护者双人签字**。

| Assumption ID | 状态 | 适用范围 | 假设内容与边界条件 | 违背后果与缓解措施 | 计划清零/长期属性 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `ASM-001` | `ACTIVE` | `models/x86_64/`, `verified_libs/quant_kernels/` | 宿主物理 x86-64 CPU 忠实实现 Intel/AMD SDM 架构规范（不考虑物理宇宙射线翻转或未公开硅片勘误） | 若芯片存在硬件 Bug，机器码证明可能偏离真实执行；通过真机差分测试缓解 | 永久外部边界 |
| `ASM-002` | `ACTIVE` | `models/linux_syscalls/`, `verified_libs/safetensors/`, `verified_libs/rattlex_core/src/SafeTensors.antt` | 通过只读 `mmap`（`PROT_READ \| MAP_PRIVATE`）映射的底层权重文件，在映射生命周期内不被外部进程修改或截断（SIGBUS） | 外部恶意篡改文件将破坏不可变视图假设；推荐配合只读挂载、文件哈希校验或 `memfd`/`F_SEAL_WRITE` 文件封条 | 长期显式契约 |
| `ASM-003` | `ACTIVE` | `models/linux_syscalls/`, `models/diff_fuzz/`, `verified_libs/rattlex_core/src/NumaModel.antt`, `tasks/P1-03-numa-hints/` | NUMA 内存策略系统调用（`mbind`/`set_mempolicy`）仅影响物理页分布与访存延迟，不改变进程虚拟内存的功能语义 | 依赖 Linux 内核遵循 POSIX/Linux 语义承诺；通过真机内核差分测试检验 | 永久外部边界 |
| `ASM-004` | `ACTIVE` | `runtime/ffi_guard/`, `prototypes/ffi_guard_python_demo/`, `verified_libs/rattlex_core/src/SliceGuard.antt`, `tasks/P1-02-ffi-guard/` | 通过守卫边界传入的外部指针，在本次 RattleX 函数执行期间不被外部其他线程并发释放或发生数据竞争 | 外部不可信宿主若并发破坏内存，将破坏内存隔离；Python 绑定须保持 GIL 或强制不可变拷贝（现有原型保持 GIL，剩余边界见 `KD-002`） | 长期边界契约 |
| `ASM-005` | `ACTIVE` | `verified_libs/`, `runtime/` (Tier 0 过渡) | 仅允许 Phase 1–3 在 **Tier 0** 开发阶段临时使用的显式验证占位符，必须在升级至 Tier 2 前全部消除（`--strict-tier2` CI 禁止出现） | 标记为 `ASM-005` 的模块不得宣称已达 Tier 2，且禁止进入 `v1.0` 正式发行核心库 | **临时债务（v1.0 前必须归零）** |

> **路径备注**：上表 `ASM-002` / `ASM-003` 登记的 `models/linux_syscalls/` 目录当前尚未创建，且 Gate 1 会拒绝放在该路径下的未接入 `.antt` 文件；后续 Linux 系统调用模型的最终落盘路径在第一次改动该模型时确定，`v0.2` 不改动它（如需变更 `NORTH_STAR.md` 将另走 RFC）。

---

## 三、验证债务燃尽追踪（Burn-down Ledger）

> **等级诚实声明**：按 [BLUEPRINT.md](./BLUEPRINT.md) 定义，只有真实 `.rt` 源码与 MIR 契约经 AnTT 验证后才可标为 `Tier 1`；当前所有独立 `.antt` 数学模型（尚未与 `.rt` 机械精化连接）统一如实标为 **`Tier 0.5`**，所有纯 C/Python 参比与测试原型标为 **`Tier 0`**。达到 `Tier 2` 的目前只有 `slice_guard` 和 `safetensors_check` 这两个程序。

| 蓝图节点 | 模块路径 | 当前等级 | 活跃 `ASM-005` 计数 | 最近验证证据 |
| :--- | :--- | :--- | :---: | :--- |
| `P0-01` | `rattle/`（编译器自举与自身证明基线） | `Verified Baseline (307/307；冷/增量同哈希；编译器本体判定有条件)` | `0` | 基线 `a88499978` 与 `v0.1` 的 `af61b0992`（[RFC-0006](./rfcs/0006-new-compiler-for-gate-4.md)）之后，于 2026-12-30 在 `682e71a06`（含第二批 7 项 AnTT 修复与 `KD-008` 前端加固）上完成全套验收：增量自举（`48m37s`, `9.97 GiB`）与零缓存无种子冷自举（`255m02s`, `20.28 GiB`）从 `image`、`stage2..5` 到 `build/rattle` 全部 6 个产物逐字节一致（`7793d22c...`）；`13/13` `//compiler/antt-facade/...`、`simplify_test`、`//tests/programs/cat`、**307/307** `//compiler:proved` + `verdicts`（`51m58s`, `19.61 GiB`）、**289/289** `//tests/errors/...` 及全量 `bazel test --define checked=off //...`（`4,092/4,095`，仅 3 项既有 `long_tuples` 因 `#31` 的 `Default` 变更构建失败，打补丁后用新编译器独立补测 `6/6` 通过）全部验收（见 [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06) 与 [RFC-0008](./rfcs/0008-v0-2-compiler-for-gate-4.md)）。编译器本体 `//compiler/cli/rattle` 的判定仍只到 MIR，并以 141 条 AnTT 接口公理为条件 |
| `P1-01b` | `verified_libs/rattlex_core/src/Bitmap64.antt` | `Tier 0.5（独立 AnTT 双核模型 · 11 实质定理，签名锁保护）` | `0` | Gate 2 CI (`antt-core --kernel both` + 零未登记公开定理) + Gate 3 `test_bitmap64.c` |
| `P1-01c` | `verified_libs/rattlex_core/src/SegmentAddr.antt` | `Tier 0.5（独立 AnTT 双核模型 · 4 实质定理，待证 `ptr_to_slot`）` | `0` | Gate 2 CI；布局前提已与规格一致（[RFC-0002](./rfcs/0002-segment-layout.md)），`ptr_to_slot` 的目标已由 `GOALS.lock` 锁定（[RFC-0003](./rfcs/0003-pending-goals.md)），尚未证明 |
| `P1-02a` | `verified_libs/rattlex_core/src/SliceGuard.antt` + `verified_libs/slice_guard/` + `runtime/ffi_guard/` | `Tier 2（仅 verified_libs/slice_guard/ 这个程序）+ Tier 0.5（独立 AnTT 双核模型 · 10 实质定理）+ Tier 0（C/Python 原型）` | `0` | Gate 2 + Gate 3 + Gate 4（对任意命令行参数，退出码等于模型给出的判定）+ Gate 4 双核复查（[审计记录](./docs/audit_logs/2026-12-25-recheck-with-both-kernels.md)） |
| `P1-03a` | `verified_libs/rattlex_core/src/NumaModel.antt` | `Tier 0.5（独立 AnTT 双核模型 · 5 实质定理 + 1 条 ASM-003 定义桩）` | `0` | Gate 2 CI（严格 `< 2^64` 边界；下游将直接复用上游 `X86User.Linux.Mm.Mlock.mbind`） |
| `P1-01d` | `runtime/arena_heap/bench/vma_128gib_stress.c` + 真实 `.rt` 堆 VMA 探针 | `Tier 0（C 原型模拟 + 真实 .rt 实测完成，alloc.rt 未改造）` | `0` | 已于 `a88499978` 完成 17 组真实 `.rt` `library/heap` VMA 实测（`max_map_count=1,048,576` 与 `65,530`，见 [审计记录](./docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md)） |
| `P1-03b` | `models/diff_fuzz/test_numa_kernel_diff.c`（真机内核差分） | `Tier 0（Gate 3 真机 C 差分原型，.rt 未接线）` | `0` | 278 组用例：核对传给 `mbind` 的参数，并逐条读回内核实际采用的策略 |
| `P2-01/P2-03` | `verified_libs/rattlex_core/src/SafeTensors.antt` + `runtime/safetensors/safetensors_header.h` | `Tier 0.5（独立 AnTT 模型 · 5 定理 + 1 定义桩）+ Tier 0（C 参比原型）` | `0` | Gate 2 + Gate 3（`F_SEAL_WRITE` 实测；C 解析器与另一套读取器对拍） |
| `P2-03a` | `verified_libs/rattlex_core/src/SafeTensorsHeader.antt` + `verified_libs/safetensors_check/` | `Tier 2（仅 verified_libs/safetensors_check/ 这个程序）+ Tier 0.5（独立 AnTT 双核模型 · 6 实质定理）` | `0` | Gate 4 + Gate 4 双核复查：对任意输入，三个退出码的含义都有证明，程序只做两次 `lseek` 和若干次 `read`。Gate 2 CI：逐字节的读取器接受的文件，与语法和规则允许的文件完全相同。语法是否与 `SPEC.spec` 一致，仍须人工核对；双方共用的表（空白、十六进制数字、类型的名字和位数、长度上限）写错时，定理不会报错 |
| `U0-01` | `rattle/`、`antt/`、`x86-model/` 上游基线盘点 | `Done (Baseline Audit Published)` | `0` | 已发布 [UPSTREAM_AUDIT_BASELINE.md](./docs/UPSTREAM_AUDIT_BASELINE.md)（523 处 `proved = False` 分类、12 个 stdlib `unproved` 模块、双核与 `antt-native` 精确 LOC、`x86-model` 0 `sorry`/0 `axiom`） |
| `P3-01/P3-02` | `verified_libs/rattlex_core/src/QuantMath.antt` + `test_quant_vnni_diff.c` | `Tier 0.5（独立 AnTT 自然数模型 · 6 定理）+ Tier 0（C SIMD 参比）` | `0` | 算术上界定理（`vnni_i32_no_overflow` 在给定假设 `acc ≤ k × 130,560`、`k ≤ 16,384` 下证 `acc < 2^31`，`quant_dot_error_step` 证单步加法归纳；完整点积模型留待 `v0.3`）+ 1,000 组真机逐位差分实测通过（在具备 AVX2 的宿主机实测 AVX2；AVX-512 VNNI `vpdpbusd` 路径仅在支持该指令集的 CPU 上执行） |

---

## 四、已知缺陷与审计整改追踪（Known Defects — Channel A / B）

依据 [GOVERNANCE.md](./GOVERNANCE.md) 原则三（快披露、严合入双通道），所有经本地复现确认的缺陷均公开登记于此：

### 4.1 活跃已知缺陷（Channel A — Open）

| 缺陷编号 | 影响模块 | 严重程度 | 复现事实与影响边界 | 计划修复阶段 |
| :--- | :--- | :---: | :--- | :---: |
| `KD-001` | `verified_libs/rattlex_core/`（RattleX 新增库） | High | 编译器自举与 307/307 编译器证明测试已完成（范围见 `P0-01`），RattleX *新增*模块中只有 `SliceGuard` 和 `SafeTensorsHeader` 有 `.rt` 机器码 `verdict`（[`slice_guard`](./verified_libs/slice_guard/) 和 [`safetensors_check`](./verified_libs/safetensors_check/)）；其余 `.antt` 模型与全部 C/Python 代码尚无机械精化连接 | P2/P3（逐个模块落地） |
| `KD-005` | `verified_libs/rattlex_core/src/{SegmentAddr,SafeTensors,QuantMath}.antt` | Medium | `SegmentAddr` 缺 `ptr_to_slot`（目标见 [RFC-0002](./rfcs/0002-segment-layout.md)）；`safetensors` 的 C 解析器只经测试，还没有与 [`SafeTensorsHeader.antt`](./verified_libs/rattlex_core/src/SafeTensorsHeader.antt) 里可执行的读取器对拍；`QuantMath` 缺 IEEE-754 浮点与有符号 `i32` 语义。[RFC-0007](./rfcs/0007-safetensors-header-check.md) 已更正另外三处：`SafeTensors` 允许等于 `2^64`，`SliceGuard` 和 `NumaModel` 没有要求 2 的幂 | P2（Track-1 补齐规格义务 + Gate 3 接入 AnTT 求值对拍 C） |
| `KD-006` | `antt/` 上游遗留健全性清单 | High | 上游文档已列出的其余 AnTT 待修健全性问题（见 Issue `#11`），尚未全部写入 `tests/soundness_regressions/known_fail/`。2026-12-24 引入 Open Rattle 第一批 12 项修复（含 E302、R89、E172、E291、C125）；2026-12-29 引入第二批 7 项修复（`E288`、`R101`、`R111`、`R131`、`E307`、`E269`、`E280`/`E281`，其中 `E269` 已迁入 [`fixed/`](./tests/soundness_regressions/fixed/E269-antt-path-with-two-meanings.md)，有代码冲突的 `E190` 顺延至 `v0.3`，为保持上游经 Aeneas 验证的 `antt/kernels/proved/kernel/` 原样不动，本批未引入无错误放行风险的 `wire.rs` 改动）。上述修复对 Gate 2 与 Gate 4 双核复查立即生效，并已随 `v0.2` 自举（[`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06)，[RFC-0008](./rfcs/0008-v0-2-compiler-for-gate-4.md)）进入 Gate 4 内嵌编译器。`antt/docs/soundness-record.md` 里仍有 6 条可接受假命题的途径（其中 `E280` 是一类，它自己的用例已修）、61 条“文本被读成别的意思”未关闭；这 61 条仍包括已修但等人尝试攻破的 `R101`、`R111`、`R131`、`E269`、`E281`，而 `R131` 只修了一半（见[审计记录](./docs/audit_logs/2026-12-28-antt-batch2-seven-fixes.md)）。Gate 2 对 `rattlex_core` 和待证目标继续禁用易误读的写法（[审计记录](./docs/audit_logs/2026-12-24-antt-readings.md)） | 持续按 `P0-04` / `U1-02` 分批登记并消债（`E190` 顺延 `v0.3`） |
| `KD-008` | 自举编译器 `7793d22c...`（`bootstrap-682e71a06`）中剩余未拦截的契约模式边界（8/10 + 根级 `pub const` 已由编译器关闭，2/10 及门禁边界由 Gate 1/4 兜底） | High | [RFC-0008](./rfcs/0008-v0-2-compiler-for-gate-4.md)（`bootstrap-682e71a06`，`7793d22c...`）已将编译器本体前端加固至直接拒绝原 10 组复现样例中的 **8 组**（`.rt` 中 `let`/`λ`/`do`/`record` 解构模式、`specs/`/`lemmas/`/`proofs/` 自有 `.antt` 文件、`Option`/`Result` 及无单元变体枚举的构造子拼错、带符号/后缀/粘连运算符模式词元）以及 **2 组根级 `pub const` 标量常量**（`pub_single_cap/`、`pub_lower_const/`），且零 `.rt` 与零内核改动。编译器本体**仍会接受**其余 **2 组未引用私有常量样例**（`single_cap/`、`lower_const/`）及 RFC-0008 §2.2 所列边界（库两步检查的私有函数/闭包、子模块常量、`LIMIT-1`/`x=5`/`LIMIT'` 等复合模式词元、`claims/` 独立文件、以及 `Result` 纯小写拼错 `eror`）；除纯小写 `eror` 无法与普通变量区分外，上述全部 12 组样例与边界均由 Gate 1 / Gate 4 门禁 [`scripts/check_contract_patterns.py`](./scripts/check_contract_patterns.py) 与 `gate4_end_to_end.py` 强制拦截（详见 [`known_fail/KD-008`](./tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md) 与 [`THREAT_MODEL_DETAILS.md#contracts-that-mislead`](./rattle/docs/THREAT_MODEL_DETAILS.md#contracts-that-mislead)）。`slice_guard` 和 `safetensors_check` 都不含此类写法 | 8/10 + 根级 `pub const` 已在 `v0.2` 编译器关闭；剩余 2/10 由 Gate 1/4 长期兜底（是否改动 `.rt` 留待 `v0.3`+ 评估） |

### 4.2 已闭环缺陷（Channel B — Fixed & Verified）

| 缺陷编号 | 影响模块 | 修复内容与验证证据 |
| :--- | :--- | :--- |
| `KD-007` | Gate 4 编译器（`bootstrap-a88499978`，自 [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992) 起修复） | PR `#31` 引入 Open Rattle 的 5 项编译器与标准库修复（拒绝契约模式中的常量/字面量/Rust 路径与宏 `$name`、`builtin #` 尾部 token、库外任意类型 `impl DerefMove` 以及 13+ 字段元组 `Default`）；2026-12-26 在 `af61b0992` 完成无种子冷自举与增量自举同哈希验证（`2f959390...`）及 `307/307` 编译器证明；[RFC-0006](./rfcs/0006-new-compiler-for-gate-4.md) 将 Gate 4 切换至新编译器，并将全部 5 组复现样例与 289 项 `rattle/tests/errors/` 接入 `scripts/gate4_end_to_end.py`（见 [`fixed/KD-007`](./tests/soundness_regressions/fixed/KD-007-contracts-that-say-less-than-they-read.md)） |
| `P0-04 / #1446` | `antt-bytes`, `antt-text`, `antt-tree`, `antt-values`, `antt-proved` (`books.rs:rank`), `antt-elab` (`second_reading.rs:strings`) | 全部 LEB128 解码器（含 `proved` 内核包装层 `books.rs:rank`）强制按位宽上限校验，拒绝 `2^64`/`2^128` 移位截断与未终止输入（PR `#15` 修前 4 个 crate，直推提交 `8e458abaa` 补齐 `books.rs` 与 `second_reading.rs`）。前 5 个 crate 在 Gate 2 CI 中跑 `cargo test`；`second_reading.rs` 仅用于 `--cfg antt_second_reading` 上游自检配置（正常构建不用），CI 对其跑 `cargo check`，回归单测（`5 passed; 0 failed`）已于本地 `nightly-2026-08-15` 实跑验证（见 [`fixed/P0-04`](./tests/soundness_regressions/fixed/P0-04-antt-deser-1446-1451-1452.md)） |
| `P0-04 / #1451` | `antt-formats` (`head.rs`) | 拒绝 `.oantt` 头部重复的单例字段行（防止“后者覆盖前者”篡改头信息；PR `#15`） |
| `P0-04 / #1452` | `antt-formats` (`rows.rs` `Interface::of_json` / `Object::takes` / `Rows::from`, `parts/index.rs:marks_of`) + `antt-elab` (`artifact.rs`, `carried/shelf.rs`) | 消除所有 `as u32` 与 `levels << LEVELS_AT` 静默截断，实测拒绝 `2^24` / `2^32` 越界值（PR `#15` 修 `rows.rs` 主解析器，直推提交 `8e458abaa` 补齐 `Object::takes`/`Rows::from`/`parts/index.rs`/`artifact.rs`/`carried/shelf.rs`）；完整补丁已同步提交社区 [openrattleorg/rattle#1321](https://github.com/openrattleorg/rattle/pull/1321) 并编入自举编译器 `b60672d0...` / `2f959390...` |
| `CI-SEC-01..05` | `.github/`, `scripts/`, `tasks/` | 改为默认全审 `.github/CODEOWNERS`；全量 `python3 -I` 阻断 `/unittest.py` 劫持；禁 `.cargo/config*` 阻断 Gate 2 伪造；开启 `--strict-tier2`、作用域校验与零未登记公开定理检查；接入 `test_bitmap64.c` |
| `SEC-01..05` | `scripts/`, `.github/`, `runtime/`, `tasks/` | 独立审查列出的五处门禁绕过全部关闭。`SEC-03`（空洞声明）由公开名称锁修复（[审计记录](./docs/audit_logs/2026-12-23-public-surface-lock.md)）；`SEC-01`（注释隐藏公理）、`SEC-02`（同名模块使 Python 测试空跑）、`SEC-04`（头文件使 C 测试空跑）与 `SEC-05`（漏锁的治理、技能与工作流文件）的修复与剩余边界见 [审计记录](./docs/audit_logs/2026-12-23-gate-bypasses.md)，攻击均已写成回归测试 |
| `SEC-06` | `scripts/run_c_suites.py` | Gate 3 检查的是 `gcc` 第一次展开后的头文件，而编译时 `gcc` 会再展开一次，所以头文件可以藏起一些指令，关掉锁定的测试。现在 `#` 的三种写法都按预处理指令检查，展开后的文字再展开一次必须不变，而且有没有测试都必须相同。由 Gemini 对 `v0.1.0` 的审计发现，攻击已写成回归测试（[审计记录](./docs/audit_logs/2026-12-27-gate3-second-expansion.md)） |
| `SEC-07` | `scripts/check_verdicts.py`、`rattle/library/` | Gate 4 说"标准库已证明"，却会接受任何在 `BUILD.bazel` 里列为 `unproved` 的模块，以及 `extern` 块里只声明、不证明的契约，还漏跑了检查静态量初值的 `typing` 步骤，所以库代码可以悄悄退出证明。现在 `check_verdicts.py` 列出现有的 12 个未证明模块和全部 `extern` 声明，多一个少一个都拒绝；它们的代码由 `SPEC_LOCK.sha256` 锁定，并确认编译器读的正是锁定的文件；`typing` 也逐个 crate 运行。运行时用到这些代码的程序本来就拿不到 `verdict`，所以 `slice_guard` 的结论不受影响（[审计记录](./docs/audit_logs/2026-12-27-what-the-library-leaves-unproved.md)） |
| `KD-002` | `prototypes/ffi_guard_python_demo/rattlex_bridge.py` | 改用 `ctypes.PyDLL`，调用期间一直持有 GIL，并拒绝无 GIL 的 Python；`.so` 改在 `mkdtemp` 私有目录里编译。测试确认调用期间没有别的线程运行。剩余边界仍由 `ASM-004` 承担：另一线程用 `readinto` 等不持锁的方式写同一缓冲区，或其他进程共享这块内存 |
| `KD-003` | `models/diff_fuzz/test_numa_kernel_diff.c` | `EFAULT`、`EINVAL` 等错误单列为 `RX_NUMA_ERR_FAILED`，合法参数遇到即失败；逐项核对传给内核的参数，并用 `get_mempolicy` 读回内核实际采用的策略。修复中另发现并改正：`maxnode` 传 64 会丢掉第 63 号节点，应传 65 |
| `KD-004` | `runtime/safetensors/safetensors_header.h`（原在 `test_safetensors_mmap.c` 内） | 解析器独立成头文件：接受 `__metadata__`，不限张量数与名称长度，拒绝重复名称与字段、无主字节和未对齐张量。与另一套读取器在近 18 万个文件上结论一致；三项的植入错误实验见 [审计记录](./docs/audit_logs/2026-12-23-planted-mistakes.md) |
