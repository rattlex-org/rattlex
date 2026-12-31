# RFC-0008：更换 Gate 4 的编译器（`bootstrap-682e71a06`，`v0.2` 健全性自举）

- **状态**：`Accepted`（自合入 `main` 起）
- **关联蓝图节点**：`U1-02`、`P0-02`、`P0-04`
- **作者**：`@jlogos-dev`（由 Gemini 起草并完成云端自举与本机复验，Claude 交叉主审）
- **审阅签字**：`v0.x` 启动期由核心维护者单签，合入本 RFC 的合并请求即为签字
- **创建日期**：`2026-12-29`（2026-12-30 完成云端增量/冷自举与本机双核复查验收）

---

## 1. 动机与问题定义

Gate 4 当前使用 `v0.1.0` 自举得到的编译器 `2f959390…`（发布页 [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992)）证明 RattleX 的程序。该编译器存在两类需在 `v0.2` 中通过一次健全性自举落地的已知缺陷：

1. **第二批 7 项 AnTT 健全性修复尚未进入内嵌编译器**：T2 已将 Open Rattle 的 7 项无冲突 AnTT 修复（`E288`、`R101`、`R111`、`R131`、`E307`、`E269`、`E280`/`E281`，不改 `antt/kernels/proved/`）合并至 `antt/crates/antt-elab/`。这些修复对 Gate 2 与 Gate 4 双核复查已立即生效，但 Gate 4 内嵌编译器仍使用旧版 AnTT，需重新自举才在内嵌证明器中生效。
2. **`KD-008` 契约模式误读边界**：`KD-007`（[RFC-0006](./0006-new-compiler-for-gate-4.md)）仅检查 `.rt` 契约中含 `↦` 的 `BoundBy::Match` 分支，仍会静默接受以下四类契约误读写法，使错误契约证明通过：
   - `.rt` 契约中的 **`let`、`λ`、`do` 及 `record` 解构模式**（如 `let (LIMIT, _) = result`、`let (1u8, _) = result`、`let (u8::MAX, _) = result`、`let (Color::Red, _) = result`）；
   - **crate 自有的 `.antt` 文件（`specs/`、`lemmas/`、`proofs/`）**中引用未定义 Rust 常量或带后缀字面量/路径的模式（如 `Some LIMIT`、`Some 5u8`、`Some u8::MAX`、`let (LIMIT, _)` 与顶层函数子句）；
   - **标准库 `Option`、`Result` 及不含单元变体的枚举**在非首分支或单分支 `elim`/子句中拼错的构造子（如 `Option` 的 `Non`/`Nothing`、`Result` 的 `Eror`、全带字段枚举的 `Baa`）；
   - 模式中的带符号字面量与基数字面量（`+1`、`-1`、`-0xFF`、`+0xFF`、`-0b1010`、`-0o77`）、带符号或无空格粘连运算符（`-limit`、`&LIMIT`、`*limit`、`!flag`、`n+1`、`x∷[]`）以及本 crate 根层级导出到 `types` 的标量/数组常量（如根级 `pub const N`、`pub const limit`——在**程序**的全部契约中生效，在**库**中仅对其他 crate 可见的契约生效；注：无符号纯基数字面量 `0xFF`/`0b1010`/`0o77` 已由 AnTT 词法器原生识别为数字，`0xFFu8` 已由 AnTT 词法器拒绝）。

