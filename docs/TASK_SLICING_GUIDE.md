# 五小时微任务切分与机械验收指南（TASK_SLICING_GUIDE.md）

本指南定义 RattleX 社区如何把宏大的形式化验证目标，精准拆解为**个人开发者使用主流 \$20/月 AI 订阅（Claude Pro / ChatGPT Plus / Google AI Pro）单个 5 小时滚动窗口即可攻克的原子任务包**，同时保证每一份成果严格通往 [NORTH_STAR.md](../NORTH_STAR.md)。

---

## 一、数学背书：倒推归约与严格单调下降

为防止社区写出“与主线拼不起来”的孤岛代码，RattleX 借鉴 Lean Blueprint（PFR / FLT）与 seL4 精化链，实行**自顶向下归约**：

1. **先写终点，再证组合**：每个大目标 $G$（如 `P1-01` Arena 堆或 `NS-1` `safetensors` 加载器）必须先有一份几十行的顶层归约契约 `NorthStar.spec`：
   $$L_1 \land L_2 \land \dots \land L_k \implies G$$
   核心架构师优先完成这层顶层组合证明，将 $L_1, \dots, L_k$ 冻结为精确的叶子签名。
2. **势函数严格下降（Well-Founded Descent）**：记通往 $G$ 的待证叶子数为势函数 $\Phi$。任意 Track-2 PR 合入后，必须满足：
   - 精确填补至少一个既有叶子 $L_i$（$\Phi' < \Phi$）；或
   - 经 RFC 批准将一个复杂叶子 $L_i$ 合法精化为更小的叶子集合（且归约证明本身通过机器核验）。

---

## 二、\$20 套餐 5 小时窗口的物理预算（Micro-Task Budget）

设计任意一个微任务包时，必须硬性满足以下三项上限；只要超标，就必须继续切分：

| 预算维度 | 硬性上限 | 工程目的 |
| :--- | :--- | :--- |
| **必读输入上下文** | **$\le$ 1,500 行代码（约 12k–15k tokens）** | 防止 AI 把半数额度浪费在搜索整个 59,000 文件的仓库上 |
| **单任务预期产出** | **50–250 行代码/证明（$\le$ 3–5 个引理）** | 避免上下文超载引发证明死循环与幻觉 |
| **本地单次验证耗时** | **< 5 秒** | 确保 5 小时窗口内有充足的“编辑 $\rightarrow$ 校验 $\rightarrow$ 修正”高频迭代 |

---

## 三、四刀原子切片法

### 1. 纵向切四刀（绝不把“实现 + 逻辑证明 + 地址精化 + OS 压测”混成一个任务）
以 `P1-01`（Arena 堆）为例，拆为 4 个独立 5 小时任务包：
- `P1-01a`：纯位图空闲块查找/分配算法实现 + 单元测试（~100 行，无 OS 依赖）；
- `P1-01b`：纯逻辑层证明位图 `alloc`/`free` 不重叠不变式（~150 行）；
- `P1-01c`：将逻辑块索引精化映射到对齐虚拟地址段计算，证明无溢出与对齐保证（~120 行）；
- `P1-01d`：对接 OS 大块保留调用 + 128 GiB VMA 压测与回归脚本（~100 行）。

### 2. 横向按指令/数据类型切
- 硬件指令建模（如 `P3-02`）禁止按“整套 AVX-512”发任务，必须按 **1–3 条同类指令**切片（如单独建模 `vpdpbusd` + Intel XED 差分测试）。

### 3. 不透明抽象墙（Opaque Barrier）
- 微任务目录中仅暴露其依赖的下层接口签名与已证明引理卡片，隐藏下层实现与证明体，将 AI 的推理空间牢牢锁死在当前节点内。

### 4. 零探索启动包（Zero-Discovery Task Kit）
每个微任务目录 `tasks/<PHASE-ID>/<SUBTASK-ID>/` 必须包含以下三件套：
- `SPEC.spec`：冻结契约文件（登记在根目录 `SPEC_LOCK.sha256` 中，Track-2 PR 不可篡改）；
- `CONTEXT.md`：一页纸任务说明（必看定义、已知引理、禁止触碰路径、可直接粘贴给 AI 的开局上下文）；
- `verify_task.sh`：一键本地校验脚本（校验 `SPEC_LOCK.sha256`、运行 `check_assumptions.py`、执行本地单测/证明与耗时检查）。

`SPEC.spec` 里的加、减、乘按整数计算，不回绕；`u64` 只限定变量的取值范围。

要证明的任务还应带一个 `goal/` 目录，把目标写成上锁的 AnTT 类型，贡献者只写其中的 `Proof.antt`。门禁会拿它逐字核对证明，而 `.spec` 只给人看。做法见 [RFC-0003](../rfcs/0003-pending-goals.md)。

---

## 四、现成开源库起步与协议合规清单

RattleX 主体遵循 **Apache-2.0**（`runtime/` 与 `verified_libs/` 新代码遵循 `Apache-2.0 WITH LLVM-exception`）。选型起步库必须严格遵守以下协议红线：

### 可直接改造移植或集成进测试链（协议兼容）
- **基线底座**：`anthropics/rattle`（`Apache-2.0`）
- **Arena 堆参考**（`P1-01`）：`snmalloc`（`MIT`）、`mimalloc`（`MIT`）
- **污点边界参考**（`P1-02`）：`rlbox`（`MIT`）
- **权重加载与测试向量**（`P2-03`）：`safetensors`（`Apache-2.0`）、`HACL*`（`Apache-2.0`/`MIT`）
- **低精度浮点真机对照**（`P3-01`）：`ml_dtypes`（`Apache-2.0`）、`berkeley-softfloat-3`（`BSD-3-Clause`）
- **x86/VNNI 真机差分引擎**（`P3-02`）：`Intel XED`（`Apache-2.0`）、`iced-x86`（`MIT`）
- **CPU 量化微内核基线**（`P3-03`）：`ggml`（`MIT`）、`oneDNN`（`Apache-2.0`）、`libxsmm`（`BSD-3-Clause`）
- **第二独立校验核参考**（`P4-01`）：`cooltt`（`Apache-2.0`）、`lean4lean`（`Apache-2.0`）
- **v2.0 多架构 ISA 规范**（`P5-01`）：`Sail` / `sail-riscv` / `sail-arm`（`BSD-2-Clause`）

### 严禁直接拷入源码（仅限论文与算法设计参考）
- `Flocq`（`LGPL-3.0`）、`Gappa`（`CeCILL`/`GPL`）、`seL4`（`GPLv2`）、`CompCert`（非商用/双许可）。任何贡献者不得向本仓库复制上述项目代码，仅可在理解其数学与架构思路后用 RattleX/AnTT 干净独立实现。
