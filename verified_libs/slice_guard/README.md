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

- **For every list of arguments, the executable ends without a panic, makes no system call before its exit, and exits with `status` of those arguments.** `status` is in [`specs/Lib.antt`](./specs/Lib.antt). It uses the checks of [`SliceGuard.antt`](../rattlex_core/src/SliceGuard.antt) as they are, so there is one definition of a good slice and not two.
- **Status 0 is only for two safe slices**, whatever the arguments: `zero_is_safe` in [`proofs/Guarantee.antt`](./proofs/Guarantee.antt). That is all that `P1-02a`'s spec asks of an accepted pair, with powers of two for the alignments.

To see what is claimed, read those two files. `SPEC_LOCK.sha256` locks them. The code and the other proofs are free to change.

## What isn't

- **No C or Python code is proved.** The test here gives the proved program and `slice_guard.h` the same 6,000 cases, most of them at the edges, and they agree. That is a test, and not a proof.
- **Nothing here says that a slice's memory exists,** or that nobody changes it during a call. That is [`ASM-004`](../../TRUST_LEDGER.md).
- **Its tier is still 0.5.** Only the one proof kernel that is built into the compiler has checked these proofs, and [`Tier 1` and `Tier 2`](../../BLUEPRINT.md) both ask for two. The model in `SliceGuard.antt` has been checked by both.
- [RFC-0005](../../rfcs/0005-machine-code-gate.md#4-tcb-与外部假设影响) lists what has to be trusted. As any Rattle program, it may also stop for lack of stack.

## Checking it

```bash
python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts
```

This is Gate 4. It needs Linux on x86-64, `gcc`, and 8 GiB of memory. The first run downloads RattleX's bootstrapped compiler and has it prove the standard library, which takes about 20 minutes on two cores. Later runs take less than half a minute.
