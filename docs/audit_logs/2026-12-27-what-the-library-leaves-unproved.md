# Public Audit Log: What the Standard Library Leaves Unproved (2026-12-27)

This records a repair of Gate 4 ([`scripts/check_verdicts.py`](../../scripts/check_verdicts.py)), as [`GOVERNANCE.md`](../../GOVERNANCE.md#when-a-change-needs-an-rfc) asks for. It only refuses more than before, so it needs no RFC. It changes nothing in `antt/`, `rattle/` or `x86-model/`, so it needs no bootstrap.

## What was wrong

Gate 4 has the compiler prove the standard library, and then the programs that use it. After the first part it printed "The standard library is proved". That was too much, in two ways.

First, the library's theorems leave out 12 modules, and Gate 4 didn't say so. They come from upstream, and [`UPSTREAM_AUDIT_BASELINE.md`](../UPSTREAM_AUDIT_BASELINE.md) counts them.

Second, a pull request could change the library so that its theorems rest on something false, and no gate would report it. There were four ways:

| Change to the library, with `v0.1.0` | Result |
| :--- | :--- |
| `os`'s `semaphore` returns without having the lock | Refused |
| The same, with `unproved = ["semaphore"]` in `BUILD.bazel` and its proofs deleted | **Passed** Gate 1 and Gate 4 |
| A function that returns 2, and claims to return 1 | Refused |
| The same, but it returns what a function in an `extern "Rattle"` block claims to return | **Proved** |
| The same, but that function is in an `unproved` module of another crate | **Proved** |
| A static that starts with 0, and that `proofs/Invariants.antt` describes as starting with 99 | **Proved** |

Upstream's [threat model](../../rattle/docs/THREAT_MODEL_DETAILS.md#known-holes) names the first three: a library's proofs assume the contracts of foreign functions, of `extern "Rattle"` functions that have no proved body yet, and of modules that are listed as `unproved`. It names the fourth too: a theorem may rest on a false description of a static until the crate's typing step has run. Bazel runs that step, and Gate 4 left it out.

## What it didn't affect

**No program could get a verdict that rests on such code at run time.** The compiler checks that for each program when it links the theorems. A program that used the broken semaphore was refused: "the program needs `os::semaphore::acquire`, which is foreign or which its crate's theorem leaves out". We tried the other three ways with small crates below a program, and all were refused in the same step. So the verdict of `slice_guard` was right, and it is the same now.

What was at risk is the library itself, which `v0.2` is going to change.

## The change

1. `check_verdicts.py` lists the 12 modules, and refuses a library that leaves out more or fewer.
2. It also lists each line of the library with the word `extern`. There are five: one block, which declares the program's allocator, and four comments.
3. `SPEC_LOCK.sha256` locks the code of the 12 modules and of that block, with the specs that the block's contracts cite, since other proofs may rest on them. A change there is still possible, but it can't go unnoticed.
4. It checks that the compiler takes each of the 12 modules from its locked file. Otherwise the module could move into a file that isn't locked, with the old one left in place. The check puts a line that is no Rattle in a copy of the file, and the compiler has to complain about it.
5. It runs the typing step of each crate of the library, as Bazel does. All seven pass, in about 40 s together.
6. Gate 4 now prints how many modules the theorems leave out.

Three smaller repairs came with it:

- **The programs' own tests run after all the proofs.** They ran in between, and `slice_guard`'s test compiled a C header that Gate 3 checks in another job. That header could run code while Gate 4 was still working. Now the test checks the header first, in the same way as Gate 3.
- **A program can't be named after a library crate.** It got no wrong verdict, but it deleted that crate's theorem from the folder of `--work`, so all later runs failed.
- **The reproducers of open defects run in CI**, as `GOVERNANCE.md` asks for: ten of `KD-008`, and that of `E269`. Each of those tests fails once its defect is gone.

## Evidence

- `test_check_verdicts.py` has the attacks with `BUILD.bazel`, and eight changes to lines with `extern`. It needs no compiler, so it runs in Gate 1.
- `gate4_end_to_end.py` has the static, and four ways to move an unproved module out of its locked file. It passes with the real compiler, with all ten reproducers of `KD-008`.
- `gate3_end_to_end.py` holds `slice_guard`'s test to the check of the header.
- `slice_guard` gets the same executable as in `v0.1.0`: `5d2d857b99a7a7901058d52f4dfe64d03dc4b3749b3f46cb33bd75a3b981c03c`.

## What it doesn't cover

- **Contracts themselves.** A change may weaken a contract, and then prove the weaker one. That is a true theorem which says less, and a person has to notice it.
- **Limits of a library's theorem.** Upstream lists cases in which a library's contract can be false although its theorem holds, such as some with `dyn`. Only a program's verdict rules those out.
- **The definitions behind the locked contracts.** Those of the allocator cite some of `core`'s specs, which aren't locked. The 12 modules have no written contracts.
- **The logic, and the models of x86-64 and Linux.** They say what a theorem means. No lock covers them, and changes to them need a person to read them.

## Credits

Claude found this in its audit of `v0.1.0`, and Gemini confirmed the first way. Claude found the second and third while it wrote the fix. Gemini reviewed the first draft of that, and found the fourth, and that an unproved module could move out of its locked file. It also found the four new reproducers of `KD-008`, and that `slice_guard`'s test compiled the header unchecked.

## Reproduce

```bash
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 7 test_check_verdicts.py
python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts
RATTLEX_VERDICTS=~/.cache/rattlex-verdicts python3 -I scripts/run_unittest_guarded.py \
  --root-dir scripts --min-tests 11 gate4_end_to_end.py
```
