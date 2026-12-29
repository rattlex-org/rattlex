# 零探索任务启动卡：P2-03a（`safetensors` 文件头检查器）

- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L1 (P2-03a)`
- **冻结契约**：[SPEC.spec](./SPEC.spec)（**严禁修改**，受 `SPEC_LOCK.sha256` 保护）
- **设计与理由**：[RFC-0007](../../../rfcs/0007-safetensors-header-check.md)，第 5 节有接受和拒绝的例子
- **目标等级**：`Tier 0.5`（模型）$\rightarrow$ `Tier 2`（程序，经 Gate 4 和双内核复查）

---

## 1. 仅需阅读的文件

1. 本目录 [SPEC.spec](./SPEC.spec)
2. 上级 [NorthStar.spec](../NorthStar.spec)
3. [skills/rattlex/SKILL.md](../../../skills/rattlex/SKILL.md)
4. 先例：[`verified_libs/slice_guard/`](../../../verified_libs/slice_guard/)，一个程序的规格、证明和测试怎样放置

---

## 2. 允许修改与禁止触碰的路径

- **允许创建/修改**：
  - `verified_libs/rattlex_core/src/SafeTensorsHeader.antt`（模型与证明）
  - `verified_libs/safetensors_check/` 的 `src/` 和 `proofs/`
- **由维护者审阅后上锁**：`verified_libs/safetensors_check/` 的 `specs/`、`proofs/Guarantee.antt` 和 `test_program.py`
- **不要改**：`.spec`、`TRUST_LEDGER.md`、`scripts/` 和 `.github/`

---

## 3. 核心防坑要点

- **大小的乘法从左到右做，每一步都要小于 `2^64`。** 不能先看有没有一维是 0，再决定要不要乘。
- **先排序，再查首尾相接。** 表里的顺序可以和数据不同。空张量会和别的张量同时开始，排序时要把结束位置也算进去。
- **文件头会跨多次读取。** 一个名字、一个数字或一个字符的 UTF-8，都可能被切成两段。
- **空白会结束一个数字。** `1 0` 不是 10，要拒绝。固定的词如 `"dtype"` 里面不能有空白，前后可以有。
- **`__metadata__` 里可以有转义，张量的名字里不可以。** 否则重名不能按字节比较。
- **三个退出码的含义都要证明。** 只证退出码 0 的话，一个永远拒绝的程序也能通过。
- **证明“拒绝得对”要用到排序。** 排好序的列表只有一个，所以排序后接不上，就说明任何顺序都接不上。
- **`specs/` 不能引用标准库里由编译器生成的类型**，例如 `io-Errno`。编译器会接受，但双内核复查不信任编译器，因此找不到它们。

---

## 4. 一键本地验收命令

```bash
./tasks/P2-03-safetensors/P2-03a-header-check/verify_task.sh
```