[RFC-0005 第 3 节](./0005-machine-code-gate.md#3-形式化契约变更)规定：更换编译器等于更换可信代码，须经正式 RFC；[RFC-0006 第 2.2 节](./0006-new-compiler-for-gate-4.md#22-gate-4-随之增加的回归测试)规定：**编译器源码修复与更换 Gate 4 编译器须放在同一个 PR 中**，避免源码与预编译编译器短暂脱节卡住 `rattle/tests/errors/` 检查。

---

## 2. 详细设计

### 2.1 编译器前端修复范围（纯 Rust 改动，零 `.rt` 与零证明内核修改）

为确保在不动任何已证明 `.rt` 编译器模块（维持 141 条 FFI 公理不变、零 `.rt` 证明回归风险）且保持 `antt/kernels/proved/` 零字节改动的前提下，在编译器本体中最大化关闭 `KD-008`，本批源码改动严格限定在 `antt/crates/antt-elab/` 与 `rattle/compiler/antt-facade/`（遵守 `-Funsafe-code` 与 `-Zallow-features=`）：

1. **`.rt` 解构与全作者片段覆盖（`rattle/compiler/antt-facade/src/{replay.rs,replay/terms.rs,replay/matching.rs,module.rs,library.rs,project.rs}`）**
   - `Replay::read` 记录全部作者片段跨度（`texts_with_patterns`），不再仅记录含 `↦` 的片段，从而覆盖 `elim`、`let`、`λ`、`do`、`record` 解构模式及片段内 `where` 子句，同时继续排除编译器自动生成的绑定（如 `LEN`）。
   - `check_matches` 将检查的绑定类型由仅 `BoundBy::Match` 扩展为 `BoundBy::Match | BoundBy::Let | BoundBy::Lambda`。
   - `reads_as_a_value` 扩展支持：带 `+`/`-` 符号前缀的十进制/基数字面量与标识符（`+1`、`-0xFF`、`+0xFF`、`-0b1010`、`-0o77`、`-limit`）、带后缀的基数字面量及无空格粘连运算符模式（`&LIMIT`、`*limit`、`!flag`、`n+1`、`x∷[]`），同时保留上游单测固定的合法假设变量名（`0<n`、`1≤n`、`2n`、`3rd`、`n'`、`_LIMIT`、`Limit`、`limit_2`、`a-b`、`None-found` 与 `◌+◌`）。
   - `Project::share_roots` 从同 crate 的 `*-types` 生成模块精确提取根层级标量/数组常量名（`Signature::empty()`、非 `-id`/`-stage`、类型为 `Bool`/`ℕ`/`ℤ` 或其 `List`，如根级 `pub const N`、`pub const limit`）并仅传入同 crate 在本次检查中生成的契约/闭包/实现库，拒绝模式变量将其遮蔽；不涉及类型定义、其他 crate 常量或该 crate 未声明该常量时的合法单字母变量 `N`。**生效边界**：对于单步检查的**程序**（`rattle/bazel/proofs.bzl` 中 `not is_shared`、`contracts/unchecked.rt`），`types` 与全部契约/私有函数/闭包同处一步，全部生效；对于两步检查的**库**，第一步仅含跨 crate 可见的公开契约，第二步加载的 `types` 来自接口文件（`Source::Interface`），故仅对库中跨 crate 可见的契约生效，不覆盖库的私有函数（`crate.contracts`）与闭包（`crate.closures`）；此外子模块内的常量（如 `mod inner { pub const limit … }`）在 `types` 中命名为 `inner-limit`，不与裸名 `limit` 匹配。

2. **crate 自有 `.antt` 文件（`specs/`、`lemmas/`、`proofs/`）作用域级模式检查（`antt/crates/antt-elab/` + `rattle/compiler/antt-facade/src/check.rs`）**
   - 在 `antt_elab::session::CheckOptions` 新增可选钩子 `check_file_pattern: Option<fn(&PatternVariable) -> Option<String>>`（默认 `None`，不改变独立 `antt` CLI 或任何既有单测行为；已纳入 `key_prefix_under` 缓存键）。
   - `admit_once` 对非插件构造的源文件（`!self.group_is_built`）在作用域解析后检查 `group.pattern_variables(tk)`，因此真实构造子（如 `ADD`、`MOV`、`Some`、`None`、`Ok`、`Err`）不会误报；命中 `reads_as_a_value` 时记录 `NoteKind::VariableLikeAConstructor` 警告。
   - `antt-facade/src/report.rs` 对全部自有模块（含 `specs/`、`lemmas/`、`proofs/`，不含 `project.folders` 即 `rattle/logic/`）将该警告转为硬错误，且该警告随缓存产物持久化，二次缓存命中时仍会拒绝。**注意**：因此作者在 `specs/`、`lemmas/`、`proofs/` 中同样不能用长度 ≥ 2 的纯大写名字（如 `HV`、`CV`）作模式或子句变量名；本批同步将 `rattle/compiler/backend/codegen/optimizing/passes/simplify/lemmas/Walking/Arms/{Reads/Needs.antt,Rewrites/Values.antt}` 中共 33 处 `CV`/`HV` 局部参数改名为小写 `cv`/`hv`（不改动任何定理陈述或类型签名）。

3. **`Option`、`Result` 及无单元变体枚举的构造子拼写检查（`antt/crates/antt-elab/src/directory.rs`）**
   - 在 `CheckOptions` 新增可选开关 `strict_capital_patterns: bool`（默认 `false`，`antt-facade` 开启为 `true`；已纳入 `key_prefix_under` 缓存键）。
   - 开启后，`TableData::all_capitals` 在原有全大写开头枚举基础上：(a) 不再要求必须存在无字段单元变体，从而覆盖 `Result`（`Ok`/`Err`）及全带字段用户枚举（如 `Wrap { A(u8), B(u8) }`）；(b) 识别构造函数为 `[none (bare), some (non-bare)]` 的 `Option`（在 Rattle `Prelude.antt` 中重导出为 `None`/`Some`）。
   - 沿用 AnTT 原有的 `may_be_a_misspelling` 条件：仅拒绝**在分支体中未使用**且长度 ≥ 2 的 ASCII 大写开头模式变量，因此分支体中真实使用的变量（如 `None-found`）、小写变量（`opt`/`err`）与单字母变量（`N`）不受影响。

### 2.2 明确不通过本批编译器改动处理的边界（由 Gate 1 / Gate 4 门禁兜底）

以下四类边界不通过改动 `.rt` 编译器模块或改变独立 `antt` 默认行为来处理，继续由已合入 `main` 的 Gate 1 / Gate 4 源码契约模式门禁（`scripts/check_contract_patterns.py`）对 `verified_libs/`、`specs/`、`claims/`、`proofs/` 强制兜底，并在 `TRUST_LEDGER.md` 与 `rattle/docs/THREAT_MODEL_DETAILS.md` 中如实注明：

1. **未在契约中以 `types.<name>` 引用的私有单字母大写常量与私有小写常量**（`single_cap/`：`const N: u8 = 5;`；`lower_const/`：`const limit: u8 = 5;`）：`rattle/compiler/proving/prover/src/constants/scalars.rt` 出于增量缓存稳定性，不向 `Rattle.<crate>.types` 发出未引用的私有常量；若改动 `.rt` 与 `facade.rt` 传入私有常量名，将触碰带手工循环不变式证明的 `.rt` 模块并增加 FFI 公理数（`141 → 142`），带来本地无法预验的 307 项编译器证明风险。因此，**10 组 `KD-008` 复现样例中的 8 组由新编译器本体直接拒绝，其余 2 组（`single_cap/`、`lower_const/`）继续由门禁兜底**。
2. **库（两步检查）中的私有函数/闭包与子模块内常量**：如第 2.1 节所述，编译器的本 crate 常量检查仅覆盖根级常量（不含 `mod inner { pub const … }`），且在库的两步检查中仅覆盖跨 crate 可见的契约（不覆盖第二步的私有函数与闭包）；对 `verified_libs/` 中的代码，这两类均已由 `scripts/check_contract_patterns.py` 拦截。
3. **带连字符/比较符/撇号的复合模式词元与小写构造子拼错**：新编译器仍会放过 `LIMIT-1`、`N-1`、`MAX-1`、`x=5`、`<5`、`≠0`、`≥LIMIT`、`LIMIT'`、`~LIMIT`（这些均由 `scripts/check_contract_patterns.py` 拒绝）以及 `Result` 上的纯小写拼错 `eror`（纯小写单词在语法上无法与普通变量区分，门禁与编译器均放行，已在文档写明）。
4. **`claims/` 文件与 Gate 4 独立双核复查**：Gate 4 独立双核复查调用独立 `antt` 命令，两个新增 `CheckOptions` 在独立 `antt` 中默认关闭，因此 `claims/` 与独立复查输入继续依赖 Gate 1 / Gate 4 门禁检查。

### 2.3 新编译器与替换项

| | 旧 | 新 |
| :--- | :--- | :--- |
| 来源提交 | `af61b09924b7a77c38bb23767472e7bc1b07fbe5` | `682e71a06fbcc443c6fa96ba49cb56e3ea04edc4`（以合并提交保留在 `main` 历史中，自举后未经改写） |
| 发布页 | [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992) | [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06) |
| `build/rattle` 的 SHA-256 | `2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944` | `7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625` |
| 增量自举种子 | 旧编译器 `b60672d0…` | 旧编译器 `2f959390…`（`bootstrap-af61b0992`） |
| 不用种子的冷自举 | 已执行并与增量版逐字节一致 | **已执行（清零 `~/.cache/bazel`、`rattle/build`、`antt/target` 与旧种子），`image`、`stage2..5/rattle` 与最终 `build/rattle` 全部 6 个产物与增量版逐字节完全一致** |

切换本身在同一个 PR 中完成以下更新：
- 更新 `scripts/check_verdicts.py` 中的 `COMPILER_URL`（指向 `bootstrap-682e71a06/rattlex-bootstrap-cold-682e71a06.tar.gz`）与 `COMPILER_SHA256`（`7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625`）；
- 更新 `scripts/gate4_end_to_end.py`（`--min-tests 12 → 13`）：将原 `test_kd_008_is_still_open` 拆分为 `test_kd_008_compiler_refuses_eight_and_pub_const`（断言新编译器直接非崩溃拒绝原 10 组 `KD-008` 中的 8 组以及 [`docs/audit_logs/evidence/2026-12-30-kd008-pub-const/`](../docs/audit_logs/evidence/2026-12-30-kd008-pub-const/) 中的 2 组根 `pub const` 样例）与 `test_kd_008_remaining_two_are_still_open`（断言未引用私有常量 `single_cap/`、`lower_const/` 仍由门禁兜底），并将 `docs/audit_logs/evidence/2026-12-30-kd008-pub-const` 接入 `.github/workflows/proof-gate.yml` 的 Gate 4 触发路径，同时保留 `test_kd_008_gate_refuses_all_ten_reproducers` 对全部 10 + 2 组样例的门禁检查；
- 同步更新 `TRUST_LEDGER.md`、`tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md`、`docs/audit_logs/2026-12-30-v0-2-bootstrap-and-compiler-switch.md`、`CHANGELOG.md`、`README*`、`docs/DEVELOPING.md` 与 `SPEC_LOCK.sha256`；
- **提交历史保留规则**：云端自举完成之后，本分支**不得再执行 `rebase` 或改写任何提交**，以确保上表登记的来源提交 `682e71a06` 完整保留在历史中；与其他 PR 的冲突须通过将 `main` 合并进本分支解决，且最终 PR 须采用合并提交（merge commit）合入，禁止 squash。

---

## 3. 形式化契约变更

- 不改任何 `.spec`、已锁定定理陈述、程序保证或外部假设。
- 不改 `rattle/logic/`、不改 `antt/kernels/proved/`（与 `v0.1.1` 逐字节相同）、不改任何 `.rt` 编译器源码（FFI 公理数保持 141 条不变）。
- 两个已验证 `.rt` 程序均无需改动源码即通过新编译器证明与独立双核复查，且产物可执行文件哈希与旧编译器逐字节完全一致：
  - `verified_libs/slice_guard`：Gate 4 `verdict` `5d2d857b99a7a7901058d52f4dfe64d03dc4b3749b3f46cb33bd75a3b981c03c`，双核复查可执行文件 `5b111f861d81899d6fe19d556c5a48b64e4395a50ec9c28f246dc80c2afaef63`（16 样例 + 6,000 组输入与 `slice_guard.h` 一致）；
  - `verified_libs/safetensors_check`：Gate 4 `verdict` `36861dfba27bdc0f009c763c302e26dcb01273699f8e3ce6f841a68e4d3a383c`，双核复查可执行文件 `cef3564965d343d2565e8136872870abe2ce230dd5f3cc6fc2065e71dbdaf6ab`（60 样例 + 6,000 个随机文件与规格一致）。

---

## 4. TCB 与外部假设影响

**可信代码由 `bootstrap-af61b0992` 替换为新自举编译器，不增加 TCB 种类，也不新增 `ASM-XXX` 或 FFI 公理。** 信任基础相比旧版进一步增强：

- 包含 T2 的 7 项 AnTT 健全性修复与本批 `KD-008` 编译器前端修复，全部源码改动公开可复现。
- **须在目标提交上同时完成增量自举与无种子冷自举并验证 `build/rattle` 逐字节完全一致**，消除对旧种子编译器二进制的传递信任。
- **须重跑全部 307/307 编译器本体证明（`//compiler:proved` 与 `//compiler:verdicts`）** 与全部 289/289 `rattle/tests/errors/` 错误测试。
- **Gate 4 双核复查仍完全不信任任何一个编译器**：仅取证明，在独立环境用两个 AnTT 内核重查并以已证明小后端独立编译。

---

## 5. 实测验证结果

### 5.1 本机预验（在云端自举之前完成）

在提交 `2c731d487`（已变基至 `main` `39939d9a8`，含 PR A、PR B、T1、T2）上，本机（Linux `7.0.0-56-generic`，`rustc 1.98.1`，`antt-facade` 开启 `forbid(unsafe_code)` 与 `CARGO_PROFILE_DEV_OVERFLOW_CHECKS=true`）实测结果：

| 检查项 | 结果 | 说明 |
| :--- | :---: | :--- |
| AnTT 语法分析器全仓模式扫描（`rattle/`、`verified_libs/`、`tasks/`，20,585 个仓库追踪 `.antt`、504,453 个模式，0 未读） | PASS | 初审扫描检出 `simplify/lemmas/` 2 个文件中 `CV`/`HV` 共 33 处；改名为小写 `cv`/`hv` 后在干净工作树复扫，自有 crate 文件命中数为 **0**（仅剩 `rattle/logic/` 非自有目录 `T0..T11` 与 7 类中缀运算符 LHS 词元） |
| `//compiler/antt-facade/...`（1 个单测 + 13 个集成套件）与 15 项补丁变异检验 | PASS（182/182；15/15） | 基线 176 项全过，新增 6 项测试覆盖 `let`/`λ`/`record` 解构、`specs/`（冷+缓存）、`Option`/`Result`/无单元变体枚举、本 crate 标量/数组常量（`ℕ`/`Bool`/`ℤ`/`List ℕ`、`-id`/`-stage` 排除、`crate.contracts`/`crate.closures`、分层切片库与缓存失效）；逐处撤掉 15 处补丁全部命中 `found`（0 漏网） |
| `antt` 工作区编译与单测（`--locked`） | PASS（6,349 + 28） | `antt-elab` 改动相对初审版逐字节不变：`cargo check --locked --workspace --tests` 零警告零错误，`antt-elab --lib` **6,349 通过 / 0 失败 / 43 忽略**，受改动 3 组 `antt` 集成测试 **28/28 通过**，`antt/tools/codes-page/codes.py --check` 通过；`antt/kernels/proved/` 相对 `v0.1.1` 为 0 字节改动 |
| Gate 1 与 Gate 2（基于 `main` `39939d9a8`，使用新编译 T3 `antt`/`antt-core`） | PASS | `check_assumptions.py --strict-tier2` 53 文件 0 违规；`scripts/test_*.py` **94/94 通过**；`check_proofs.py` 通过（41 条实质定理 + 2 项边界桩 + 166 公开名，双核、0 公理）；`gate2_end_to_end.py` **16/16 通过** |

### 5.2 云端自举与全量验收（2026-12-30，提交 `682e71a06`）

所有云端构建与验证于 2026-12-30 在干净 GCP `n2-custom-12-65536`（12 vCPU Intel Xeon AVX2/AVX-512 VNNI、62 GiB RAM、217 GiB 磁盘、Debian 13 `Linux 6.12.121+deb13-cloud-amd64`、`gcc 14.2.0`、`bazel 9.3.1`、`rustc 1.99.0-nightly d453bdd8f`）完成，完整日志与哈希清单留档于 [`docs/audit_logs/2026-12-30-v0-2-bootstrap-and-compiler-switch.md`](../docs/audit_logs/2026-12-30-v0-2-bootstrap-and-compiler-switch.md) 与发布页 [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06)：

| 顺序 | 检查项 | 结果 | 耗时 | 内存峰值 |
| :---: | :--- | :--- | :---: | :---: |
| 1 | 增量自举（Stage 4 === Stage 5 === `7793d22c…`）与 `//compiler/antt-facade/...`（13 个套件） | **PASS**（自举 + 13/13） | `48m 37s` + `7m 10s` | `9.97 GiB` / `9.56 GiB` |
| 2 | 10 组 `KD-008`（8 拒 2 边界）+ 2 组根 `pub const`（2/2 拒）+ 3 组 `KD-007`（3/3 拒）+ `slice_guard` Gate 4（`5d2d857b…`） | **PASS**（云端脚本遗漏 `--caches` 参数，双核复查于本机补跑通过，见下） | `15m 00s` | `9.98 GiB` |
| 3 | `//compiler/backend/codegen/optimizing/passes/simplify:simplify_test`（33 处 `cv`/`hv` 改名）与 `//tests/programs/cat` | **PASS** | `10m 37s` | `22.61 GiB` |
| 4 | `//compiler:proved` 与 `//compiler:verdicts`（**307/307**）及 `//tests/errors/...`（**289/289**） | **PASS**（307/307；289/289） | `51m 58s` | `19.61 GiB` |
| 5 | `bazel test --define checked=off //...`（全部逻辑、标准库与示例证明和测试） | **4,092 / 4,095 PASS**；仅 `//tests/language/long_tuples` 3 项因既有 PR `#31`（`de832370d`）移除 >12 元组 `Default` 构建失败（0 条 `KD-008` 回归） | `149m 06s` | `17.66 GiB` |
| 6 | **零缓存无种子冷自举**（清零 `~/.cache/bazel`、`rattle/build`、`antt/target`、`~/seed` 后执行 `./bootstrap.sh`） | **PASS**：`image`、`stage2..5/rattle`、`build/rattle` 全部 6 个产物与步骤 1 **逐字节完全一致**（`7793d22c…`） | `255m 02s` | `20.28 GiB` |
| 7 | 独立副本打上 `long_tuples_test.patch` 后用冷自举新编译器 `7793d22c…` 补跑 `//tests/language/long_tuples/...` | **PASS**（**6/6** 全部通过，含 `proved` 3 项；该测试修复单开 PR 合入） | `7m 07s` | `17.27 GiB` |
| 8 | 本机独立验收（12 核 Linux `7.0.0-48-generic`，合入 `main` 含 `safetensors_check` 的临时工作树 + 新编译器 `7793d22c…` + T3 `antt`/`antt-core`） | **PASS**：Gate 2（47 条实质定理、16/16 `gate2_end_to_end.py`）、Gate 4（`slice_guard` `5d2d857b…` + `safetensors_check` `36861dfb…`）、`gate4_end_to_end.py` **13/13**（`72.2s`，含 289 项报错与 8+2+2 `KD-008`）、独立双核复查 `recheck_verdicts.py`（`slice_guard` `5b111f86…` + `safetensors_check` `cef35649…`）全部通过 | `32m 09s`（Gate 4 + 13 项 E2E + 两程序双核复查） | — |

---

## 6. 编译耗时与运行性能影响

- `Replay::check_matches` 仅在包含作者片段的声明组上运行 `pattern_variables`，无作者片段的生成定义（MIR、类型、证明项）保持 O(1) 跳过。
- `check_file_pattern` 仅在源文件（`specs/` 等）的 `admit_once` 末尾做一次线性 AST 遍历，几乎无额外开销。
- Gate 4 新增 8 组编译器级 `KD-008` 负向回归测试，预计增加约 5–10 秒。

---

## 7. 备选方案与权衡

- **一并修改 `prover`（`.rt`）与 `facade.rt` 传入未引用私有常量名以在编译器中关闭全部 10/10 样例。** 需修改带手工循环不变式与证明答案的 `.rt` 编译器模块（且在本地无 Bazel 环境下无法预跑 307 项编译器证明），并新增第 142 条 FFI 公理；而未引用私有单字母/小写常量已由 T1 的 Gate 1/4 源码扫描完全拦截，因此本版优先守住零 `.rt` 证明风险与 `2027-01-04` 自举窗口。
- **直接放宽独立 `antt-elab` 默认 `all_capitals` 规则而不加 `CheckOptions` 开关。** 会改变独立 AnTT 对 `data B where Box : ℕ → B` 等上游单测的既有约定；通过 `CheckOptions` 显式 opt-in，既保持上游 AnTT 语义与全部 6,347+ 项既有单测兼容，又为 Rattle 提供严格检查。
- **引入 Open Rattle 的 `--weak-contracts` 替代前端模式检查。** 该选项默认关闭、仅发警告、且无法覆盖对 `None` 为假的分段契约（如 `elim result [ Some N ↦ Unit {0} | _ ↦ ⊥ ]`），不能替代本批硬拒绝检查。
