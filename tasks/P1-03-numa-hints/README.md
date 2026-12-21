# P1-03 微任务切片地图：NUMA 亲和性系统调用语义透明化

本目录将 [P1-03-numa-hints.md](../../blueprint/phase1/P1-03-numa-hints.md) 拆分为 2 个最轻量的 5 小时原子微任务——**最适合作为 RattleX 首个端到端 Tier 2 样板 PR！**

## 顶层归约证明链

详见冻结契约 [NorthStar.spec](./NorthStar.spec)：

$$\text{P1-03a} \land \text{P1-03b} \implies \text{NumaHintGoal}$$

## 两个 5 小时原子切片

| 子任务 ID | 目录入口 | 预计产出 | 上下文预算 | 目标等级 | 状态 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`P1-03a`** | [P1-03a-numa-syscall-model/](./P1-03a-numa-syscall-model/) | 受控 `mbind`/`set_mempolicy` 白名单形式化模型 + `mem' == mem` 恒等性证明（~120 LOC） | < 250 LOC | Tier 2 | `Open` |
| **`P1-03b`** | [P1-03b-numa-kernel-diff/](./P1-03b-numa-kernel-diff/) | Linux 真机内核差分测试（含 `EPERM`/容器受限退化）+ `OsCapabilityModel` 封装（~130 LOC） | < 250 LOC | Tier 2 | `Open` |
