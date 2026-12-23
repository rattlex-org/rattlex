# 零探索任务启动卡：P1-03a（NUMA 系统调用白名单形式化模型与恒等性证明）

- **所属主干节点**：[P1-03-numa-hints.md](../../../blueprint/phase1/P1-03-numa-hints.md)
- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L1 (P1-03a)`
- **冻结契约**：[SPEC.spec](./SPEC.spec)（**严禁修改**，受 `SPEC_LOCK.sha256` 保护）
- **预计耗时**：单个 \$20 AI 套餐 5 小时窗口内（~120 LOC，极轻量，**推荐作为首个 Tier 2 样板任务**）
- **目标等级**：`Tier 2`（仅引用已登记的 `ASM-003`，零 `ASM-005`）

---

## 1. 仅需阅读的文件（总计 < 200 行）

1. 本目录 [SPEC.spec](./SPEC.spec)
2. 上级 [NorthStar.spec](../NorthStar.spec)
3. [TRUST_LEDGER.md](../../../TRUST_LEDGER.md)（核对 `ASM-003` 边界描述）

---

## 2. 允许修改与禁止触碰的路径

- **允许修改**：`verified_libs/rattlex_core/src/NumaModel.antt`
- **不要改**：`.spec`、`TRUST_LEDGER.md`、`scripts/` 和 `.github/`。只有新增公开定理时才更新两个锁文件，步骤见 [`docs/DEVELOPING.md` 第 6 节](../../../docs/DEVELOPING.md#6-adding-a-theorem-or-a-public-definition)

---

## 3. 核心要点

- 仅允许 `flags == 0` 的只读策略调整，绝不暴露 `MPOL_MF_MOVE_ALL` 等可能触发复杂跨进程权限或异常语义的高危标志；
- 在模型内部显式标注 `// ASSUME_ID(ASM-003)`，并证明 `numa_hint_preserves_memory_state`。

---

## 4. 一键本地验收命令

```bash
./tasks/P1-03-numa-hints/P1-03a-numa-syscall-model/verify_task.sh
```
