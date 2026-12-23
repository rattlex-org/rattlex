# 参与贡献与证明门禁规范（CONTRIBUTING.zh-CN.md）

> **Many Machines. One Contract. Verified by Design.**
>
> *English version: [CONTRIBUTING.md](./CONTRIBUTING.md) · 本地开发手册：[docs/DEVELOPING.md](./docs/DEVELOPING.md) · 治理章程：[GOVERNANCE.zh-CN.md](./GOVERNANCE.zh-CN.md) · 维护者名录：[MAINTAINERS.md](./MAINTAINERS.md)*

欢迎人类开发者与 AI Coding Agents 共同参与 **RattleX**！为了解决开源形式化验证项目中**“维护者审 PR 瓶颈”**与**“AI 提交注水证明”**两大顽疾，RattleX 实行**“题面严审、答卷机审”**的双轨协作制度。

---

## 一、双轨审批规则（核心纪律）

### 轨道 1：契约 / 公理 / 硬件模型 / 门禁变更（改题面 → 严审）
凡修改 [`.github/CODEOWNERS`](./.github/CODEOWNERS) 或 [`SPEC_LOCK.sha256`](./SPEC_LOCK.sha256) 中的受保护路径，**必须**先在 [`rfcs/`](./rfcs/) 提交 RFC（模板见 [`rfcs/0000-template.md`](./rfcs/0000-template.md)）并经 `@rattlex-org/core-maintainers` 审批：
- 修改已冻结的 `.spec` 契约或 `NORTH_STAR.md`；
- 新增、放宽或消除 [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) 中的外部假设与缺陷记录；
- 修改 `SPEC_LOCK.sha256`、`scripts/check_assumptions.py` 或 `.github/workflows/proof-gate.yml`；
- 修改 AI 助手指令（`AGENTS.md`、`CLAUDE.md`、`skills/`）、CI/治理脚本（`.github/`、`scripts/`、`**/verify_task.sh`）、Gate 3 验收测试套件、`models/` 硬件/系统调用模型、`antt/{kernels,crates,lib}/` 校验内核与标准库、`rattle/{compiler,logic,bootstrap,reference,bazel}/` / `rattle/bootstrap.sh` / `x86-model/` 编译与形式化基座，或 `THEOREM_SIGNATURES.lock` 冻结定理签名锁。

**新增定理不需要 RFC。** 只向 `THEOREM_SIGNATURES.lock` 增加条目的 PR，由维护者审阅新增的定理陈述即可。锁文件由你自己更新，步骤见 [`docs/DEVELOPING.md`](./docs/DEVELOPING.md#6-adding-a-theorem-or-a-public-definition)。修改或删除已有条目仍需先提 RFC。

### 轨道 2：实现、证明与测试提交（交答卷 → 零人工自动合入）
只要 PR 对应 [`BLUEPRINT.md`](./BLUEPRINT.md) 或 [`tasks/`](./tasks/) 中的原子任务节点，且**未触碰轨道 1 受保护文件**，即**无需人工 Code Owner 审批**——通过 DCO 与三道自动化 CI 门禁后由 GitHub **Merge Queue** 自动合入（参考样板 [PR #1](https://github.com/rattlex-org/rattlex/pull/1)）：

1. **Gate 1（冻结契约哈希锁 + 公理与 `?hole` 扫描，~15s）**：
   `python3 scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root . --strict-tier2`
2. **Gate 2（AnTT 双核形式化证明，~21s CI / ~2s 验证）**：
   使用 `antt check` + **`antt-core --kernel both --allow-native-ext nat`**（快核 `judge` + Aeneas 验证慢核 `proved`，零自定义公理）复核 `verified_libs/rattlex_core/`。
3. **Gate 3（真机 Linux/x86-64 内核与硬件差分套件，~17s）**：
   零警告（`gcc -O2 -Wall -Wextra -Werror`）覆盖 NUMA `SYS_mbind`、>128 GiB Arena VMA、只读 `mmap` `F_SEAL_WRITE` SafeTensors 与 AVX2/VNNI 量化逐位差分。

---

## 二、协议与 DCO 签名要求

- 仓库主体采用 **Apache-2.0**（[`LICENSE`](./LICENSE)）；`runtime/` 与 `verified_libs/` 新增代码采用 **`Apache-2.0 WITH LLVM-exception`**（[`runtime/LLVM-EXCEPTION.txt`](./runtime/LLVM-EXCEPTION.txt)）。
- 不设繁琐 CLA，采用轻量 **DCO**，每次提交务必加 `-s`：
  ```bash
  git commit -s -m "feat(P1-02a): implement verified TaintedSlice guard"
  ```
- 修改继承自 `anthropics/rattle` 的文件时，按 Apache-2.0 第 4(b) 条保留原版权头并注明修改说明；吸收外部或上游新代码须严格遵循 [`GOVERNANCE.zh-CN.md`](./GOVERNANCE.zh-CN.md) 原则一的四步合规吸收流水线。

---

## 三、AI Agent 协作提交规范

1. **人类对 DCO 负最终责任**：由人类开发者审查改动、运行本地验证并签署 DCO，并在 PR 模板中坦诚注明协助的 AI 模型/工具。
2. **一 PR 一节点**：每个 PR 仅聚焦解决一个原子任务（如 `P1-02a-impl`），不混杂无关格式化改动。
3. **先加载项目约束**：调用 AI Agent 前请先引导其阅读 [`AGENTS.md`](./AGENTS.md)（[`CLAUDE.md`](./CLAUDE.md) 已自动引用）与 [`skills/rattlex/SKILL.md`](./skills/rattlex/SKILL.md)。
4. **严禁通过弱化契约制造假证明**：任何悄悄缩窄 `requires` 构造空真前提或放宽 `ensures` 的 PR 将被直接关闭。
5. **审计漏洞回报须附 MRE**：外部审计发现请使用 **Audit / Soundness MRE** Issue 表单提交最小可复现反例（未公开高危漏洞请走 [`SECURITY.md`](./SECURITY.md) 私密披露通道）。

---

## 四、Fork PR 自查清单

> [!IMPORTANT]
> **Fork 仓库 Base 分支提醒**：在 GitHub 网页端从你的 Fork 提 PR 时，请确认 **base repository** 指向 **`rattlex-org/rattlex` 的 `main`**（而非上游 `anthropics/rattle`）。

- [ ] 已阅读 [`docs/DEVELOPING.md`](./docs/DEVELOPING.md) 本地开发与 AnTT 调试指南
- [ ] PR 标题包含任务编号或 RFC 编号
- [ ] 已执行 `git commit -s` 完成 DCO 签名
- [ ] 本地 Gate 1 与对应 Gate 2 / Gate 3 / `verify_task.sh` 全部零报错通过
