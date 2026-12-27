# 蓝图任务包 P1-02：污点边界类型与 `.so` 自动守卫包装器

- **所属阶段**：Phase 1（`P1-02a` 已随 `v0.1` 达到 `Tier 2`；`P1-02b`、`P1-02c` 目标发布 `v0.2`）
- **前置依赖**：`P0-02`（证明门禁 CI）、`P0-03`（[RFC-0001](../../rfcs/0001-target-machine-interface.md)）
- **目标等级**：`Tier 0`（Python 调用跑通 + 畸形输入测试） $\rightarrow$ `Tier 2`（守卫层与核心层完整机器码证明）
- **目标目录**：`runtime/ffi_guard/`、`compiler/ffi_abi/`（协议：`Apache-2.0 WITH LLVM-exception`）

---

## 1. 背景与痛点

在原版 `anthropics/rattle` 中，一旦需要将库导出为 C ABI `.so` 供 Python / PyTorch / C++ 调用，往往需要启用 `--unproved` 或在外部边界丢失整条证明链，导致“要么封闭运行，要么放弃安全保障”。

虽然数学上不可能对外部闭源运行时（CPython、PyTorch、C++）做端到端证明，但我们可以借鉴 **`RLBox`** 的污点类型思想，在 `.so` 边界自动生成极简、可验证的运行期守卫层，守住内部核心的 **Tier 2** 证明。

---

## 2. 推荐参考架构

- **`RLBox`（Mozilla / UCSD）**：将所有来自外部世界的数据标记为 `Tainted<T>`，必须经过显式验证函数检查后才能解包进入可信域。
- **`PyO3` / `cxx`**：面向 Python Buffer Protocol（零拷贝 `memoryview` / NumPy / PyTorch Tensor）的安全封装习惯。

---

## 3. 核心设计约束（冻结契约草案）

1. **导出注解与自动包装**：为需要导出至 C ABI 的函数引入显式属性（例如 `#[export_guarded_c]`），编译器自动生成两层符号：
   - **内层核心函数**：保持完整 Tier 2 端到端机器码证明，直接依赖强前置条件 `requires`（如非空、对齐、长度合法、切片互不重叠）；
   - **外层守卫入口（ABI Wrapper）**：接收原始 C 指针/整数（内部视为 `Tainted`），自动执行边界校验：
     - 指针非空检查；
     - 对齐检查（`ptr % align == 0`）；
     - 字节长度与元素数量乘法溢出检查（`len * size_of::<T>()` 不溢出 `usize`）；
     - 输入/输出缓冲区无重叠检查（防别名破坏可变借用假设）；
     - 任一检查失败立即返回标准错误码（如 `RX_ERR_INVALID_ARG`），绝不进入内层核心；全部通过则在类型/证明层构造内层 `requires` 证据并调用核心。
2. **显式边界假设**：仅引用已在 [TRUST_LEDGER.md](../../TRUST_LEDGER.md) 登记的 **`ASM-004`**（调用期间外部宿主不并发释放或竞争修改该缓冲区），严禁擅自新增其他隐式假设。
3. **Python 零拷贝绑定示例**：提供极薄的 Python `ctypes` / Buffer Protocol 封装脚本，确保调用期间持有缓冲锁（满足 `ASM-004`）。

---

## 4. 验收标准（Definition of Done）

- **Tier 0 验收**：
  1. 将现有经验证的 `zlib`（或字节处理核心）通过 `#[export_guarded_c]` 编译为 `.so`，在标准 Python 3 进程中无需 `--unproved` 即可直接调用完成压缩/解压；
  2. 畸形输入模糊测试套件（传入 `NULL` 指针、未对齐地址、`usize::MAX` 长度、输入输出地址重叠、零长度边界）全部被守卫层安全拦截并返回错误码，零段错误（SIGSEGV）或内存越界。
- **Tier 2 验收**：
  1. 编译器自动生成的守卫包装器本身通过机器码级验证：证明“只要外层函数未返回错误码，则内层核心函数的 `requires` 必已满足”；
  2. 整个导出链路零 `--unproved`、零 `ASM-005`。

---

## 5. 给 AI Agent 的执行提示

- 守卫入口代码应保持**极简、无堆分配、无复杂循环**，确保其机器码体积小、分支清晰，容易被 AnTT 快速完成全覆盖证明。
- 先支持基础标量与一维只读/可变切片（`(*const T, usize)` / `(*mut T, usize)`）的自动守卫生成，后续 Phase 3 再扩展多维步长张量视图（Strided Tensor View）。
