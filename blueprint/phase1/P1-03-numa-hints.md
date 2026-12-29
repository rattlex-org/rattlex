# 蓝图任务包 P1-03：NUMA 亲和性系统调用语义透明化

- **所属阶段**：Phase 1（目标发布 `v0.3` 或以后）
- **前置依赖**：`P0-02`（证明门禁 CI）
- **目标等级**：`Tier 2`（一步到位）
- **目标目录**：`models/linux_syscalls/numa/`、`runtime/numa_hint/`

---

## 1. 背景与痛点

在多路服务器（Dual/Quad-Socket）上运行大内存推理或高吞吐数据处理时，跨 NUMA 节点远程访存会带来严重带宽衰减。原版 `anthropics/rattle` 的 syscall 模型未包含 NUMA 策略调用（`mbind`、`set_mempolicy`），导致验证代码无法进行内存节点亲和性优化。

实际上，NUMA 亲和性调用属于典型的**功能语义透明（Semantic No-Op）性能优化提示**：无论调用成功还是被内核拒绝/降级，都不改变进程虚拟内存的读写逻辑结果。

---

## 2. 核心设计约束（冻结契约草案）

1. **受控系统调用白名单子集**：
   - 仅开放不改变虚拟地址映射归属与访问权限的安全标志组合（例如 `MPOL_PREFERRED`、`MPOL_BIND`、`MPOL_INTERLEAVE` 配合只作用于后续/已映射合法区间的受限标志）；
   - 严禁放行带有破坏性或越界修改语义的任意原始 syscall 透传。
2. **形式化语义建模**：
   - 在 `models/linux_syscalls/` 中，将 `NumaHint` 建模为**非确定性返回错误码（成功或错误）但严格保持内存状态恒等（`mem' == mem`）**的状态转移；
   - 显式关联已登记的 **`ASM-003`**（[TRUST_LEDGER.md](../../TRUST_LEDGER.md)）。
3. **目标机器接口对齐**：
   - 通过 `TargetMachine::OsCapabilityModel::apply_numa_hint` 暴露，在不支持 NUMA 的未来目标或容器受限环境下自动优雅退化为无操作返回。

---

## 3. 验收标准（Definition of Done）

1. 在 `models/linux_syscalls/` 中完成 `mbind` / `set_mempolicy` 受限子集的形式化模型与 AnTT 恒等性定理证明（Tier 2）；
2. 在真实 Linux 内核（含单节点环境及 `seccomp`/容器拒绝场景）运行真机差分测试：验证调用失败时优雅返回错误码、调用成功时虚拟内存内容与状态严格不变；
3. 与 `P1-01` 的 Arena 堆分配器联调，支持按 Arena 段粒度附加 NUMA 节点提示，零 `ASM-005` 债务。

---

## 4. 给 AI Agent 的执行提示

- 这是一个非常适合作为社区“首个 Tier 2 全闭环示范 PR”的轻量任务：状态转移极其简洁（重点在于严格校验传给内核的参数指针与掩码长度，避免传入非法用户态指针引发内核返回 `EFAULT` 之外的契约不一致）。
- 请在真机差分测试中覆盖无效节点掩码、未对齐地址、容器 `EPERM` 场景，确保与形式化模型的非确定性错误处理分支 100% 对齐。
