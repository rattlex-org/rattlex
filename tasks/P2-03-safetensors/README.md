# P2-03 微任务切片地图：`safetensors` 权重

`P2-03` 的终点是一个端到端经过机器码验证的零拷贝加载器。`v0.2` 先做其中能独立交付的一片：**文件头检查器**。设计与理由见 [RFC-0007](../../rfcs/0007-safetensors-header-check.md)。

## 顶层归约证明链

详见冻结契约 [NorthStar.spec](./NorthStar.spec)。

## 切片

| 子任务 ID | 目录入口 | 预计产出 | 目标等级 | 当前状态 |
| :--- | :--- | :--- | :--- | :--- |
| **`P2-03a`** | [P2-03a-header-check/](./P2-03a-header-check/) | `safetensors_check`：从标准输入读一个文件，判断文件头对不对 | Tier 0.5 $\rightarrow$ Tier 2 | `Done`（[模型](../../verified_libs/rattlex_core/src/SafeTensorsHeader.antt)和[程序](../../verified_libs/safetensors_check/)，随 `v0.2` 发布） |
| 其余部分 | 尚未切分 | 把张量内容交给调用者。依赖 `P2-01` 的只读映射，须另有 RFC | Tier 2 | `Planned`（`v0.3` 或以后） |
