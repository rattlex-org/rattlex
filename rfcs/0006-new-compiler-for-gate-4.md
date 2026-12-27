# RFC-0006：更换 Gate 4 的编译器（`bootstrap-af61b0992`）

- **状态**：`Accepted`（自合入 `main` 起）
- **关联蓝图节点**：`U1-02`、`P0-02`、`P0-04`、`P1-02a`
- **作者**：`@jlogos-dev`（由 Claude 起草框架，Gemini 补全云端实测数据并落地门禁测试）
- **审阅签字**：`v0.x` 启动期由核心维护者单签，合入本 RFC 的合并请求即为签字
- **创建日期**：`2026-12-26`

---

## 1. 动机与问题定义

Gate 4 此前使用自举得到的编译器 `b60672d0…`（发布页 `bootstrap-a88499978`）证明 RattleX 的程序。这个编译器存在已复现的上游健全性缺陷（`KD-007`）：在 `.rt` 契约模式里写常量（如 `Some LIMIT`）、字面量、Rust 路径或宏的 `$name`，会被当作新变量匹配一切，导致契约比读起来弱；同时允许宏通过 `builtin #` 尾部 token 改写调用方变量，以及允许库外为 `&dyn` 实现 `DerefMove`。

源码已在 PR `#28`（12 项 AnTT 修复）和 PR `#31`（5 项编译器与标准库修复）中修好，但只有换掉 Gate 4 使用的可执行编译器，这些前端/证明器修复才真正在 CI 中生效。

