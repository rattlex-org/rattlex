# 零探索任务启动卡：P1-01c（段虚拟地址精化、对齐与无溢出证明）

- **所属主干节点**：[P1-01-arena-heap.md](../../../blueprint/phase1/P1-01-arena-heap.md)
- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L3 (P1-01c)`
- **冻结契约**：[SPEC.spec](./SPEC.spec)（**严禁修改**，受 `SPEC_LOCK.sha256` 保护）
- **预计耗时**：单个 \$20 AI 套餐 5 小时窗口内（~120 LOC 实现 + 算术证明）
- **目标等级**：`Tier 0.5`（独立 AnTT 模型）$\rightarrow$ `Tier 1` / `Tier 2`（接入 `.rt` 源码与机器码 `verdict` 后晋级，零 `ASM-005`）

---

## 1. 仅需阅读的文件（总计 < 200 行）

1. 本目录 [SPEC.spec](./SPEC.spec)
2. 上级 [NorthStar.spec](../NorthStar.spec)
3. [skills/rattlex/SKILL.md](../../../skills/rattlex/SKILL.md)

---

## 2. 允许修改与禁止触碰的路径

- **允许创建/修改**：
  - `runtime/arena_heap/segment_addr.*`
  - `runtime/arena_heap/proofs/segment_addr_proof.antt`
- **严禁触碰**：所有 `.spec`、`SPEC_LOCK.sha256`、`TRUST_LEDGER.md`、`scripts/check_assumptions.py`

---

## 3. 核心实现与证明要点

1. `slot_ptr` 与 `ptr_to_slot` 的所有算术均在 `u64` 上进行，必须证明在 `valid_segment(s)` 前提下**绝不发生无符号 64 位整数回绕**；
2. `ptr_to_slot` 必须同时校验 `ptr >= base_addr`、`ptr < base_addr + seg_size` 以及 `(ptr - base_addr) % block_size == 0`（对任意非对齐或越界野生指针必须返回 `None`）；
3. `distinct_slots_disjoint_ranges` 按 `i < j` 或 `j < i` 分类讨论，由线性算术单调性一步证出。

---

## 4. 一键本地验收命令

```bash
./tasks/P1-01-arena-heap/P1-01c-segment-addr/verify_task.sh
```

---

## 5. 可直接喂给 AI Agent 的开局提示词

> 请阅读 `tasks/P1-01-arena-heap/P1-01c-segment-addr/SPEC.spec`、`CONTEXT.md` 和 `skills/rattlex/SKILL.md`。请实现 `slot_ptr`、`ptr_to_slot` 并证明 `SPEC.spec` 中的全部后置条件与 `distinct_slots_disjoint_ranges` 定理，确保零 `u64` 溢出与零未登记公理。完成后运行 `./tasks/P1-01-arena-heap/P1-01c-segment-addr/verify_task.sh`。
