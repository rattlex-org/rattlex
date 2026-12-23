# RattleX 北极星目标（NORTH_STAR.md）

> **Many Machines. One Contract. Verified by Design.**

本文件定义 RattleX 的**最终改进目标、分代验收边界与明确的 Non-Goals**。任何架构决策、RFC 评审与蓝图节点排期都以本文件为最高准绳。

---

## 一、v1.0 最终改进目标（x86-64 Linux 生产级闭环）

v1.0 的核心目标是：**基于 `anthropics/rattle` 的现有编译器、AnTT 与 `x86-model`，在 `x86-64 Linux` 平台上实现工业级高保障闭环，正面消除大内存、权重加载、量化计算、生态互操作与可信基未审计五大瓶颈；同时在编译器与模型层预留跨架构接口，为 v2.0 铺平道路。**

### 支柱 A：生产级可信基与审计公信力
- **终态**：摘掉“未审计研究预览版”标签，具备可独立复核的证明链路与透明信任边界。
- **v1.0 量化验收标准**：
  1. 独立实现一套极简第二证明校验内核（用独立精简 Rust 或 Lean 4 重写，TCB 代码行数严格受控），CI 发布模式强制执行**双核交叉验签**；
  2. 仓库中所有新增的 x86-64 指令与 Linux syscall 形式化模型均通过**真机/真实内核百万级随机差分模糊测试（Differential Fuzzing）**；
  3. `TRUST_LEDGER.md` 中所有核心模块达到 **Tier 2**，零未登记公理或隐式 `--unproved`。

### 支柱 B：大内存与高速零拷贝 IO 底座（里程碑 `NS-1`）
- **终态**：彻底解除大块内存“每块各占一个映射”的碎片瓶颈，在最小安全 syscall 子集内支持百 GB 级模型权重与大规模数据零拷贝加载。
- **v1.0 量化验收标准**：
  1. 重构后的 Arena/Slab 堆分配器在单机 **>128 GiB** 持续混合分配（清零/未初始化/多尺寸循环）压测中零 OOM，且 VMA 数量增长严格有界（远低于 Linux 默认 `vm.max_map_count = 65530`）；
  2. 在 `models/linux_syscalls` 中完成只读不可变 `mmap`（`PROT_READ | MAP_PRIVATE`）、页对齐同步 `O_DIRECT` 与 NUMA 透明性能提示（`mbind`/`set_mempolicy`）的形式化建模；
  3. 交付端到端机器码级验证（Tier 2）的零拷贝 **`safetensors` 权重加载器**，加载真实百 GB 级开源权重时性能与原生 C/Rust 持平，且数学证明免疫畸形头、整数溢出与重叠偏移越界。

### 支柱 C：现代数值与量化算力（里程碑 `NS-2`）
- **终态**：支持低精度数值类型、误差上界契约与高性能 SIMD/VNNI 微内核，在保持机器码安全的同时释放现代 CPU 算力。
- **v1.0 量化验收标准**：
  1. 参考 `Flocq` 在 MIR 与 AnTT 中原生引入参数化低精度浮点表示（`f16`、`bf16`、`fp8 E4M3/E5M2`）；
  2. 支持在 `ensures` 契约中声明数值误差上界（$|\hat{y} - y| \le \varepsilon$）及无 NaN / 无溢出不变式；
  3. 补齐 `x86-model` 中 AVX-512 / VNNI（含 `vpdpbusd` 与向量类型转换）指令建模，引入逐次翻译验证（Translation Validation），交付高性能 CPU 量化 GEMM 验证微内核，性能逼近 `oneDNN` / `ggml` 同指令集实现。

### 支柱 D：不丢失证明的现实生态互操作
- **终态**：打破“封闭单进程孤岛”，将经过机器码验证的核心无缝嵌入 Python / PyTorch / C++ / Rust 生产服务。
- **v1.0 量化验收标准**：
  1. 类型系统引入污点边界类型（参考 `RLBox`）与编译期自动生成的 ABI 守卫层（Guarded FFI Wrapper）；
  2. 导出 `.so` 时在入口自动校验外部指针非空、对齐、长度不越界及生命周期约束，检验通过后直接满足内部 `requires` 前置条件，内部核心保持 **Tier 2** 证明（杜绝一导 `.so` 即整包退回 `--unproved`）；
  3. 标准 Python / PyTorch 进程可直接 `import` 并零拷贝传入张量缓冲区调用 RattleX 验证算子与加载器。

### 架构前置约束（面向 v2.0）
- 从 Phase 0 开始通过 [RFC-0001](./rfcs/0001-target-machine-interface.md) 确立**目标机器抽象接口（Target Machine Interface）**，严禁在前端、MIR、契约层与通用标准库中硬编码 x86-64 专属细节。

---

## 二、v2.0 远期目标（多机器与异构验证，里程碑 `NS-3`）

在 v1.0 站稳生产级公信力后，基于预留的 Target Machine Interface 横向扩展：

- **E1（多 CPU 架构）**：接入 `ARM64`（NEON / SVE）与 `RISC-V`（RVV）形式化机器模型（参考 `Sail`），让同一份 RattleX 契约与源码可跨架构生成经验证的机器码。
- **E2（异构 GPU 验证）**：在主机侧建立显式内存所有权转移与同步屏障的受控协处理器契约；在设备侧新增面向 `PTX` / `SPIR-V` 的独立 GPU Kernel 验证后端（参考 `GPUVerify`/`Faial` 与 `MLIR`），证明 GPU 算子无数据竞争、无越界且满足数值契约。

---

## 三、明确写死的 Non-Goals（坚决不做什么）

为防止项目范围蔓延与验证体系崩塌，以下内容被永久或长期列为 **Non-Goals**：

1. **不做全栈深度学习框架替代品**：不重写 PyTorch/JAX 的动态图调度、自动微分生态或分布式训练编排；RattleX 的定位是嵌入其中的**高保障内核（Verified Core）**。
2. **不做闭源 GPU 驱动与完整 POSIX 的形式化建模**：不尝试对闭源内核 `ioctl` 或全量复杂 POSIX 系统调用（如共享可写 `mmap`、`fork` 复杂状态继承）做形式化建模，坚持**最小安全子集 + 显式外部假设**。
3. **不做桌面 UI、Web 全栈框架或带 GC 的脚本语言**：保持低层系统与算子基础设施的纯粹聚焦。
4. **绝不妥协验证底线**：不引入未验证的 LLVM 作为默认编译主路径，不允许任何未登记的静默证明跳过，也不允许以牺牲亚秒级开发期反馈闭环（Fast Mode）为代价堆砌低效证明。
