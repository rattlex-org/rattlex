# 零探索任务启动卡：P1-01d（OS 属性分区段池与 >128 GiB VMA 压测）

- **所属主干节点**：[P1-01-arena-heap.md](../../../blueprint/phase1/P1-01-arena-heap.md)
- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L4 (P1-01d)`
- **前置依赖**：`P1-01a`、`P1-01c` 与 `RFC-0001` `OsCapabilityModel`
- **冻结契约**：[SPEC.spec](./SPEC.spec)（**严禁修改**，受 `SPEC_LOCK.sha256` 保护）
- **预计耗时**：单个 \$20 AI 套餐 5 小时窗口内（~180 LOC 集成 + Linux 压测脚本）
- **目标等级**：`Tier 0`（>128 GiB 压测过关） $\rightarrow$ `Tier 2`（消除 `ASM-005`）

---

## 1. 仅需阅读的文件（总计 < 300 行）

1. 本目录 [SPEC.spec](./SPEC.spec)
2. 上级 [NorthStar.spec](../NorthStar.spec) & [P1-01c/SPEC.spec](../P1-01c-segment-addr/SPEC.spec)
3. [rfcs/0001-target-machine-interface.md](../../../rfcs/0001-target-machine-interface.md)

---

## 2. 允许修改与禁止触碰的路径

- **允许创建/修改**：
  - `runtime/arena_heap/os_pool.*`（参考 `mimalloc` / `snmalloc` MIT 算法，通过 `TargetMachine::OsCapabilityModel` 批量申请 32/64 MiB 对齐段）
  - `runtime/arena_heap/bench/vma_128gib_stress.*`（统计 `/proc/self/maps` 行数并验证峰值 VMA < 4,096）
- **严禁触碰**：所有 `.spec`、`SPEC_LOCK.sha256`、`TRUST_LEDGER.md`、`scripts/check_assumptions.py`

---

## 3. 核心防坑提示

- 严禁在同一个大段内的子区间上反复切换 `MADV_HUGEPAGE` / `MADV_NOHUGEPAGE`——这是原版触发 Linux VMA 碎片爆炸的核心元凶；必须为 4 种 `MemoryAttrClass` 各自维护独立段池；
- 释放空段时采用延迟缓存（如保留少量热段复用），避免高频 `mmap`/`munmap` 抖动。

---

## 4. 一键本地验收命令

```bash
./tasks/P1-01-arena-heap/P1-01d-os-vma-stress/verify_task.sh
```
