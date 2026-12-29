# 蓝图任务包 P1-01：大块连续 Arena / Slab 堆分配器

- **所属阶段**：Phase 1（目标发布 `v0.3` 或以后）
- **前置依赖**：`P0-02`（证明门禁 CI）
- **目标等级**：`Tier 0`（压测达标） $\rightarrow$ `Tier 2`（机器码级内存安全证明）
- **目标目录**：`runtime/arena_heap/`（协议：`Apache-2.0 WITH LLVM-exception`）

---

## 1. 背景与痛点

在原版 `anthropics/rattle` 的堆分配策略中，混合分配不同属性（例如清零/未初始化及不同巨页标记）的大缓冲区会导致 Linux 虚拟内存区域（VMA）被频繁切分，每个 1.5 MiB 以上的块各占一个映射。内核上限 `vm.max_map_count` 为 `65530` 时，约 65,520 块之后分配就可能失败（[实测记录](../../docs/audit_logs/2026-12-22-bootstrap-and-compiler-proofs.md)；许多发行版的默认上限已调到 1,048,576），严重制约大内存系统服务与模型权重处理。

### 1.1 遇到上限时怎么办

`v0.2` 不改堆。如果程序真的碰到这个上限，可以先调高它：

```bash
sysctl vm.max_map_count                        # 看当前的上限
sudo sysctl -w vm.max_map_count=1048576        # 立即生效，重启后失效
echo 'vm.max_map_count = 1048576' | sudo tee /etc/sysctl.d/90-max-map-count.conf   # 重启后仍有效
```

这需要管理员权限，对整台机器生效。每个映射都会多占一点内核内存，所以只在需要时调高。

---

## 2. 推荐参考架构

- **`mimalloc` / `jemalloc`**：按大块对齐虚拟地址段（Segment / Arena，例如 `32 MiB` 或 `64 MiB` 对齐）向 OS 批量保留，避免为中小对象或不同属性缓冲区反复调用零散 `mmap`/`madvise`。
- **`snmalloc`**：严格的分区隔离与简洁元数据结构，极大降低内存不变量的形式化证明复杂度。

---

## 3. 核心设计约束（冻结契约草案）

1. **属性分区隔离**：将不同内存属性（例如普通 4 KiB 页池、2 MiB 巨页池、大对象独占段）分别放在**相互独立的 Arena 地址池**内，严禁在相邻虚拟地址上交替翻转 `madvise` 标志切分 VMA。
2. **目标机器解耦**：页大小、巨页粒度与底层地址保留调用必须通过 `TargetMachine::OsCapabilityModel` 注入，不得硬编码 x86-64 / Linux syscall 号。
3. **核心形式化不变式（Tier 1 / Tier 2 目标）**：
   - **互不重叠（Disjointness）**：任意两个处于活跃分配状态的内存块 $[p_1, p_1 + s_1)$ 与 $[p_2, p_2 + s_2)$ 严格不相交；
   - **对齐保证（Alignment）**：返回指针满足调用方请求的对齐要求 $2^k$；
   - **边界有界（Arena Containment）**：每个已分配块均严格落在已向 OS 合法申请的某个 Arena 段边界内；
   - **无释放后使用（No Double-Free / UAF Metadata Corruption）**：空闲链表/位图元数据更新保持结构合法性。

---

## 4. 验收标准（Definition of Done）

- **Tier 0 验收**：
  1. 在 Linux x86-64 环境下运行混合大内存压力测试（模拟清零与未初始化张量缓冲区反复申请/释放，总量突破 **128 GiB** 虚拟/物理规模），零 OOM 崩溃；
  2. 通过 `/proc/self/maps` 采样验证，整个压测过程中进程总 VMA 数量严格保持在 **< 4,096**（远低于 `vm.max_map_count = 65530`）；
  3. 基准吞吐不劣于原版堆分配器，且通过 `scripts/check_assumptions.py`（仅允许显式登记 `ASM-005` 过渡）。
- **Tier 2 验收**：
  1. 消除全部 `ASM-005` 临时假设；
  2. 上述四条核心内存不变式在 AnTT 中完成端到端机器码证明；
  3. 增量编译耗时无显著退化。

---

## 5. 给 AI Agent 的执行提示

- 先写完极简、无复杂锁竞争的单线程 Arena 分配器模型与不变式证明，再分层加入线程本地缓存（Thread-Local Arena），避免一步引入复杂并发分离逻辑。
- 元数据推荐使用固定步长位图（Bitmap）而非复杂红黑树，可把 AnTT 中的归纳证明长度压缩一个数量级。
