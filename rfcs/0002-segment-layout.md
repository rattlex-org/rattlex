# RFC-0002：补全段布局的前提，定稿 `ptr_to_slot` 的目标

- **状态**：`Accepted`（自合入 `main` 起）
- **关联蓝图节点**：`P1-01c`（关闭 `KD-005` 中 `SegmentAddr` 的两项）
- **作者**：`@jlogos-dev`（由 Claude 协助起草和验证）
- **审阅签字**：`v0.x` 启动期由核心维护者单签，合入本 RFC 的合并请求即为签字；公开验证记录见第 5 节
- **创建日期**：`2026-12-23`

---

## 1. 动机与问题定义

[`SPEC.spec`](../tasks/P1-01-arena-heap/P1-01c-segment-addr/SPEC.spec) 早已冻结，但 [`SegmentAddr.antt`](../verified_libs/rattlex_core/src/SegmentAddr.antt) 里的模型比它宽。`valid_segment` 的六条要求，模型只完整写了三条：

| `valid_segment` 的要求 | 原模型 | 本 RFC |
| :--- | :--- | :--- |
| `is_power_of_two(block_size)` | 没有 | `block_pow2` |
| `block_size >= 16` | 有 | 不变 |
| `seg_size == 64 * block_size` | 有 | 不变 |
| `base_addr != 0` | 有 | 不变 |
| `base_addr % block_size == 0` | 没有 | `base_aligned` |
| `base_addr <= 2^64 - 1 - seg_size` | 写成 `≤ 2^64`，多放过一个端点 | `no_wrap` 改为 `< 2^64` |

所以规格要求的“每个槽位地址按块大小对齐”在原模型里证不出来：基址为 17、块大小为 16 的段就是反例。规格还要求 `ptr_to_slot` 从地址反查槽位，模型里也没有。

本 RFC **不改规格**，只让模型和规格一致。

## 2. 详细设计

- `SegmentLayout` 补上 `block_pow2` 和 `base_aligned` 两个字段，`no_wrap` 改为严格小于。
- 新增 `IsPowerOfTwo`，写法与 Rattle `core` 库的 [`IsPowerOfTwo`](../rattle/library/core/specs/Numbers/Unsigned.antt) 相同，以后 `.rt` 代码的契约可以直接对上。
- 全部内容只用自然数，不涉及具体机器，符合 [RFC-0001](./0001-target-machine-interface.md)。

## 3. 形式化契约变更

### 3.1 随本 RFC 合入，已证明

| 定理 | 对应规格 | 变化 |
| :--- | :--- | :--- |
| `slot_ptr_in_bounds` | 地址落在段内 | 陈述不变 |
| `slot_ptr_no_overflow` | 不发生 64 位回绕 | 结论从 `≤ 2^64` 加强为 `< 2^64` |
| `distinct_slots_disjoint` | 不同槽位互不重叠 | 陈述不变 |
| `slot_ptr_aligned` | `result % block_size == 0` | 新增 |

前三条定理的陈述都引用 `SegmentLayout`，因此它们在 `THEOREM_SIGNATURES.lock` 里的哈希会变。

**代价要说清楚**：给布局加前提，等于让这些定理只对更少的布局成立。这是有意的，因为多出来的那些布局本来就被规格拒绝。目前没有代码使用这个模型，不会有调用方受影响。

`block_pow2` 暂时没有定理用到。保留它有两个理由：规格要求它；顶层目标要求每次分配满足调用者指定的对齐，从“按块大小对齐”推出“按更小的 2 的幂对齐”时需要它。

### 3.2 定稿为目标，尚待证明

```antt
pub ptr_to_slot_sound : (s : SegmentLayout) (ptr idx : ℕ) → ptr_to_slot s ptr ≡ some idx
    → (idx < 64) × (slot_ptr s idx ≡ ptr)

pub ptr_to_slot_complete : (s : SegmentLayout) (ptr : ℕ) → ptr_to_slot s ptr ≡ none
    → (k : ℕ) → k < 64 → slot_ptr s k ≢ ptr
```

