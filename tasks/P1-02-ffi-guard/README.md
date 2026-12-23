# P1-02 微任务切片地图：污点边界类型与 `.so` 自动守卫包装器

本目录将 [P1-02-ffi-guard.md](../../blueprint/phase1/P1-02-ffi-guard.md) 拆分为 3 个可在 **\$20 AI 套餐单个 5 小时窗口内独立完成**的原子微任务，消除“导出 `.so` 就整包退化为 `--unproved`”的痛点。

## 顶层归约证明链

详见冻结契约 [NorthStar.spec](./NorthStar.spec)：

$$\text{P1-02a} \land \text{P1-02b} \land \text{P1-02c} \implies \text{GuardedSoBoundaryGoal}$$

## 三个 5 小时原子切片

| 子任务 ID | 目录入口 | 预计产出 | 上下文预算 | 目标等级 | 当前状态 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`P1-02a`** | [P1-02a-tainted-slice-guard/](./P1-02a-tainted-slice-guard/) | `TaintedSlice` 纯边界校验器（非空、对齐、无溢出、读写不重叠）+ 证明（**首个 `.rt` 机器码 `verdict`：[`slice_guard`](../../verified_libs/slice_guard/)**） | < 300 LOC | Tier 0.5 $\rightarrow$ 2 | `Tier 0.5 AnTT (10 thms) + Machine-Code Verdict + Tier 0 C Done` |
| **`P1-02b`** | [P1-02b-abi-wrapper-codegen/](./P1-02b-abi-wrapper-codegen/) | `#[export_guarded_c]` 自动包装代码生成，衔接 `P1-02a` 与内层 `requires`（~180 LOC） | < 400 LOC | Tier 0 $\rightarrow$ 2 | `Blocked (needs an RFC first)` |
| **`P1-02c`** | [P1-02c-python-zlib-bridge/](./P1-02c-python-zlib-bridge/) | Python Buffer Protocol 零拷贝调用原型 + 畸形输入模糊测试（~150 LOC） | < 400 LOC | Tier 0 $\rightarrow$ 2 | `Tier 0 Prototype Done (KD-002 待修 PyDLL)` |
