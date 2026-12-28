# 零探索任务启动卡：P1-02c（Python 零拷贝调用验证 `.so` 与对抗模糊测试）

- **所属主干节点**：[P1-02-ffi-guard.md](../../../blueprint/phase1/P1-02-ffi-guard.md)
- **顶层归约位置**：[NorthStar.spec](../NorthStar.spec) 中的 `L3 (P1-02c)`
- **前置依赖**：`P1-02a`、`P1-02b`
- **冻结契约**：[SPEC.spec](./SPEC.spec)（**严禁修改**，受 `SPEC_LOCK.sha256` 保护）
- **预计耗时**：单个 \$20 AI 套餐 5 小时窗口内（~150 LOC Python 绑定 + 对抗测试）
- **目标等级**：`Tier 0` $\rightarrow$ `Tier 2`（随 `P1-02b` 排入 `v0.3` 或以后）

---

## 1. 仅需阅读的文件（总计 < 250 行）

1. 本目录 [SPEC.spec](./SPEC.spec)
2. [../P1-02b-abi-wrapper-codegen/SPEC.spec](../P1-02b-abi-wrapper-codegen/SPEC.spec)
3. [TRUST_LEDGER.md](../../../TRUST_LEDGER.md)（重点看 `ASM-004`）

---

## 2. 允许修改与禁止触碰的路径

- **允许创建/修改**：
  - `prototypes/ffi_guard_python_demo/rattlex_bridge.py`（未验证 C RLE 原型；真实 `.rt` `rattle/examples/zlib` 绑定待编译器自举后再入 `verified_libs/zlib/`）
- **不要改**：`.spec`、`TRUST_LEDGER.md`、`scripts/`、`.github/` 和两个锁文件。对抗测试 `prototypes/ffi_guard_python_demo/test_adversarial_ffi.py` 已上锁，要改它须由维护者审阅并更新 `SPEC_LOCK.sha256`

---

## 3. 核心实现要点

- 使用 Python `memoryview` / `ctypes` 零拷贝获取底层缓冲区地址与长度，并在调用 `.so` 期间保持 `memoryview` 存活锁定（满足 `ASM-004`）；
- 对抗测试必须用子进程（`subprocess`）隔离运行畸形指针用例，确保即使出现异常也能明确捕获退出码并断言 `returncode == 0`、零 `SIGSEGV`。

---

## 4. 一键本地验收命令

```bash
./tasks/P1-02-ffi-guard/P1-02c-python-zlib-bridge/verify_task.sh
```
