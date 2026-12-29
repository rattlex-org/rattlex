# P1-03 微任务切片地图：NUMA 亲和性系统调用语义透明化

本目录将 [P1-03-numa-hints.md](../../blueprint/phase1/P1-03-numa-hints.md) 拆分为 2 个上下文 $\le$ 1,500 行、本地验证 `< 5` 秒的原子微任务。注：首个双核 `Tier 2` 样板已由 `P1-02a`（[`slice_guard`](../../verified_libs/slice_guard/)）先行落地；上游 `rattle/logic/linux/calls/src/Calls.antt:538` 目前禁用 `mbind`，故 `P1-03` 的 `.rt` 运行时接线排入 `v0.3` 或以后。

## 顶层归约证明链

详见冻结契约 [NorthStar.spec](./NorthStar.spec)：

$$\text{P1-03a} \land \text{P1-03b} \implies \text{NumaHintGoal}$$

## 两个原子切片

| 子任务 ID | 目录入口 | 预计产出 | 上下文预算 | 目标等级 | 当前状态 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`P1-03a`** | [P1-03a-numa-syscall-model/](./P1-03a-numa-syscall-model/) | 受控 `mbind`/`set_mempolicy` 白名单模型（下游复用上游 `X86User.Linux.Mm.Mlock.mbind`，在 `v0.3` 或以后放开 `Calls.antt` 并接入 `rattle/library/os`） | < 250 LOC | Tier 0.5 $\rightarrow$ 2 | `Tier 0.5 AnTT Model Done (.rt 接线排入 v0.3+)` |
| **`P1-03b`** | [P1-03b-numa-kernel-diff/](./P1-03b-numa-kernel-diff/) | Linux 真机内核差分测试（含 `EPERM`/容器受限退化）+ `OsCapabilityModel` 封装（~130 LOC） | < 250 LOC | Tier 0 $\rightarrow$ 2 | `Tier 0 C Diff Done` |
