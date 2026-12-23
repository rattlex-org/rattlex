# 零探索任务启动卡：P1-01c（从地址反查槽位）

- **所属主干节点**：[P1-01-arena-heap.md](../../../blueprint/phase1/P1-01-arena-heap.md)
- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L3 (P1-01c)`
- **冻结契约**：[SPEC.spec](./SPEC.spec) 和 [goal/src/Goal.antt](./goal/src/Goal.antt)（**严禁修改**，受 `SPEC_LOCK.sha256` 与 `GOALS.lock` 保护）
- **参考规模**：维护者的参考证明约 80 行
- **目标等级**：`Tier 0.5`（独立 AnTT 模型，零公理）

规格要求的地址范围、不回绕、互不重叠和对齐已经证完，都在 [`SegmentAddr.antt`](../../../verified_libs/rattlex_core/src/SegmentAddr.antt) 里。**只剩 `ptr_to_slot`**：给出一个地址，查出它是哪个槽位的起点，查不到就返回 `none`。释放内存时要用它。

---

## 1. 仅需阅读的文件（不含技能文件，总计 < 200 行）

1. [goal/src/Goal.antt](./goal/src/Goal.antt)：要证什么
2. [SegmentAddr.antt](../../../verified_libs/rattlex_core/src/SegmentAddr.antt)：可以直接引用的定义和定理
3. 本目录 [SPEC.spec](./SPEC.spec) 末尾的 `ptr_to_slot`：目标的来历
4. [skills/antt/SKILL.md](../../../skills/antt/SKILL.md)：AnTT 的写法。它不是 Lean，也不是 Agda

---

## 2. 只改一个文件

- **要写的**：[goal/src/Proof.antt](./goal/src/Proof.antt)，给出 `answer : Goal`。
- **其他文件都不用改**，锁文件也不用。
- 可以分几次提交：先交已经证好的引理，最后交 `answer`。门禁允许目标没证完，但不接受写坏的证明、空洞（`?name`）和公理。

---

## 3. 要点

1. `Goal` 要三样东西：函数 `ptr_to_slot`；它返回 `some idx` 时答案正确的证明；它返回 `none` 时确实没有对应槽位的证明。
2. 函数怎么写由你决定，但请用除法一次算出槽位，不要逐个比较 64 个槽位。要检查三件事：地址不低于 `base_addr`，低于 `base_addr + seg_size`，偏移能被 `block_size` 整除。
3. 模型用的是自然数，不会回绕。但自然数减法减到 0 为止，所以先确认 `base_addr ≤ ptr`，再相减。
4. 可能用到的引理：`native.Nat` 的 `mod-add-div'`、`mul-le-mul_right`、`mul-mod_left`，`native.Bool` 的 `leb-eq-true_iff`、`ltb-eq-true_iff`、`eqb-eq-true_iff` 和对应的 `false` 版本，以及 `SegmentAddr` 的 `slot_ptr_in_bounds`。

---

## 4. 本地验收

先按 [docs/DEVELOPING.md](../../../docs/DEVELOPING.md) 构建一次 `antt` 和 `antt-core`，然后运行：

```bash
./tasks/P1-01-arena-heap/P1-01c-segment-addr/verify_task.sh
```

`answer` 证完之前，它会报告目标 `p1_01c` 还没有 `answer` 并失败，这是正常的。只看哪里写错，用下面的命令更快：

```bash
cd tasks/P1-01-arena-heap/P1-01c-segment-addr/goal
../../../../antt/target/debug/antt check --allow-holes src/Proof.antt
```

---

## 5. 可直接喂给 AI Agent 的开局提示词

> 请阅读 `skills/antt/SKILL.md`、`skills/rattlex/SKILL.md`、`tasks/P1-01-arena-heap/P1-01c-segment-addr/CONTEXT.md` 和其中第 1 节列出的文件。然后只修改 `tasks/P1-01-arena-heap/P1-01c-segment-addr/goal/src/Proof.antt`，给出 `answer : Goal`，不得使用公理或留下空洞，也不得修改其他任何文件。边写边用第 4 节的 `antt check --allow-holes` 检查，完成后运行 `./tasks/P1-01-arena-heap/P1-01c-segment-addr/verify_task.sh`，确保通过。如果你认为目标无法证明，请停下来说明理由，不要改目标。

---

## 6. 合入之后

维护者会把函数和两条证明搬进 `rattlex_core` 并上锁，再删掉 `goal/`，你的署名会保留。流程见 [RFC-0003](../../../rfcs/0003-pending-goals.md) 第 3 节。
