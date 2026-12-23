# RattleX 治理与准入章程（GOVERNANCE.zh-CN.md）

> **Many Machines. One Contract. Verified by Design.**
>
> *English version: [GOVERNANCE.md](./GOVERNANCE.md)*

本文档确立 **RattleX**（`rattlex-org/rattlex`）的四项核心治理原则，涵盖外部代码吸收红线、`v2.0` 前的范围硬冻结、社区独立审计的双通道处置，以及面向 `v2.0` 的渐进式社区治理过渡。

---

## 原则一：外部代码与上游版本的「合规吸收机制」

**核心立场**：无论上游 `anthropics/rattle` 发布什么新版本，还是其他社区 Fork 产出什么新特性，**RattleX 永不直接整包迁移或整仓 `git merge` / `rebase`**（尤其在 `v1.0` 核心架构定型之后），只做**选择性合规吸收（Selective Verified Absorption）**。

任何外部特性、补丁或安全修复，必须依次通过**四步准入流水线**：

1. **范围初筛**：确认该特性/修复符合 [`NORTH_STAR.md`](./NORTH_STAR.md) 与 [`BLUEPRINT.md`](./BLUEPRINT.md) 的当前阶段目标，且未触碰“禁止推进清单”（原则二）。
2. **法务与溯源合规**：仅吸收与 **Apache-2.0**（以及新增 `runtime/`、`verified_libs/` 所采用的 **`Apache-2.0 WITH LLVM-exception`**）兼容的代码；吸收 PR 必须在 [`NOTICE`](./NOTICE) 和 [`CHANGELOG.md`](./CHANGELOG.md) 中显式记录**原仓库地址、原始 commit 哈希与原作者归属**，并完成 DCO 签名（`git commit -s`）。
3. **语义与架构重塑**：不照搬外部实现结构，而是将其解耦并重新适配到 RattleX 的 Arena 内存模型、Guarded FFI（`Tainted<T>`）边界和 `SPEC_LOCK.sha256` 规范下。
4. **全量门禁验收**：不因“上游或大分支已合并”而享有任何豁免，必须完整通过 **Gates 1–3**（含双内核 AnTT 证明与真实内核差分测试）；凡改变规格或公理，或者扩大信任边界的，须先有通过的 RFC，按[何时需要 RFC](#何时需要-rfc) 判断。

---

## 原则二：`v2.0` 前的「范围硬冻结」与解冻规则

**核心立场**：在 **`v2.0` 正式发布之前**，[`NORTH_STAR.md`](./NORTH_STAR.md) 中列入 **Non-Goals（禁止推进清单）** 的所有领域处于**硬冻结状态**——不接受相关功能 PR，不为其修改核心架构，也不消耗核心维护者评审精力。

- **自动解冻条件**：仅当 **`v2.0`** 核心里程碑全部验收并发布正式版后，硬冻结**自动解除**，原禁止清单整体转入公开的**社区 RFC 提案池**（见原则四）。
- **唯一熔断例外**：若某项原属禁止范围的能力，被客观证实是修补当前核心安全/健全性漏洞或解除致命编译阻塞的**唯一前置依赖**，允许发起一份**“极小化例外 Track-1 RFC”**，但必须严格限定影响半径与代码规模，禁止借机扩张功能。

---

## 原则三：社区独立审计的「快披露、严合入」双通道

将**“承认问题存在”**与**“合入修复代码”**彻底解耦，既守住形式化验证的严谨底线，又保持安全透明度：

### 通道 A：问题接纳与风险披露（求快、只认复现）
- **已公开的独立审计报告**：只要附带**最小可复现反例（MRE）**并经本地复现确认，立即由核心维护者通过 Track-1 更新执行三步：
  1. 登记进 [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) 的已知缺陷区，标明受影响模块与版本；
  2. 写入 [`tests/soundness_regressions/known_fail/`](./tests/soundness_regressions/) 作为预期失败（`XFAIL`）负向回归用例持续追踪（不阻塞无关 Track-2 PR 的 CI）；
  3. 公开承认该风险边界。
- **私密漏洞披露衔接**：通过 [`SECURITY.md`](./SECURITY.md)（GitHub Private Vulnerability Reporting）私下报告的**未公开高危漏洞**，先遵循负责任披露窗口完成协调修复，补丁就绪或窗口期满后再同步公开写入 `TRUST_LEDGER.md` 与 `tests/soundness_regressions/`。
- **抗噪规则**：没有可复现反例、纯主观猜测或 AI 批量生成的无根据审计报告，直接关闭，不录入 `TRUST_LEDGER.md` 与代码库。

### 通道 B：修复补丁合入（求严、只认证明 + 语义无误）
任何修复 PR 必须**同时满足以下三条**，才允许合入并消除 `TRUST_LEDGER.md` 中的缺陷记录：
1. **负向回归彻底转绿**：对应 MRE 用例从 `tests/soundness_regressions/known_fail/` 迁入 `tests/soundness_regressions/fixed/` 并验证通过（反例失效）；
2. **双内核形式化证明通过**：通过 Gate 1（`SPEC_LOCK.sha256` 与零未审批公理/`?hole`）与 Gate 2（`antt-core --kernel both`：`judge` + Aeneas `proved`），及适用的 Gate 3 真机测试；
3. **核心维护者人工语义核验（Semantic Sign-Off）**：专门防备 AI 或贡献者通过“悄悄弱化前置/后置条件、偷换规格或构造空真定理”制造假修复。

---

## 原则四：渐进式去中心化与 `v2.0` 后社区治理（拒绝独裁）

RattleX 属于开源社区，不归属于任何商业实体或终身独裁者。项目按三阶段平滑移交治理权：

1. **`v0.x` 启动期（单维护者 + 默认全审）**：
   - `.github/CODEOWNERS` 执行**默认全审（Default-Deny：`* @rattlex-org/core-maintainers`）**并配合 GitHub 分支规则强制要求 Code Owner 审批：**`v0.x` 阶段暂停外部 PR 零人工自动合入**，直至端到端 `.rt` 机器码 `verdict` 与隔离 CI 沙盒全部落成。
   - 在早期单维护者阶段（`Bus Factor = 1`，详见 [MAINTAINERS.md](./MAINTAINERS.md)），由发起人承担规格/TCB 变更与通道 B 语义复核，并附上公开审计记录与 Gates 1–3 全绿验证。
   - 从上游或社区分支吸收安全补丁时，优先原样摘取保持可比性与可审计性，再另开独立提交做 RattleX 语义适配。
2. **`v1.0` 多维护者共治期**：
   - 按 [`MAINTAINERS.md`](./MAINTAINERS.md) 中的客观晋升阶梯与**单一机构席位不超过 1/3 防垄断上限**，吸纳持续贡献高质量证明与评审的外部开发者加入 `@rattlex-org/core-maintainers`；
   - **撤销 `main` 分支上临时的 Phase 0 组织管理员绕过权限（Admin Bypass）**，确保包括发起人在内任何个人均无绕过门禁特权；
   - 通道 B 语义复核权过渡为 `CODEOWNERS` 多维护者双签机制。
3. **`v2.0` 及以后（社区自治期）**：
   - `v2.0` 发布后，下一步路线图、长期维护机制以及是否解除原 Non-Goals 进军新领域，**全部由社区通过公开 RFC 共识决定**，发起人不保留个人否决或独裁权。

### 底层宪法红线（高门槛保护条款）
即便在 `v2.0` 进入全面社区自治后，路线图方向由社区投票决定，但以下四条底线需超级多数 RFC 与公开公示期方可修订：
- 仓库主体永久保持 **Apache-2.0** 开源（`runtime/` 与 `verified_libs/` 保持 **LLVM-exception**）；
- 所有外部假设与已复现缺陷永久公开登记在 [`TRUST_LEDGER.md`](./TRUST_LEDGER.md)；
- 严禁将未验证代码伪装为已形式化验证；
- 外部代码合规吸收与版权溯源红线（原则一）持续有效。

---

## 何时需要 RFC

如果改动放宽了“什么算数”的标准，或者让已经上锁的东西变了意思，就须先有通过的 RFC（[RFC-0004](./rfcs/0004-when-an-rfc-is-needed.md)）。包括：

- 改变 `.spec`、已上锁的陈述或目标、[`TRUST_LEDGER.md`](./TRUST_LEDGER.md) 中的外部假设、本文件或 [`NORTH_STAR.md`](./NORTH_STAR.md) 的含义；
- 新增 `.spec` 或待证目标；
- 让门禁、证明内核或证明器接受以前拒绝的东西；
- 增加证明所依赖的可信代码，即内核、证明器，以及硬件或操作系统的模型。

只要不属于上面几种，下面三类改动即使碰到锁文件、门禁或内核，也不用 RFC：

1. **新增定理和定义。** 证明由内核判定，陈述由维护者审阅。
2. **修补。** 堵上门禁漏洞的，须在 [`docs/audit_logs/`](./docs/audit_logs/) 留一份公开记录。
3. **修 `antt/`、`rattle/` 或 `x86-model/` 的缺陷**，附有可复现的反例，并满足通道 B 的三个条件。

这一节不能用来改它自己：改动本节，或改动 [`CONTRIBUTING.zh-CN.md`](./CONTRIBUTING.zh-CN.md#一你的-pr-适用哪条规则) 中转述它的表格，一律要 RFC。
