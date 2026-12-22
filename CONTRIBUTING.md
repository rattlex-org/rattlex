# 参与贡献与证明门禁规范（CONTRIBUTING.md）

欢迎人类开发者与 AI Coding Agents 共同参与 RattleX！

为了解决开源形式化验证项目中**“维护者审 PR 瓶颈”**与**“AI 提交注水证明”**两大顽疾，RattleX 实行**“题面严审、答卷机审”**的双轨协作制度。

> 关于**外部/上游代码合规吸收流水线**、**`v2.0` 前范围硬冻结**、**独立审计“快披露、严合入”双通道**及 **`v2.0` 后社区自治路线**，详见治理章程 **[GOVERNANCE.md](./GOVERNANCE.md)**（[中文版](./GOVERNANCE.zh-CN.md)）。

---

## 一、双轨审批规则（核心纪律）

仓库中的所有变更按影响范围分为两类，走截然不同的审核路径：

### 轨道 1：Spec / Axiom / 硬件模型变更（改题面 $\rightarrow$ 严审）
以下任意变更**必须**先在 `rfcs/` 提交 RFC 并获得至少 **2 名核心维护者人工签字**，禁止直接合入：
- 修改任何已冻结的契约接口（`*.spec`、公共 API 的 `requires`/`ensures`）；
- 新增、放宽或修改任何外部假设（`TRUST_LEDGER.md` 中的 `ASM-*`）；
- 新增任何底层公理（`axiom`）、`assume` 或 `--unproved` 豁免项；
- 新增或修改 `models/` 中的硬件指令语义或 Linux syscall 语义；
- 修改 `prover/` 证明检查内核或 CI 证明门禁脚本。

### 轨道 2：实现与证明提交（交答卷 $\rightarrow$ 机审快合）
只要 PR 严格对应 [BLUEPRINT.md](./BLUEPRINT.md) 中的某个原子任务节点，且**未触碰轨道 1 的任何受保护文件**，只需通过以下 **四道自动化 CI 门禁** 即可低摩擦快速合入：

1. **门禁 1（冻结契约哈希锁 + 公理与假设扫描）**：`scripts/check_assumptions.py --spec-lock SPEC_LOCK.sha256` 通过——确保所有受保护 `.spec`、账本与门禁文件零字节篡改，零新增未登记公理/假设，无 Tier 2 模块降级。
2. **门禁 2（形式化证明通过）**：AnTT 主证明内核验证通过（发布/升级 Tier 2 时需额外通过独立第二内核交叉验签）。
3. **门禁 3（真机差分测试）**：涉及硬件模型、内存分配器或系统调用的改动，必须通过真实 CPU / Linux 内核上的随机差分测试或压力回归测试。
4. **门禁 4（速度与性能守门）**：开发期增量编译耗时无显著退化，关键微内核与加载器基准性能无回归。

---

## 二、协议与 DCO 签名要求

- RattleX 主体采用 **Apache-2.0** 协议（`runtime/` 与 `verified_libs/` 中新代码采用 `Apache-2.0 WITH LLVM-exception`）。
- 我们不使用繁琐的 CLA，而是采用轻量级 **DCO（Developer Certificate of Origin）**。
- 所有提交必须带有 `Signed-off-by` 签名行：
  ```bash
  git commit -s -m "feat(P1-01): implement 32 MiB aligned arena segment pool"
  ```
- 若改动了原 `anthropics/rattle` 继承文件，必须遵循 Apache-2.0 第 4(b) 条，保留原版权头并在文件顶部注明 RattleX 修改说明与对应任务 ID。

---

## 三、AI Agent 协作提交规范

RattleX 原生欢迎开发者使用 Claude、Gemini、Codex 等 AI Agent 协作攻克蓝图节点，但必须遵守以下硬性规则：

1. **人类对 DCO 负最终责任**：由人类维护者或提交者发起 PR 并签署 DCO，明确同意按项目协议开源。
2. **一 PR 一节点**：每个 PR 仅聚焦解决 `BLUEPRINT.md` 中的一个原子任务（例如 `P1-01`），严禁将无关重构与跨模块修改混杂在同一 PR 中。
3. **强制阅读技能指引**：调用 AI Agent 前请先加载 [skills/rattlex/SKILL.md](./skills/rattlex/SKILL.md) 及对应任务包文档（如 `blueprint/phase1/P1-01-arena-heap.md`）。
4. **严禁“为过编译弱化契约”**：任何试图通过缩窄 `requires`（使前置条件不可满足）或放宽 `ensures` 来糊弄证明器的 PR 将被直接关闭。
5. **可复现验证日志**：PR 描述中必须贴出本地运行 `check_assumptions.py`、证明器与差分测试的摘要输出。

---

## 四、PR 自查清单

> **Fork 仓库重要提醒**：由于 `rattlex-org/rattlex` 是从 `anthropics/rattle` Fork 而来，在 GitHub 网页端创建 PR 时，GitHub 默认可能将 Base repository 指向原仓库 `anthropics/rattle`。提交前请务必确认目标仓库已切换为 **`rattlex-org/rattlex`** 的 **`main`** 分支（或直接打开 `https://github.com/rattlex-org/rattlex/compare/main...<your-branch>?expand=1`）。

提交 PR 前请确认：
- [ ] PR 标题包含蓝图任务编号（如 `[P1-01] ...`）或 RFC 编号（如 `[RFC-0002] ...`）
- [ ] 已执行 `git commit -s` 完成 DCO 签名
- [ ] 已运行 `python3 scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root .` 且退出码为 `0`
- [ ] 若引入临时 Tier 0 债务，已在对应 RFC/任务说明中登记并在 `TRUST_LEDGER.md` 挂账
- [ ] 未破坏既有测试与基线编译性能
