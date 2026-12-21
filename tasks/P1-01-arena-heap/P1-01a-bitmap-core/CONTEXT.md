# 零探索任务启动卡：P1-01a（64 槽位位图分配器核心）

- **所属主干节点**：[P1-01-arena-heap.md](../../../blueprint/phase1/P1-01-arena-heap.md)
- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L1 (P1-01a)`
- **冻结契约**：[SPEC.spec](./SPEC.spec)（**严禁修改**，受 `SPEC_LOCK.sha256` 保护）
- **预计耗时**：单个 \$20 AI 套餐 5 小时窗口内（典型 1–2 小时，~100 LOC）
- **目标等级**：`Tier 0`（实现 + 全边界单元测试；供 `P1-01b` 接续完成 AnTT 形式化证明）

---

## 1. 仅需阅读的文件（总计 < 200 行，无需全库 grep）

1. 本目录 [SPEC.spec](./SPEC.spec)（精确函数签名与后置条件）
2. 上级 [NorthStar.spec](../NorthStar.spec)（理解它在整个 Arena 堆证明链中的位置）
3. 根目录 [skills/rattlex/SKILL.md](../../../skills/rattlex/SKILL.md)（5 条红线）

---

## 2. 允许修改与禁止触碰的路径

- **允许创建/修改**：
  - `runtime/arena_heap/bitmap64.*`（核心实现文件，待 `P0-01` 上游合入后使用 RattleX 语法编写；在基线接入前可先提交参考原型与测试向量）
  - `runtime/arena_heap/tests/test_bitmap64.*`（覆盖边界的单元测试）
- **严禁触碰**：
  - `SPEC.spec`、`NorthStar.spec`、`SPEC_LOCK.sha256`、`TRUST_LEDGER.md`、`scripts/check_assumptions.py`

---

## 3. 必测边界条件清单

1. **空位图分配**：从 `bits == 0` 连续分配 64 次，返回索引严格覆盖 `0..63` 且互不重复；
2. **满位图拒绝**：第 65 次 `alloc_slot` 必须返回 `None`，且位图保持 `0xFFFF_FFFF_FFFF_FFFF`；
3. **释放再分配**：释放 `idx = 0`、`idx = 31`、`idx = 63` 后再分配，准确复用空闲槽且不影响其他 63 个槽位状态；
4. **防 Double-Free 与越界**：对未分配槽位调用 `free_slot` 必须返回 `Err(DoubleFree)`；对 `idx >= 64`（含 `64`、`255`）调用必须返回 `Err(OutOfRange)`；
5. **位运算无 UB**：使用 `ctz(!bits)`（trailing zeros of inverted mask）查找最低空闲位时，必须先判断 `bits == u64::MAX`，严禁对 `0` 调用未定义行为的 `ctz`。

---

## 4. 一键本地验收命令

```bash
./tasks/P1-01-arena-heap/P1-01a-bitmap-core/verify_task.sh
```

---

## 5. 可直接喂给 AI Agent 的开局提示词

> 请阅读 `tasks/P1-01-arena-heap/P1-01a-bitmap-core/SPEC.spec`、`CONTEXT.md` 和 `skills/rattlex/SKILL.md`。不要修改任何 `.spec` 文件，也不要添加任何未登记的 `axiom`/`assume`/`sorry`/`--unproved`。请按 `SPEC.spec` 实现 `SlabBitmap64` 核心分配/释放逻辑及覆盖全部 5 项边界条件的单元测试，完成后运行 `./tasks/P1-01-arena-heap/P1-01a-bitmap-core/verify_task.sh` 并确保全部通过。
