# 参与贡献与证明门禁规范（CONTRIBUTING.zh-CN.md）

> **Many Machines. One Contract. Verified by Design.**
>
> *English version: [CONTRIBUTING.md](./CONTRIBUTING.md) · 本地开发手册：[docs/DEVELOPING.md](./docs/DEVELOPING.md) · 治理章程：[GOVERNANCE.zh-CN.md](./GOVERNANCE.zh-CN.md) · 维护者名录：[MAINTAINERS.md](./MAINTAINERS.md)*

欢迎人类开发者与 AI Coding Agents 共同参与 **RattleX**！证明由门禁检查，所以审阅的人可以把精力放在“它声称了什么”上。

---

## 一、你的 PR 适用哪条规则

**`v0.x` 阶段，每个 PR 都由维护者审批，没有自动合入**（见 [`GOVERNANCE.zh-CN.md`](./GOVERNANCE.zh-CN.md#原则四渐进式去中心化与-v20-后社区治理拒绝独裁) 原则四）。区别只在于你要先做什么，以及维护者要判断什么。何时需要 RFC 由 [`GOVERNANCE.zh-CN.md`](./GOVERNANCE.zh-CN.md#何时需要-rfc) 规定，表格不清楚时以它为准：

| 你的改动 | 轨道 | 先提 RFC？ | 锁文件 | 维护者判断什么 |
| :--- | :---: | :---: | :--- | :--- |
| 代码、证明、私有引理、文档，或[待证目标](./docs/DEVELOPING.md#7-where-proofs-go-and-how-to-prove-a-pending-goal)的 `Proof.antt` | 2 | 不用 | 不要碰 | 有没有做到该做的事。证明的对错由门禁判定 |
| 新增公开定理或定义，或者在 `verified_libs/` 里[新增程序](./docs/DEVELOPING.md#7-where-proofs-go-and-how-to-prove-a-pending-goal) | 1 | 不用 | [由你更新](./docs/DEVELOPING.md#6-adding-a-theorem-or-a-public-definition) | 新的陈述有没有用 |
| 修补上锁的文件：测试、任务卡、门禁脚本，或 `TRUST_LEDGER.md` 里的记录 | 1 | 不用，前提是门禁不会因此放过以前拒绝的东西 | 由你更新 `SPEC_LOCK.sha256` | 是不是只做了修补。堵上门禁漏洞时，还要在 [`docs/audit_logs/`](./docs/audit_logs/) 留一份记录 |
| 修 `antt/`、`rattle/` 或 `x86-model/` 里的缺陷 | 1 | 附上可复现的反例就不用，除非证明内核或证明器会因此接受以前拒绝的东西 | 按需更新 | [通道 B](./GOVERNANCE.zh-CN.md#原则三社区独立审计的快披露严合入双通道) 的三个条件 |
| 改规则：`GOVERNANCE.md`、`NORTH_STAR.md`、这张表、`.spec`、已上锁的陈述或目标、外部假设、门禁接受什么，以及对上面三个上游目录的其他改动 | 1 | [要](./rfcs/0000-template.md) | RFC 通过后更新 | RFC 本身 |

- **怎样合入**：DCO 和 Gate 1–4 通过后，由维护者审阅、批准，再放进合并队列。你第一次提 PR 时，GitHub 可能要等维护者点头才会运行检查。
- **维护者自己的改动**：目前只有[一位维护者](./MAINTAINERS.md)，而 GitHub 不允许任何人批准自己的 PR。这类改动通过同样的门禁后，用管理员权限绕过审批合入，并留下公开记录。从 `v1.0` 起取消这项权限，轨道 1 须由两位维护者签字。
- **拿不准属于哪一行？** 直接提 PR 问。需要 RFC 的话，维护者会告诉你。

四道门禁：

1. **Gate 1：上锁的文件没被动过，也没有未完成的证明**（CI 约 15 秒）：
   `python3 -I scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --root . --strict-tier2`
   改了上锁的文件一定会被发现；不允许未登记的公理、AnTT `?hole`、`sorry`、`--unproved`、Bazel `proved = False`，也不允许把证明放在没有门禁检查的地方。
2. **Gate 2：全部 AnTT 证明**（CI 约 1 分钟；构建好 `antt` 之后，本地约 4 秒）：
   `python3 -I scripts/check_proofs.py`
   快核 `judge` 与慢核 `proved`（上游宣称核心规则经 Aeneas 验证，但 Lean 证明未随仓库公开）两个内核都接受每一条证明，零公理，且已上锁的陈述含义不变。
3. **Gate 3：真实内核与 CPU 上的测试**（CI 不到 1 分钟）：
   `python3 -I scripts/run_c_suites.py`
   在 Linux x86-64 上测试位图、FFI 守卫、`mbind`、>128 GiB 映射、`safetensors` 文件和 AVX2/VNNI，不允许编译警告；另有 Python 桥接和 `safetensors` 解析器的 Python 测试。
4. **Gate 4：证明到机器码的 Rattle 程序**（2 核机器首次约 20 分钟，之后不到半分钟；改动不涉及它读取的文件时，CI 会跳过；之后另一个任务再用两个内核复查它的证明，还要约 25 分钟）：
   `python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts`
   用自举得到的编译器证明标准库和 `verified_libs/` 里的每个程序，零公理，然后运行它们自带的测试。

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
