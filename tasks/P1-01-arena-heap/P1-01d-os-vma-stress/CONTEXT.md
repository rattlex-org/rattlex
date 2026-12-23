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
- **不要改**：`.spec`、`TRUST_LEDGER.md`、`scripts/`、`.github/` 和两个锁文件。压测 `runtime/arena_heap/bench/vma_128gib_stress.c`（统计 `/proc/self/maps` 行数并验证峰值 VMA < 4,096）已上锁，要改它须由维护者审阅并更新 `SPEC_LOCK.sha256`

---

## 3. 核心防坑提示（已定位上游精确源码坐标）

- **上游精确根因**：[`rattle/library/heap/src/alloc.rt`](../../../rattle/library/heap/src/alloc.rt) 第 79–86、143–145、250–255、279–281 行。上游原本已具备 Mimalloc 风格的 2 MiB 小对象分段池；交替分配大块时每块各占一个映射，原因是在大块分配（`> 258048` 字节）路径中，`allocate_zeroed` 通过 `declining(size)` 向映射总长度追加 `DECLINING = 4096` 字节来向下层 `map_pages` 传递 `MADV_NOHUGEPAGE` 信号，而普通大块则申请 `MADV_HUGEPAGE`——Linux 拒绝合并相邻的异构巨页属性 VMA，`vm.max_map_count` 为 65,530 时，约 65,520 块之后分配就可能失败（[实测记录](../../../docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md)）。许多发行版的默认上限已调到 1,048,576；
- **修复方向**：为 4 种 `MemoryAttrClass` 分别维护独立连续大块虚拟地址段池（或将大块统一归入不交替翻转巨页属性的独立段），严禁在相邻虚拟地址上交替切换 `MADV_HUGEPAGE` / `MADV_NOHUGEPAGE`；
- 释放空段时采用延迟缓存（保留少量热段复用），避免高频 `mmap`/`munmap` 抖动。

---

## 4. 一键本地验收命令

```bash
./tasks/P1-01-arena-heap/P1-01d-os-vma-stress/verify_task.sh
```
