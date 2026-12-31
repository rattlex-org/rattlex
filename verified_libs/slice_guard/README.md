# `slice_guard`: the first RattleX program that is proved down to machine code

It says whether two slices from outside may be used, one to read from and one to write to. It is the guard of [`P1-02a`](../../tasks/P1-02-ffi-guard/P1-02a-tainted-slice-guard/SPEC.spec), as a program of its own.

```
slice_guard PTR COUNT SIZE ALIGN  PTR COUNT SIZE ALIGN
```

| Exit status | Meaning |
| :---: | :--- |
| 0 | Both slices are fine, and share no byte |
| 1 to 5 | A null pointer, a misaligned one, a length of 2^64 bytes or more, an end past the address space, or an overlap |
| 6 | An element size of 0, or an alignment that isn't a power of two |
| 7 | Not eight decimal numbers below 2^64 |

These are the codes of [`slice_guard.h`](../../runtime/ffi_guard/slice_guard.h) without their sign. That one uses -6 too, and `P1-02b`'s spec has only the first five.

## What is proved

- **For every list of arguments, the executable ends without a panic, and exits with `status` of those arguments.** `status` is in [`specs/Lib.antt`](./specs/Lib.antt). It uses the checks of [`SliceGuard.antt`](../rattlex_core/src/SliceGuard.antt) as they are, so there is one definition of a good slice and not two.
- **The program's own code makes no system call.** Rattle's runtime makes a few, to start the process and to end it, and [no claim about calls covers those](../../rattle/docs/THREAT_MODEL_DETAILS.md#what-a-proved-build-guarantees). `strace` shows `sysinfo`, `getrlimit`, `rt_sigprocmask`, `rt_sigaction` and `exit_group`.
- **Status 0 is only for two safe slices**, whatever the arguments: `zero_is_safe` in [`proofs/Guarantee.antt`](./proofs/Guarantee.antt). That is all that `P1-02a`'s spec asks of an accepted pair, with powers of two for the alignments.

To see what is claimed, read those two files. `SPEC_LOCK.sha256` locks them. The code and the other proofs are free to change.

## What isn't

- **No C or Python code is proved.** The test here gives the proved program and `slice_guard.h` the same 6,000 cases, most of them at the edges, and they agree. That is a test, and not a proof.
- **Nothing here says that a slice's memory exists,** or that nobody changes it during a call. That is [`ASM-004`](../../TRUST_LEDGER.md).
- **As any Rattle program, it may stop for lack of stack or memory.**

## What has to be trusted

Gate 4 makes two executables, by two ways that share little:

| | The compiler's verdict | The recheck |
| :--- | :--- | :--- |
| Who checks the proofs | The one kernel that is built into the compiler | Both of AnTT's kernels, `judge` and `proved`, built from [`antt/`](../../antt/) |
| Who makes the executable | The compiler | The small backend, inside of `antt`, with a proof that both kernels check too |
| Is the compiler trusted | Yes, and no theorem covers that file ([RFC-0005](../../rfcs/0005-machine-code-gate.md#4-tcb-与外部假设影响)) | **No.** It only finds the proofs |

Both rest on the model of x86-64 and Linux, and on the claim itself. The recheck holds the program to a claim of its own, [`slice_guard.antt`](../../rattle/bootstrap/recheck/claims/slice_guard.antt), which says the same as `Guarantee.antt` and is locked too. [Rattle's README](../../rattle/bootstrap/recheck/README.md#what-is-trusted) has the whole list.

The recheck covers the first point above. Both kernels check the proof of `zero_is_safe` too, but whether the compiler kept its statement as it is in the source was only [compared by hand](../../docs/audit_logs/2026-12-25-recheck-with-both-kernels.md#what-it-doesnt-cover).

**The program is `Tier 2`** by the rules of the [`BLUEPRINT`](../../BLUEPRINT.md): it has a verdict on its machine code, both kernels accept the proofs, it is tested against the C guard on real hardware, and nothing in it is assumed for the time being. That is said of this program only, and not of the C and Python code.

## Checking it

```bash
python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts
```

This is Gate 4. It needs Linux on x86-64, `gcc`, and 8 GiB of memory. The first run downloads RattleX's bootstrapped compiler and has it prove the standard library, which takes about 20 minutes on two cores. Later runs take less than a minute.

[`docs/DEVELOPING.md`](../../docs/DEVELOPING.md#the-recheck-with-both-kernels) says how to run the recheck, which takes about 25 minutes more for each program.
