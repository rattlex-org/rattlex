# RFC-0001：目标机器抽象接口（Target Machine Interface）

- **状态**：`Draft`
- **关联蓝图节点**：`P0-03`
- **作者**：RattleX Core Architecture
- **审阅签字**：`v0.x` 启动期由核心维护者单签并附外部审计记录；`v1.0` 起转为多维护者双签
- **创建日期**：`2026-12-21`

---

## 1. 动机与问题定义

RattleX 的 v1.0 聚焦于在 `x86-64 Linux` 上实现生产级高保障闭环（`A + B + C + D`），而 v2.0 将横向扩展至 `ARM64` / `RISC-V` 与异构 `PTX` / `SPIR-V` GPU 验证后端（落实 *Many Machines. One Contract. Verified by Design.*）。

原版 `anthropics/rattle` 将 `x86-64` 寄存器布局、ABI 约定、指令语义与 Linux syscall 细节较紧密地耦合在编译后端与部分验证假设中。如果在 Phase 1–3 重构堆分配器、污点 FFI 守卫、低精度浮点与量化微内核时直接把新的 `x86-64` 细节写死在前端或 MIR 层，v2.0 扩展新架构时将面临灾难性重写。

本 RFC 定义一套**零额外证明成本的静态目标机器抽象边界**，自 Phase 0 起强制约束所有新模块。

---

## 2. 架构边界与分层契约

将编译与验证栈严格划分为**目标无关层（Target-Independent）**与**目标实现层（Target-Specific）**：

### 2.1 目标无关层（严禁出现任何 `x86` / `avx` / `linux_nr` 字面量）
1. **语言前端与契约层**：`requires` / `ensures`、污点边界类型 `Tainted<T>`、参数化浮点类型 `Float<E, M>`、误差界命题 $|\hat{y} - y| \le \varepsilon$、逻辑地址空间与所有权不变式。
2. **中层表示（MIR）**：只使用抽象宽度与对齐（`PtrWidth`、`PageSize`、`CacheLine`）、抽象向量原语（`Vec<T, N>`、`DotAcc`）及抽象操作系统能力句柄（`ReadOnlyMap`、`AlignedBlockIO`、`NumaHint`）。
3. **验证核心库规范（`verified_libs/*.spec`）**：`zlib`、`safetensors`、`quant_kernels` 的公共契约文件完全与具体 CPU/GPU 指令集解耦。

### 2.2 目标机器接口（`TargetMachine` Trait / Module Signature）

每个目标后端（v1.0 为 `x86_64_linux`，v2.0 新增 `aarch64_linux`、`riscv64_linux`、`ptx_gpu` 等）必须实现以下四组形式化接口：

1. **MachineState & MemoryModel**
   - 寄存器集合、线性/地址空间映射与内存序属性（如 `TSO` vs 弱内存序标记）；
   - 页粒度约束（如 4 KiB / 2 MiB 巨页常量）与合法对齐谓词。
2. **CallingConv & GuardABI**
   - C ABI 参数传递与栈帧保存规范，供 `P1-02` 守卫边界生成器自动生成平台无关的入口检查逻辑；
   - 明确声明外部调用前的寄存器与内存隔离边界。
3. **InstructionSemantics & MicroKernelHook**
   - 机器指令的小步操作语义（供 AnTT 验证后端与翻译验证器消费）；
   - 允许以“带证明的微内核插件”形式注册平台专属加速实现（例如 `x86_64` 注册 AVX-512/VNNI `vpdpbusd`，未来 `aarch64` 注册 NEON/SVE `SDOT`/`BFMMLA`），只要满足同一份目标无关 `.spec` 契约即可无缝切换。
4. **OsCapabilityModel（或 DeviceCoprocessorModel）**
   - 宿主 OS 的最小安全 syscall 抽象实现（`ArenaAlloc`、`ReadOnlyMmap`、`AlignedDirectRead`、`NumaHint`）；
   - 未来 GPU 目标实现受控协处理器模型（显式所有权转移 + 屏障同步语义）。

---

## 3. 形式化契约影响

- 本 RFC 不引入新的逻辑公理或外部假设；
- 所有后续 Phase 1–3 的蓝图节点必须在独立 `.spec` 文件中声明目标无关契约，再在 `models/x86_64/` 与 `compiler/backend/x86_64/` 中提供对应实现与证明。

---

## 4. TCB 与外部假设影响

- **TCB 影响**：中性（不增加证明内核负担，反而通过清晰隔离减少跨层耦合缺陷）；
- **新增外部假设**：无。

---

## 5. 迁移与落地策略（面向 Phase 0 / Phase 1）

1. **渐进包装而非停工重写**：Phase 0 不推倒重来原版 `x86-model`，而是先定义 `TargetMachine` 接口签名，把现有 `x86-model` 与后端以薄适配器（thin adapter）接入该接口；
2. **新代码强约束**：自 `P1-01` 起，所有新增目录（`runtime/`、`verified_libs/`、`models/linux_syscalls/`）强制通过目标抽象接口引用页大小、ABI 与系统调用；
3. **CI 架构防退化检查**：在 CI 中增加简单静态检查，禁止 `compiler/mir/` 与 `verified_libs/*.spec` 反向引用 `models/x86_64/` 内部符号。

---

## 6. 编译耗时影响

- 目标接口采用编译期单态化/静态分派，**零运行期虚表开销**，对开发期增量编译耗时影响可忽略（目标控制在 `< 2%`）。

---

## 7. 备选方案与权衡

- **备选方案**：v1.0 完全不抽象目标机器，先全部硬编码进 x86-64，等 v2.0 再统一重构。
- **放弃原因**：Phase 1–3 会密集新增内存模型、ABI 守卫、低精度向量和翻译验证管线；此时不划定边界，v1.0 完成后跨架构重构成本将上升数倍，且极易导致已验证证明大面积失效。
