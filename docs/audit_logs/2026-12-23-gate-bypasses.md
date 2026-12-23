# Public Audit Log: Four Gate Bypasses Closed (2026-12-23)

Per [`GOVERNANCE.md`](../../GOVERNANCE.md), this records a Track-1 change to Gates 1 and 3. It closes `SEC-01`, `SEC-02`, `SEC-04` and `SEC-05`, the findings that the [public surface lock](./2026-12-23-public-surface-lock.md) left open. It changes nothing in `antt/`, `rattle/` or `x86-model/`, so no bootstrap is needed.

Since 2026-12-23, every PR needs a maintainer's approval, so none of these can reach `main` unseen. But the gates reported success, which is what a reviewer relies on.

## What passed before

Each of these was replayed on `bee59049c`:

| Finding | Change | Result |
| :--- | :--- | :--- |
| `SEC-01` | `{- -- -} axiom pub cheat : 0 ≡ 1` in an `.antt` file, or `/* // */ sorry` in an `.rt` file | Gate 1 took the rest of the line for a comment |
| `SEC-01` | `unproved = ["core"]` in a `BUILD.bazel` | Gate 1 knew only `proved = False` |
| `SEC-02` | A `scripts/tempfile.py` that calls `os._exit(0)` | The unit tests of Gate 1 passed, and none had run |
| `SEC-02` | The same in a folder `scripts/check_assumptions/`, in a `.pyc` in `scripts/__pycache__/`, or in the C code that the Python tests load | The same |
| `SEC-04` | A constructor in `bitmap64.h` or `slice_guard.h` that exits with 0 | The C test passed, and had tested nothing |
| `SEC-04` | An `assert` that `slice_guard.h` redefines, or a file `runtime/arena_heap/stdio.h` | The same |
| `SEC-04` | Every result code in `bitmap64.h` set to 0 | The test compared 0 with 0 |
| `SEC-05` | An edited `GOVERNANCE.md`, `SECURITY.md`, `LICENSE` or `skills/`, or a new `.spec` file at the root, `.github/workflows/` file or `CLAUDE.md` | `SPEC_LOCK.sha256` didn't cover it |

## The change

- **Comments (`SEC-01`).** One line can't show whether it begins inside a block comment or a string. So Gate 1 now skips a line comment only if it holds nothing that could end either. A comment with a word like `axiom` next to a quotation mark or a `-}` counts as code, and has to be reworded.
- **Bazel (`SEC-01`).** Gate 1 also refuses `unproved = [...]`, `unproved_tests = [...]`, and `proved` with anything but a plain `True`.
- **Python tests (`SEC-02`).** `scripts/run_unittest_guarded.py` runs them in a child process, which reports that it got to the end. It refuses a file that would be imported in place of another module, ignores committed bytecode, and gives each run an empty temporary directory.
- **C tests (`SEC-04`).** The new `scripts/run_c_suites.py` compiles each test in a directory of its own. If the test includes a header that anyone may change, gcc expands that header, and the script checks the result and its object file. The header may define only its own `static` names and plain constants, and call nothing outside it. The tests now also fix the value of each result code.
- **Memory (`SEC-04`).** Gate 3 also runs those tests with gcc's address and undefined behavior sanitizers.
- **Locked files (`SEC-05`).** `SPEC_LOCK.sha256` now covers all of `.github/`, `scripts/` and `skills/`, the governance and license files, and any `AGENTS.md`, `CLAUDE.md` or `GEMINI.md`. New ones need a lock update too. It went from 51 files to 72.
- **Committed files (`SEC-05`).** Gate 1 refuses committed symbolic links, bytecode, build output and settings of AI tools, such as `.claude/`. Files that aren't committed don't matter, so a contributor's own settings are fine.

The `verify_task.sh` scripts now use the same two runners, so a contributor sees what CI will see.

## Evidence

- **Regression tests.** The unit tests of Gate 1 went from 31 to 41. `scripts/gate3_end_to_end.py` is new, and attacks Gate 3 with the real gcc. Each of 58 deliberate faults in the new code fails at least one test.
- **Comparison with the real compilers.** Random mixes of comment marks, quotes and line breaks were put before a definition named `sorry`, and the real compiler decided whether it was code. Gate 1 has to see it whenever it is:

| Compiler | Cases where it was code | Missed before | Missed now |
| :--- | ---: | ---: | ---: |
| `antt` | 16,241 | 42% | 0 |
| `rattle` | 9,976 | 21% | 0 |
| gcc | 7,794 | 20% | 0 |

The "before" column comes from smaller runs of 1,608, 1,264 and 539 such cases. The scripts for this comparison aren't part of the repository.

## What it doesn't cover

- **Python code can still forge a success.** The tests and `rattlex_bridge.py` run in one process, so code written to forge the report could do so. This stops shortcuts, and review has to stop the rest.
- **A header can still be wrong.** Gate 3 finds what its tests look for. Earlier mutation tests found faults that they miss, such as a missing range check in `rx_bitmap64_is_allocated`. Those are for a later change.
- **Unlocked on purpose.** The `README.md` files in `tasks/` and the RFCs change as work goes on, so they aren't locked.
- **`.rt` files.** Rattle code can contain AnTT text, where `//` begins no comment. Gate 1 doesn't look for that. No gate builds `.rt` code yet, and once one does, its verdict is what counts.

## Credits

A Gemini review of `13e8f455f` found the four problems. Claude reproduced them, found the variants above, and wrote and tested the change.

## Reproduce

```bash
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 41 \
  test_check_assumptions.py test_check_theorem_signatures.py test_run_unittest_guarded.py
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 8 gate3_end_to_end.py
python3 -I scripts/run_c_suites.py --sanitize
```

The last two need gcc on x86-64 Linux, with `libasan` and `libubsan`.
