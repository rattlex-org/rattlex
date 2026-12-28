# P1-01 微任务切片地图：大块 Arena / Slab 堆分配器

本目录示范如何按照 [TASK_SLICING_GUIDE.md](../../docs/TASK_SLICING_GUIDE.md) 的**“倒推归约 + 四刀切片法”**，将 [P1-01-arena-heap.md](../../blueprint/phase1/P1-01-arena-heap.md) 拆成 4 个上下文 $\le$ 1,500 行、本地验证 `< 5` 秒的原子微任务（`.rt` 堆改造顺延到 `v0.3` 或以后）。

## 顶层归约证明链

详见冻结契约 [NorthStar.spec](./NorthStar.spec)：

$$\text{P1-01a} \land \text{P1-01b} \land \text{P1-01c} \land \text{P1-01d} \implies \text{ArenaHeapTopLevelGoal}$$

## 四个原子切片

| 子任务 ID | 目录入口 | 预计产出 | 上下文预算 | 目标等级 | 当前状态 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`P1-01a`** | [P1-01a-bitmap-core/](./P1-01a-bitmap-core/) | 64 槽位位图空闲块查找/分配/释放纯实现 + 单测（~100 LOC） | < 300 LOC | Tier 0 | `Tier 0 C Prototype Done (.rt Open, v0.3+)` |
| **`P1-01b`** | [P1-01b-bitmap-proof/](./P1-01b-bitmap-proof/) | 纯逻辑层证明位图 `alloc`/`free` 不重叠与基数守恒（~150 LOC） | < 300 LOC | Tier 0.5 $\rightarrow$ 2 | `Tier 0.5 AnTT Model Done (11 thms)` |
| **`P1-01c`** | [P1-01c-segment-addr/](./P1-01c-segment-addr/) | 将槽位索引精化为对齐虚拟地址段，证无 `u64` 溢出与对齐（~120 LOC） | < 300 LOC | Tier 0.5 $\rightarrow$ 2 | `可以认领：只剩 ptr_to_slot，目标已上锁` |
| **`P1-01d`** | [P1-01d-os-vma-stress/](./P1-01d-os-vma-stress/) | 属性分区 OS 段池 + >128 GiB VMA 压测（已完成 17 组真实 `.rt` `library/heap` 实测，见 [审计记录](../../docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md)） | < 400 LOC | Tier 0 $\rightarrow$ 2 | `Tier 0 C Sim + 17-Case Real .rt Probe Done (.rt 改造排入 v0.3+)` |
