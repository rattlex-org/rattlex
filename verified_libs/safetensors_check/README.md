# `safetensors_check`: is this file's header good?

Most model weights come as [`safetensors`](https://github.com/huggingface/safetensors#format) files, and what such a file says of itself comes from a stranger. This program reads that part, and says whether it is well formed. It is `P2-03a`, and the second RattleX program that is proved down to machine code.

```
safetensors_check < model.safetensors
```

| Exit status | Meaning |
| :---: | :--- |
| 0 | The header is good: the grammar allows it, no name comes twice, and the tensors fill the rest of the file, with no gap and no overlap |
| 1 | It isn't. No file of this length that starts with the bytes read so far has a good header, or the file ended too early |
| 2 | The file's length or its bytes couldn't be had, as from a pipe or a folder |

[`SPEC.spec`](../../tasks/P2-03-safetensors/P2-03a-header-check/SPEC.spec) says exactly which headers are good, and [RFC-0007](../../rfcs/0007-safetensors-header-check.md) why, with examples. It is stricter than the official library in a few points: a name can't come twice, a tensor's fields have one order, and a name has no escapes.

## What is proved

For every input, however the system cuts it into reads:

- **Status 0 is only for files that [`Accepted`](../rattlex_core/src/SafeTensorsHeader.antt) allows.** That is the grammar and the rules of `SPEC.spec`, written in AnTT, and not a description of how this program works.
- **Status 1 is only for files that it doesn't allow**, whatever comes after the bytes that were read. So a program that refuses everything couldn't have this proof.
- **Status 2 is only for a system call that failed**, and there is no other status. So nor could one that always gives up.
- **Its own code only asks for the file's length, goes back to its start, and reads.** At any moment, its calls so far are the first few of those. It opens nothing and writes nothing.
- **It never panics.**

To see what is claimed, read `Exits` and `Follows` in [`specs/Lib.antt`](./specs/Lib.antt), sections 1 to 3 of [`SafeTensorsHeader.antt`](../rattlex_core/src/SafeTensorsHeader.antt), and [`proofs/Guarantee.antt`](./proofs/Guarantee.antt). `SPEC_LOCK.sha256` or `THEOREM_SIGNATURES.lock` locks them. The code and the other proofs are free to change.

## What isn't

- **That it gives an answer.** A read may wait for ever. Any Rattle program may also abort for lack of memory or stack, and then a signal ends it, not an exit status. So the proofs alone don't show that it ever gets anywhere: `test_program.py` runs it on 60 examples and 6,000 random files.
- **Anything about the tensors' own bytes.** Only their number is checked.
- **That the file stays the same.** Somebody may change it while the program reads it, or afterwards.
- **That the AnTT rules say what `SPEC.spec` says.** People have to compare the two. [`test_program.py`](./test_program.py) helps a little: it has the grammar a third time, as regular expressions, and compares the two on those files.
- **Anything about the C parser** [`safetensors_header.h`](../../runtime/safetensors/safetensors_header.h). It takes other files than this program does, and has no proof.
- **Anything about the runtime's own calls**, which start the process, end it and get memory. [No claim about calls covers those](../../rattle/docs/THREAT_MODEL_DETAILS.md#what-a-proved-build-guarantees). `strace` shows `sysinfo`, `getrlimit`, `rt_sigprocmask`, `rt_sigaction`, `exit_group`, and `mmap` and `madvise` for memory that belongs to no file.

## How it is built

- [`src/header.rt`](./src/header.rt) reads one byte at a time and keeps 15 numbers and where it is. Each function gives just what the function of the same name in section 4 of `SafeTensorsHeader.antt` gives.
- [`src/table.rt`](./src/table.rt) keeps the names and the offsets. It sorts both, to find a name that comes twice, and to see whether the tensors follow each other.
- [`src/main.rt`](./src/main.rt) makes the system calls.

A header of 300 tensors takes less than 5 ms, and one of nearly 100 MB about 2 s.

## What has to be trusted

The same as for [`slice_guard`](../slice_guard/README.md#what-has-to-be-trusted): the model of x86-64 and Linux, and the claim. The recheck with both kernels doesn't trust the compiler. It holds the program to a claim of its own, [`safetensors_check.antt`](../../rattle/bootstrap/recheck/claims/safetensors_check.antt), which is locked too.

**The program is `Tier 2`** by the rules of the [`BLUEPRINT`](../../BLUEPRINT.md). That is said of this program only.

## Checking it

```bash
python3 -I scripts/check_verdicts.py --work ~/.cache/rattlex-verdicts
```

This is Gate 4. [`docs/DEVELOPING.md`](../../docs/DEVELOPING.md#the-recheck-with-both-kernels) says how to run the recheck.
