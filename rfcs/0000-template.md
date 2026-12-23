# RFC-XXXX：<提案标题>

- **状态**：`Draft` | `In Review` | `Accepted` | `Rejected`
- **关联蓝图节点**：`PX-XX`
- **作者**：`@handle`
- **审阅签字**：待签字（`v0.x` 由核心维护者单签，合入本 RFC 的 PR 即为签字；`v1.0` 起需两名核心维护者）
- **创建日期**：`YYYY-MM-DD`

---

## 1. 动机与问题定义（Motivation）

简明说明本 RFC 要解决的真实工程或形式化验证痛点，以及为什么必须通过修改 Spec、公理、硬件模型或架构边界来解决。

## 2. 详细设计（Detailed Design）

- 核心数据结构、接口或 IR 抽象变更；
- 明确说明是否遵循 [RFC-0001](./0001-target-machine-interface.md) 的目标机器解耦原则（不将单架构细节泄漏至前端/MIR）。

## 3. 形式化契约变更（Formal Contract Impact）

- 新增或修改的 `requires` / `ensures` 契约清单；
- **防空洞证明说明**：论证前置条件可满足（存在非平凡合法输入），后置条件具备实质约束力。

## 4. TCB 与外部假设影响（TCB & Assumption Audit）

- 是否增加 `compiler/frontend`、`prover/` 或 `models/` 的可信代码行数？估算规模；
- 是否需要向 [TRUST_LEDGER.md](../TRUST_LEDGER.md) 新增或修改 `ASM-XXX` 外部假设？给出精确措辞与违背缓解措施。

## 5. 真机差分测试与验证策略（Differential Fuzzing & Verification Plan）

- 若涉及硬件指令或 OS syscall 模型：说明如何在真实 CPU / Linux 内核上构造随机差分测试，确保模型不偏离真实硬件；
- 说明验证推进路径（Tier 0 $\rightarrow$ Tier 1 $\rightarrow$ Tier 2）。

## 6. 编译耗时与运行性能影响（Performance Budget）

- 对开发期（Fast Mode）亚秒级增量编译闭环的影响评估；
- 对目标场景运行性能的影响与基准对比指标。

## 7. 备选方案与权衡（Alternatives Considered）

列出至少 1 个放弃的替代设计及其取舍依据。
