---
name: rattlex-contributor
description: Operational guide for AI Coding Agents implementing and formally verifying RattleX blueprint tasks without weakening contracts or introducing unregistered axioms.
---

# RattleX AI Agent 开发与证明协作规范（SKILL.md）

当你作为 AI Coding Agent 协助开发者推进 RattleX 蓝图节点（`P1-01`、`P1-02` 等）时，**必须严格遵守以下铁律与工作流**。

---

## 一、五条不可逾越的红线

1. **严禁私自弱化或修改已冻结契约（`.spec` / 公共 `requires` & `ensures`）**：
   - 绝对禁止为了让证明更容易通过，就把 `requires` 改严（甚至隐式变成不可满足条件），或把 `ensures` 改松。
   - 若确实发现契约设计存在缺陷，必须停止编码，向人类维护者汇报并走 `rfcs/` 流程。
   - `.spec` 里的加、减、乘按整数计算，不回绕；`u64` 只限定变量的取值范围。实现必须自己证明或检查不溢出（[RFC-0003](../../rfcs/0003-pending-goals.md) 第 2.4 节）。
2. **严禁夹带未登记的公理、假设或 `--unproved`**：
   - 不允许偷偷插入 `axiom`、`assume`、`sorry`、`admit` 或 `--unproved`。
   - 仅当蓝图明确允许 **Tier 0** 阶段过渡，且在 `TRUST_LEDGER.md` 中存在对应 `ACTIVE` 编号时，才允许使用 `ASSUME_TODO(ASM-005)` 并附上清晰的消除计划。
   - 证明只能写在门禁会检查的地方，见 [`docs/DEVELOPING.md`](../../docs/DEVELOPING.md#7-where-proofs-go-and-how-to-prove-a-pending-goal) 第 7 节。任务目录里有 `goal/` 时，只改其中的 `Proof.antt`，不改 `Goal.antt`。
   - `rattlex_core` 和 `Goal.antt` 里不用容易被误读的写法，见同一文件第 6 节的 [Notation](../../docs/DEVELOPING.md#notation)。
3. **严禁向目标无关层泄漏 `x86-64` 硬编码**：
   - `compiler/mir/`、`verified_libs/*.spec` 与通用运行时逻辑不得直接硬编码 x86 寄存器或指令名（[NORTH_STAR](../../NORTH_STAR.md) 的架构前置约束）。[RFC-0001](../../rfcs/0001-target-machine-interface.md) 的接口设计仍是草稿，供参考。
4. **任何硬件/系统调用模型改动必须配套真机差分测试**：
   - 形式化证明通过只说明“代码符合模型”，绝不代表“模型符合真实 CPU/Linux 内核”。新增指令或 syscall 建模后，必须运行并扩充 `models/diff_fuzz/` 差分套件。
5. **遵守上游 Apache-2.0 第 4(b) 条**：
   - 凡修改来自 `anthropics/rattle` 的原有文件，必须保留原版权声明，并在文件顶部追加 RattleX 修改说明与当前任务 ID。

---

## 二、标准五步工作流

1. **读任务包与账本**：
   - 先阅读目标任务文件（如 `blueprint/phase1/P1-01-arena-heap.md`）、[NORTH_STAR.md](../../NORTH_STAR.md) 与 [TRUST_LEDGER.md](../../TRUST_LEDGER.md)。
   - 确认本次提交的目标等级（Tier 0 / Tier 1 / Tier 2）与允许触碰的目录范围。
2. **小步实现 + 增量验证**：
   - 保持证明结构模块化与默认不透明（opaque-by-default），避免展开无关引理导致上下文与检查时间爆炸。
   - 每次改动后运行快速增量校验，确保不破坏亚秒级开发反馈闭环。
3. **运行假设门禁扫描**：
   ```bash
   python3 -I scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --strict-tier2 --root .
   python3 -I scripts/check_proofs.py   # 改过 `.antt` 时；要先构建 `antt` 和 `antt-core`
   python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts   # 改过 `.rt` 程序或它的证明时
   ```
   适用的每一条都必须返回退出码 `0`。
4. **运行真机/压力/差分测试**：
   - 对内存分配器运行大内存 VMA 压测；
   - 对 FFI 守卫运行畸形输入（空指针、未对齐、越界长度、整数溢出）模糊测试；
   - 对指令/syscall 模型运行真实硬件/内核差分测试。
5. **整理可复现 PR 报告**：
   - 输出修改文件清单、门禁脚本输出、证明耗时变化、基准测试结果，以及（若仍处 Tier 0）剩余 `ASM-005` 债务清单，交由人类维护者审核并签署 DCO（`git commit -s`）。
