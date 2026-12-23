# 零探索任务启动卡：P1-03b（Linux 内核真机差分测试与运行时封装）

- **所属主干节点**：[P1-03-numa-hints.md](../../../blueprint/phase1/P1-03-numa-hints.md)
- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L2 (P1-03b)`
- **前置依赖**：`P1-03a`
- **冻结契约**：[SPEC.spec](./SPEC.spec)（**严禁修改**，受 `SPEC_LOCK.sha256` 保护）
- **预计耗时**：单个 \$20 AI 套餐 5 小时窗口内（~130 LOC 运行时封装 + 真机内核差分测试）
- **目标等级**：`Tier 2`（零 `ASM-005`）

---

## 1. 仅需阅读的文件（总计 < 220 行）

1. 本目录 [SPEC.spec](./SPEC.spec)
2. [../P1-03a-numa-syscall-model/SPEC.spec](../P1-03a-numa-syscall-model/SPEC.spec)
3. [rfcs/0001-target-machine-interface.md](../../../rfcs/0001-target-machine-interface.md)

---

## 2. 允许修改与禁止触碰的路径

- **允许创建/修改**：
  - `runtime/numa_hint/apply_hint.*`
- **不要改**：`.spec`、`TRUST_LEDGER.md`、`scripts/`、`.github/` 和两个锁文件。差分测试 `models/diff_fuzz/test_numa_kernel_diff.c` 已上锁，要改它须由维护者审阅并更新 `SPEC_LOCK.sha256`

---

## 3. 真机差分测试必覆盖场景

1. 正常页对齐匿名映射区 + 合法节点掩码（如 node 0）：返回 `Ok(())` 或容器下 `Err(PermissionDenied)`，且映射区随机填充字节的 SHA-256 前后完全一致；
2. 非页对齐地址/长度：用户态参数守卫直接拦截返回 `Err(InvalidRange)`，不发 syscall；
3. 无效空掩码（`nodemask == 0` 且 `mode != Default`）：返回 `Err(InvalidMask)`；
4. 与 `P1-01` Arena 段（32 MiB）集成调用验证无 VMA 异常翻倍。

---

## 4. 一键本地验收命令

```bash
./tasks/P1-03-numa-hints/P1-03b-numa-kernel-diff/verify_task.sh
```
