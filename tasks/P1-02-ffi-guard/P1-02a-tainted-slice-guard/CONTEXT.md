# 零探索任务启动卡：P1-02a（污点切片边界校验器与不重叠证明）

- **所属主干节点**：[P1-02-ffi-guard.md](../../../blueprint/phase1/P1-02-ffi-guard.md)
- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L1 (P1-02a)`
- **冻结契约**：[SPEC.spec](./SPEC.spec)（**严禁修改**，受 `SPEC_LOCK.sha256` 保护）
- **预计耗时**：单个 \$20 AI 套餐 5 小时窗口内（~140 LOC 纯函数 + 算术证明）
- **目标等级**：`Tier 0.5`（独立 AnTT 模型）$\rightarrow$ `Tier 2`。当前仍为 `Tier 0.5`：机器码 `verdict` 已完成（[`verified_libs/slice_guard/`](../../../verified_libs/slice_guard/)），还差 `Tier 1` 和 `Tier 2` 都要求的双内核检查

---

## 1. 仅需阅读的文件（总计 < 220 行）

1. 本目录 [SPEC.spec](./SPEC.spec)
2. 上级 [NorthStar.spec](../NorthStar.spec)
3. [skills/rattlex/SKILL.md](../../../skills/rattlex/SKILL.md)

---

## 2. 允许修改与禁止触碰的路径

- **允许创建/修改**：
  - `runtime/ffi_guard/slice_guard.h`（C 参考实现）
  - `verified_libs/rattlex_core/src/SliceGuard.antt`（模型与证明）
  - `verified_libs/slice_guard/` 的 `src/` 和 `proofs/`（带机器码证明的程序），但其中的 `Guarantee.antt` 上了锁
- **不要改**：`.spec`、`TRUST_LEDGER.md`、`scripts/` 和 `.github/`。只有新增公开定理时才更新两个锁文件，步骤见 [`docs/DEVELOPING.md` 第 6 节](../../../docs/DEVELOPING.md#6-adding-a-theorem-or-a-public-definition)

---

## 3. 核心防坑要点

- 严格区分**空切片（`elem_count == 0`）**与非空切片：C/Python 生态常对 0 长度缓冲区传 `NULL` 或哨兵指针，允许 `elem_count == 0` 时安全通过（返回 `byte_len == 0`），绝不对其解引用；
- 规格里的乘法按整数计算，不回绕（[RFC-0003](../../../rfcs/0003-pending-goals.md) 第 2.4 节）。例如 2^61 个 8 字节元素共 2^64 字节，必须报 `ByteLengthOverflow`，不能当成长度 0；
- 必须先用 `checked_mul` 或 `elem_count > u64::MAX / elem_size` 判溢出，再判 `ptr > u64::MAX - byte_len` 防止地址回绕；
- 全部校验代码保持**零堆分配、零循环、纯直线分支**，以便 AnTT 极速证明。

---

## 4. 一键本地验收命令

```bash
./tasks/P1-02-ffi-guard/P1-02a-tainted-slice-guard/verify_task.sh
```