[RFC-0005 第 3 节](./0005-machine-code-gate.md#3-形式化契约变更)规定：更换编译器等于更换可信代码，须有新的 RFC。

## 2. 详细设计

### 2.1 新编译器

| | 旧 | 新 |
| :--- | :--- | :--- |
| 来源提交 | `a88499978` | `af61b09924b7a77c38bb23767472e7bc1b07fbe5`（经合并提交 `76bfe88ba` 保留在 `main` 历史中） |
| 发布页 | `bootstrap-a88499978` | [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992) |
| `build/rattle` 的 SHA-256 | `b60672d0bc654f29e964e549c9766d07a33ba55ccc137c56ed0d574c39768ceb` | `2f9593909acfbb3d97d6bf6ff5d1d55f74d72ba9f1b2b7b7b331bc5c32206944` |
| 增量自举种子 | 冷自举得到的 `b3ca61e7…` | 旧编译器 `b60672d0…` |
| 不用种子的冷自举 | 未在该提交上单独执行 | **已在该提交上执行，从 `image`、`stage2`、`stage3`、`stage4`、`stage5` 到最终 `build/rattle` 全部逐字节完全一致** |

新编译器包含 PR `#28` 对 AnTT 的 12 项修复，以及 PR `#31` 对编译器的 4 项修复（PR `#31` 的第 5 项位于标准库 `tuple.rt`，合入时即已在 Gate 4 生效）。切换本身仅更新 `scripts/check_verdicts.py` 中的 `COMPILER_URL` 与 `COMPILER_SHA256`。

### 2.2 Gate 4 随之增加的回归测试

新编译器才能通过这些检查，因此与切换一并合入：

- **5 组 `KD-007` 复现样例接入 `scripts/gate4_end_to_end.py`**（`test_compiler_readings_reproducers`）：验证 `limit`、`limit_imported`、`dollar`、`macro_tail.rt`、`deref_dyn.rt` 均被精确报错拒绝，且 `tuple_default.rt` 编译运行返回退出码 `2`（与 Rust 一致）；同时将 `docs/audit_logs/evidence/2026-12-25-compiler-readings` 加入 Gate 4 的 CI 触发路径，避免只改样例的 PR 跳过 Gate 4。
- **全部 289 项 `rattle/tests/errors/` 负向编译测试接入 `scripts/gate4_end_to_end.py`**（`test_rattle_error_suite`）：每次 Gate 4 运行时校验编译器拒绝所有应拒程序且报错输出与 `.stderr` 逐字节一致（此前无任何 CI 门禁运行它们）。
  - **后续编译器修复 PR 的协作规则**：由于 Gate 4 用**当前已发布的编译器**跑 `rattle/tests/errors/`，今后改动 `rattle/compiler/` 并新增 `.stderr` 测试的 PR，如果先合入源码再换编译器，会在换编译器之前被 Gate 4 卡住。因此今后须将**编译器源码修复与 RFC 更换编译器放在同一个 PR 中**（先在该 PR 的修复提交上完成云端冷/增量自举并发布 `bootstrap-<short>`，再把更新 `scripts/check_verdicts.py` 与 RFC 的提交推到同一 PR，待全绿后用合并提交合入）；或者在更换编译器前先把新复现样例暂存在 `docs/audit_logs/evidence/` 中。
- `.github/workflows/proof-gate.yml` 中 `gate4_end_to_end.py` 的 `--min-tests` 从 `6` 提升至 `8`。
- [`tests/soundness_regressions/fixed/KD-007-contracts-that-say-less-than-they-read.md`](../tests/soundness_regressions/fixed/KD-007-contracts-that-say-less-than-they-read.md) 迁入 `fixed/`，`TRUST_LEDGER.md` 中 `KD-007` 转入已闭环（Channel B）；同时将新编译器仍未覆盖的契约误读边界（单字母大写如 `Some N`、小写常量如 `Some limit`、标准库 `Option`/`Result` 及无单元变体枚举在非首分支中拼错的构造子如 `Non`/`Nothing`/`Eror`，以及 `specs/` 目录中引用 Rust 常量或带后缀字面量的写法）在 `TRUST_LEDGER.md` 与 [`known_fail/KD-008`](../tests/soundness_regressions/known_fail/KD-008-unchecked-contract-patterns.md) 中公开登记为活跃缺陷 **`KD-008`**，持续提醒审阅者。

## 3. 形式化契约变更

- 不改任何 `.spec`、已有定理、程序保证或外部假设。
- 逻辑库（`rattle/logic/`）没有改动，新旧编译器接受同一份逻辑。
- `slice_guard` 无需任何源码改动即可通过证明，且新编译器生成的机器码可执行文件 SHA-256 经本地实测与旧版逐字节一致（`5d2d857b99a7a7901058d52f4dfe64d03dc4b3749b3f46cb33bd75a3b981c03c`），并在 6,000 组输入上与 `slice_guard.h` 完全一致。

## 4. TCB 与外部假设影响

**可信代码由 `bootstrap-a88499978` 替换为 `bootstrap-af61b0992`，不增加 TCB 种类，也不新增 `ASM-XXX`。** 信任基础相比旧版更强：

- 源码公开，PR `#28` 与 PR `#31` 的全部改动逐条可查，任何人都可以重新自举核对哈希。
- **冷自举（无任何现成 Rattle 编译器种子）直接在 `af61b0992` 上完成**，其产出的 `image` 与 `stage2..5/rattle` 全部与增量自举逐字节一致，因此不再依赖对旧种子编译器 `b60672d0…` 的信任。
- 编译器本体自身证明全部重跑通过：**307 / 307**（范围与限制不变：编译器本体判定到 MIR，并以 141 条 AnTT 接口公理为条件）。
- **Gate 4 双核复查仍完全不信任任何一个编译器**：仅取编译器找到的证明，在独立机器上用两个 AnTT 内核重查并以已证明小后端独立编译。

## 5. 实测验证结果

所有云端构建与验证于 2026-12-26 在干净 GCP `n2-custom-12-65536`（12 vCPU AVX2 / 63 GiB RAM / 200 GB 磁盘 / Debian 13 `Linux 6.12.121` / `gcc 14.2.0` / `bazel 9.4.0` / `rustc 1.99.0-nightly d453bdd8f`）单趟完成，日志与哈希清单见 [`bootstrap-af61b0992`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-af61b0992)：

| 检查项 | 结果 | 耗时 | 内存峰值 |
| :--- | :--- | :---: | :---: |
| 增量自举（Stage 4 === Stage 5 === `2f959390…`） | PASS | 45m 49s | 10.27 GiB |
| `//compiler/antt-facade/...`（13 个套件 / 176 项 Rust 测试） | PASS (13/13) | 6m 45s | 9.41 GiB |
| `//tests/programs/cat` | PASS | 5m 22s | 17.04 GiB |
| `//compiler:proved` 与 `//compiler:verdicts` | PASS (307/307) | 52m 39s | 25.45 GiB |
| `//tests/errors/...` | PASS (289/289) | 0m 04s | — |
| **无种子冷自举（与增量版逐字节完全一致）** | **PASS** | **240m 10s** | **21.24 GiB** |
| Gate 4 + 8 组端到端测试（含 5 组 `KD-007` 复现 + 289 项报错测试）+ 双核复查 | 本地 8/8 PASS（`53.0s`，`slice_guard` SHA-256 `5d2d857b…`）；同步由本 PR CI 复验 | 9m 14s（本地冷证明） | — |

## 6. 编译耗时与运行性能影响

Gate 4 标准库证明耗时基本不变；新增的 5 组 `KD-007` 复现样例与 289 项 `rattle/tests/errors` 并行执行在 CI 上约增加 10–25 秒。

## 7. 备选方案与权衡

- **不换编译器，仅靠人工审 `.rt` 契约。** 第一类缺陷（`Some LIMIT` 绑定新变量）正是人工审查最容易看漏的写法，不可靠。
- **等待外部社区发布预编译二进制。** 会引入对外部构建环境的信任，并夹带与健全性无关的大范围分叉变更。
- **在 GitHub Actions CI 中每次从源码冷自举。** 最可信，但单次需 ~4 小时与 21+ GiB 内存，超出免费 Runner 资源上限。
