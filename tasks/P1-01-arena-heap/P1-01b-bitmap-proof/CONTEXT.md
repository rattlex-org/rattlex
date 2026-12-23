# 零探索任务启动卡：P1-01b（位图分配纯逻辑不重叠证明）

- **所属主干节点**：[P1-01-arena-heap.md](../../../blueprint/phase1/P1-01-arena-heap.md)
- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L2 (P1-01b)`
- **前置依赖**：仅依赖 [P1-01a/SPEC.spec](../P1-01a-bitmap-core/SPEC.spec) 的不透明签名（可与 `P1-01a` 并行推进！）
- **冻结契约**：[SPEC.spec](./SPEC.spec)（**严禁修改**，受 `SPEC_LOCK.sha256` 保护）
- **预计耗时**：单个 \$20 AI 套餐 5 小时窗口内（~150 LOC 纯逻辑证明，4 个定理）
- **目标等级**：`Tier 0.5`（独立 AnTT 双核数学模型，零 `sorry`/`admit`、零 `ASM-005`）$\rightarrow$ `Tier 1`/`Tier 2`（接入 `.rt` 源码与机器码 `verdict` 后晋级）

---

## 1. 仅需阅读的文件（总计 < 250 行）

1. 本目录 [SPEC.spec](./SPEC.spec)（4 条目标定理）
2. [../P1-01a-bitmap-core/SPEC.spec](../P1-01a-bitmap-core/SPEC.spec)（前置不透明接口）
3. [skills/rattlex/SKILL.md](../../../skills/rattlex/SKILL.md)

---

## 2. 允许修改与禁止触碰的路径

- **允许修改**：`verified_libs/rattlex_core/src/Bitmap64.antt`（规格的 4 条定理已经证完，见 [上级 README](../README.md)）
- **不要改**：`.spec`、`TRUST_LEDGER.md`、`scripts/` 和 `.github/`。只有新增公开定理时才更新两个锁文件，步骤见 [`docs/DEVELOPING.md` 第 6 节](../../../docs/DEVELOPING.md#6-adding-a-theorem-or-a-public-definition)

---

## 3. 证明拆分提示（防止上下文爆炸）

- 4 条定理几乎全部可以通过位运算单调引理（`bit_set`、`bit_clear`、`popcount_set_zero_bit`、`popcount_clear_one_bit`）直接归纳完成；
- 保持每条辅助位运算引理默认不透明（opaque），仅在目标定理内部局部展开，确保单次 AnTT 检验 < 3 秒。

---

## 4. 一键本地验收命令

```bash
./tasks/P1-01-arena-heap/P1-01b-bitmap-proof/verify_task.sh
```

---

## 5. 可直接喂给 AI Agent 的开局提示词

> 请阅读 `tasks/P1-01-arena-heap/P1-01b-bitmap-proof/SPEC.spec`、`CONTEXT.md` 和 `tasks/P1-01-arena-heap/P1-01a-bitmap-core/SPEC.spec`。`verified_libs/rattlex_core/src/Bitmap64.antt` 已经证明了 `SPEC.spec` 中的 4 条定理。请在其中完成我指定的改进，不得修改任何 `.spec` 文件，不得使用 `sorry`/`admit` 或未登记公理。完成后运行 `./tasks/P1-01-arena-heap/P1-01b-bitmap-proof/verify_task.sh` 确保全绿。
