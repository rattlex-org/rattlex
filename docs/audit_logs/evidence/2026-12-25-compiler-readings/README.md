# Five Programs That the Compiler `b60672d0` Misreads

Each is a program that this compiler accepts, or compiles to something else than it should. The [audit log](../../2026-12-25-compiler-readings.md) says what is wrong with each, and what the fixed compiler does. None of them is a proof for RattleX. After [RFC-0006](../../../../rfcs/0006-new-compiler-for-gate-4.md) switched Gate 4 to `bootstrap-af61b0992` (`2f959390…`), `scripts/gate4_end_to_end.py` runs all five programs on every Gate 4 run, and changes to this folder trigger Gate 4 in CI.

- `limit/`, `limit_imported/` and `dollar/` have a contract that says less than it reads. Copy one to `verified_libs/`, and the `theorem` step accepts it. (Gate 4 as a whole doesn't, since it asks every program for `specs/Lib.antt` and `proofs/Guarantee.antt`.)
- `macro_tail.rt`, `deref_dyn.rt` and `tuple_default.rt` need no proof. In `rattle/`, with that compiler as `$rattle`:

```bash
lib=(core=library/core/src/lib.rt os=library/os/src/lib.rt,core access=library/access/src/lib.rt,core,os
  global=library/global/src/lib.rt,core heap=library/heap/src/lib.rt,core,os,access
  alloc=library/alloc/src/lib.rt,core,global std=library/std/src/lib.rt,core,os,access,global,heap,alloc)
$rattle build --unproved --library-crates core,os,access,heap,global,alloc,std --crate-name program --output /tmp/program \
  "${lib[@]}" program=PROGRAM.rt,core,std
/tmp/program; echo $?
```
