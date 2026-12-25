# Public Audit Log: Both Kernels Recheck `slice_guard` (2026-12-25)

Per [`GOVERNANCE.md`](../../GOVERNANCE.md), this records a Track-1 change: a new job in CI, and the first program at `Tier 2`. The job only refuses more than before, and adds no axiom and no kernel, so there is no RFC ([RFC-0004](../../rfcs/0004-when-an-rfc-is-needed.md)). It closes the point that [RFC-0005](../../rfcs/0005-machine-code-gate.md#4-tcb-与外部假设影响) had left open.

## The problem

Gate 4 proves [`slice_guard`](../../verified_libs/slice_guard/) down to machine code, but it believes its compiler. The kernel that checks the proofs is a part of that compiler, and so is what writes the executable. No theorem covers that file. A mistake in it could let a false proof pass, and nothing else would notice.

## The change

Gate 4 now hands its proofs to a second job, which runs [`recheck_verdicts.py`](../../scripts/recheck_verdicts.py) on a machine of its own. That job:

1. builds `antt` and `antt-core` from this repository, with no cache;
2. has `antt` check the claim, the logic, the model of x86-64 and Linux, and the proof of the small backend, all from source;
3. has `antt-core --kernel both` check all of that again, together with the proofs that the compiler found: those of the standard library and of the program;
4. has the small backend, which runs inside of `antt`, compile the code that was proved;
5. runs the program's test on that executable.

The work is done by Rattle's own [`recheck.sh`](../../rattle/bootstrap/recheck/README.md). Two lines of its `claim.sh` had to change, so that a claim may cite `rattlex_core`. New are the claim and the types that it names, in [`claims/`](../../rattle/bootstrap/recheck/claims/slice_guard.antt) and [`types/`](../../rattle/bootstrap/recheck/types/slice_guard-types.antt). `SPEC_LOCK.sha256` now locks that whole folder.

## Results

On 2 processors with 8 GiB of memory, from nothing:

| Step | Time |
| :--- | ---: |
| Gate 4, which leaves the proofs (4.1 GB in 7,929 files) | 18 min |
| The claim, the logic, the model and the backend's proof | 2 min |
| **Both kernels on everything** | **19 min** |
| The executable and its test | 0.5 min |

The most memory that one process took was 5.1 GiB. Both kernels accept the claim, and no axiom is used.

- **The two executables differ, as they should**, since two different backends made them. Gate 4's has the SHA-256 `5d2d857b…`, and that of the recheck `5b111f86…`. Each came out the same in two runs, and so did all 7,929 files of proofs. Both agree with `slice_guard.h` on all 6,000 cases of the test.

**It also refuses what it should.** Each of these was run once, by hand, with both kernels:

| What was changed | Result |
| :--- | :--- |
| The claim says that the status is always 0 | Refused after 8 minutes: the kernel finds that the proof isn't of that claim |
| `specs/Lib.antt` in the repository gives other error codes than the proofs were made for | Refused after 20 minutes: "the caches' specs differ from the source's", with the line that differs |
| The program's proof rests on excluded middle, which the compiler allows if it is asked to | Refused after 23 minutes: "the proof uses an axiom" |

CI doesn't repeat these three, since each takes as long as the recheck itself. The unit tests in `test_recheck_verdicts.py` do check that the script asks for both kernels, passes on every refusal, and takes no setting from outside.

## Why this is `Tier 2`

| [`BLUEPRINT`](../../BLUEPRINT.md) asks for | `slice_guard` |
| :--- | :--- |
| A verdict on the machine code | Gate 4, and once more here |
| Tests against the real thing | 6,000 cases on a real CPU, against the C guard, for each executable |
| Both kernels | This recheck |
| No temporary debt | No `ASM-005`, no hole, no axiom, and nothing left unproved |

This is said of the program in `verified_libs/slice_guard/` only. The C and Python code of `P1-02a` stays at `Tier 0`, and the models in `rattlex_core` at `Tier 0.5`.

## What it doesn't cover

- **That status 0 is only for two safe slices** is a theorem of its own, `zero_is_safe`. It is about the spec, and the executable's claim doesn't cite it. Both kernels check its proof, but the recheck doesn't compare its statement with the source, as it does for the claim, and `recheck.sh` checks `axioms: none` only for `Listing.claim` and `Final.is_proved` (Gate 4 and Gate 2 check that `zero_is_safe` and `rattlex_core` use no classical axioms). That comparison was done by hand here: the specs in the compiler's files are the same as those made from source, and so is the statement.
- **Both kernels could be wrong in the same way.** They were written apart, and `proved` has a theorem about its core rules, but that doesn't cover all of what it does. A third checker is planned as `P4-01`.
- **`antt` itself is trusted** to read the claim and the specs as they are written, and to run the backend. So are the model of x86-64 and Linux, and the CPU and kernel below it. [Rattle's list](../../rattle/bootstrap/recheck/README.md#what-is-trusted) has all of it.
- **The claim is written twice**, in `proofs/Guarantee.antt` and in `claims/slice_guard.antt`. If only one changes, the recheck fails, so they can't drift apart unnoticed.
- **Gate 4's own executable** still rests on the compiler. If you want one that doesn't, take that of the recheck.
- **The first job could be hostile** only as far as its proofs go: it has no other way to reach the second one. Someone who can change this repository's scripts can change both.