它们逐字对应规格中 `ptr_to_slot` 的 `Some` 和 `None` 两个分支，其中 `ptr_to_slot : SegmentLayout → ℕ → Option ℕ`。规格里的 `ptr` 是 `u64`，这里对所有自然数成立，要求更强。

- **目标够强**：任何两个函数只要都满足这两条，对每个布局和每个地址的结果就完全相同。所以函数体怎么写由实现者决定，不影响含义。`free` 需要的“从槽位地址查回同一个槽位”也能由它们推出。
- **目标可证**：维护者一侧已有完整证明，两个内核都接受，没有公理。为了试跑“先定目标、再交给贡献者证明”的流程，这份证明暂不公开。

本 RFC 只定下陈述。怎样在门禁里锁住尚未证明的目标，由后续的单独改动处理；在那之前，这两条不会出现在 `rattlex_core` 里，也不计入已证明的定理。

### 3.3 防空洞说明

前提可以同时满足：`SegmentAddr.antt` 里的 `example_segment` 是一个具体的布局，64 个 512 KiB 的块，共 32 MiB，基址为 `2^46`。两个内核每次都会检查它。

## 4. TCB 与外部假设影响

没有影响：不增加可信代码，不新增或修改 `ASM-XXX`，不改 `antt/`、`rattle/` 和 `x86-model/`，不需要重新自举。

## 5. 验证记录

本 RFC 不涉及硬件或系统调用，不需要真机差分测试。模型仍是 `Tier 0.5`：它还没有和任何 `.rt` 代码连接。

证据在 [`Rfc0002.antt`](../docs/audit_logs/evidence/2026-12-23-rfc-0002/Rfc0002.antt)，内容有：

- 原模型放过、规格拒绝的三个布局：基址没对齐、段尾恰好在 `2^64`、块大小为 48；
- `completed`：原布局加上缺的三条事实就是新布局，说明没有夹带别的前提；
- `only_one_lookup` 和 `round_trip`：即 3.2 节“目标够强”的两点。

复现方法（先按 [`docs/DEVELOPING.md`](../docs/DEVELOPING.md) 构建 `antt` 和 `antt-core`）：

```bash
WORK="$(mktemp -d)"
mkdir -p "$WORK/verified_libs" "$WORK/antt"
cp -r verified_libs/rattlex_core "$WORK/verified_libs/"
ln -s "$PWD/antt/lib" "$WORK/antt/lib"
cp docs/audit_logs/evidence/2026-12-23-rfc-0002/Rfc0002.antt "$WORK/verified_libs/rattlex_core/src/"
echo "pub mod Rfc0002" >> "$WORK/verified_libs/rattlex_core/src/Lib.antt"
export ANTT_CACHE_DIR="$WORK/cache"
ANTT="$PWD/antt/target/debug"
(cd "$WORK/verified_libs/rattlex_core" && "$ANTT/antt" check src)
"$ANTT/antt-core" --kernel both --allow-native-ext nat --show rattlex_core.Rfc0002.only_one_lookup "$ANTT_CACHE_DIR" | tail -2
```

最后两行应当写着 `axioms: none` 和 `passed`。

## 6. 编译耗时与运行性能影响

`rattlex_core` 的完整检查仍在 2 秒左右，看不出变化。没有可执行代码，不影响运行性能。

## 7. 备选方案与权衡

- **不改布局，把对齐写成每条定理自己的前提。** 改动更小，但模型会继续和规格不一致，每个使用者都要重新提供这个前提。
- **改规格，删掉模型没有的要求。** 规格冻结在先，这些要求也确实有用，为了让证明容易通过而放宽规格，正是本项目禁止的做法。
- **这次就把 `ptr_to_slot` 连同证明一起合入。** 技术上可以，但失去了用一个真实而风险低的任务检验协作流程的机会。如果试点不顺利，可以随时合入现成的证明。
