# 零探索任务启动卡：P1-02b（`#[export_guarded_c]` 自动守卫包装代码生成）

- **所属主干节点**：[P1-02-ffi-guard.md](../../../blueprint/phase1/P1-02-ffi-guard.md)
- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L2 (P1-02b)`
- **前置依赖**：`P1-02a`、`P0-01`（上游编译器接入）、`RFC-0001` `CallingConv & GuardABI`
- **冻结契约**：[SPEC.spec](./SPEC.spec)（**严禁修改**，受 `SPEC_LOCK.sha256` 保护）
- **预计耗时**：单个 \$20 AI 套餐 5 小时窗口内（~180 LOC 编译器 MIR 包装 Pass）
- **目标等级**：`Tier 0`（可导出 `.so` 且保留内层验证） $\rightarrow$ `Tier 2`（包装器机器码证明闭环）

---

## 1. 仅需阅读的文件（总计 < 320 行）

1. 本目录 [SPEC.spec](./SPEC.spec)
2. [../P1-02a-tainted-slice-guard/SPEC.spec](../P1-02a-tainted-slice-guard/SPEC.spec)
3. [rfcs/0001-target-machine-interface.md](../../../rfcs/0001-target-machine-interface.md)

---

## 2. 允许修改与禁止触碰的路径

- **暂不能开工**：实现要改上游的 `rattle/compiler/`，而 CI 还不会编译它。开工前先提 RFC，定下改哪些文件、怎样验收
- **不要改**：`.spec`、`TRUST_LEDGER.md`、`scripts/`、`.github/` 和两个锁文件

---

## 3. 设计约束

- 仅在 MIR 层为标注了 `#[export_guarded_c]` 的函数生成一层薄包装函数，绝不修改或削弱被包装核心函数的原有证明义务；
- 显式关联 `TRUST_LEDGER.md` 中的 **`ASM-004`**，严禁在生成代码或构建脚本中插入未标注的证明跳过开关。

---

## 4. 一键本地验收命令

```bash
./tasks/P1-02-ffi-guard/P1-02b-abi-wrapper-codegen/verify_task.sh
```
