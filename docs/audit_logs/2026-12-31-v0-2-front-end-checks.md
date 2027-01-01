# The Checks of Rattle's Front End Before `v0.2` (2026-12-31)

[`BLUEPRINT.md`](../../BLUEPRINT.md), section 3, asks for two things before each release from `v0.1` to `v0.3`: checks of Rattle's front end, and a batch of serious upstream defects mended. This is the record of both for `v0.2`. That of `v0.1` is [here](./2026-12-26-v0-1-frontend-mutation-fuzz.md).

**No proof covers the front end.** A theorem is about the program that the front end made of the text. If it misreads a text, the theorem is true, but of another program. These are tests: they find mistakes, and can't show that there are none.

## Result

**None of the three scripts found a mistake in the compiler.** One of them, `compare_front_end.py`, raised three false alarms on the way. They are mended, and described below.

| Script | Result |
| :--- | :--- |
| [`compare_front_end.py`](../../scripts/compare_front_end.py) | 3,220 programs do the same with Rattle and with `rustc`, in 83,184 runs |
| [`fuzz_slice_guard_frontend.py`](../../scripts/fuzz_slice_guard_frontend.py) | No crash, and no verdict for a wrong version |
| [`fuzz_safetensors_check_frontend.py`](../../scripts/fuzz_safetensors_check_frontend.py) | The same, and the program's own test takes each branch that can be taken |

- **Compiler**: [`bootstrap-682e71a06`](https://github.com/rattlex-org/rattlex/releases/tag/bootstrap-682e71a06), `7793d22cee80a39d3ca39f517c5d00fb583d508ac5b482bb992b70db9dad7625`
- **`rustc`**: 1.97.0 (2d8144b78 2026-07-07), which shares no code with Rattle's front end
- **Seed**: `3262223592`. It is `c27194e8`, the start of the hash of #48's merge commit, so nobody picked it
- **Again**: `python3 -I scripts/compare_front_end.py --work ~/.cache/rattlex-verdicts --seed 3262223592`, and the same for the other two

## 1. Does Rattle read a program as `rustc` does?

| Programs | Made | Taken by both | Runs | Different |
| :--- | ---: | ---: | ---: | ---: |
| `slice_guard` with random changes | 1,500 | 245 | 7,089 | 0 |
| `safetensors_check` with random changes | 1,500 | 289 | 21,345 | 0 |
| Random functions | 3,000 | 2,386 | 45,750 | 0 |
| Variants of a template with structured types | 300 | 300 | 9,000 | 0 |

Both refuse 3,050 others, 29 changes changed nothing, and `rustc` alone refuses 1. Rattle alone refuses none. 3,139 inputs are left out, since the program panics or doesn't end there with `rustc`. Without a proof, Rattle has no check for an overflow, so those can't be compared.

**Would it notice a misreading?** For these, Rattle alone got a changed text:

| Changed | Noticed |
| :--- | ---: |
| One `^` to `\|` in a random function, where that makes a difference | 21 of 21 |
| `Ok(Tag::Zero)`, `Ok(Tag::One(_))` and `Ok(Tag::Pair(_, _))`, each | 20 of 20 |
| `Err(_)` | 16 of 20 |
| One operator or literal of `safetensors_check` | 87 of 111 |

Some changes of the last two rows make no difference at the inputs, so not all can be noticed.

## 2. Crashes, wrong versions, and branches

| | `slice_guard` | `safetensors_check` |
| :--- | :--- | :--- |
| Damaged code | 160 texts, no crash | 600 texts, no crash |
| Damaged contracts | 20 texts, no crash | 100 texts, no crash |
| Wrong versions | 26, and none gets a proof | 27, and none gets a proof |
| The proved executable beside other builds | 2,000 inputs beside three others, 100 beside two, no difference | 5,000 files and 6 other inputs beside three others, no difference |

- **One "damaged" contract of `safetensors_check` still has a proof**, because the damage left it as it was. One of `slice_guard` has 128 needless parentheses, and is meant to pass.
- **Branches**: 391 outcomes, of which the program's own test never takes 9. `NEVER_TAKEN` in the script says why nothing can take those.

## 3. The false alarms

All three were mistakes of `compare_front_end.py`, and not of the compiler. Each time, the old result was looked into before the script was changed.

| Seed | What it said | What was wrong |
| :--- | :--- | :--- |
| `20261231`, a trial | It noticed 15 of 61 misreadings, less than a quarter | Only those 15 make a difference. The old compiler gives the same 15. Of 40 more seeds, 4 failed in this way. Now `rustc` tells which ones matter, and all of them have to be noticed |
| `3262223592` | Only Rattle refuses change 621 of `safetensors_check` | The change put `#[never_panics]` after the last arm of a `match`. `rustc` refuses an attribute there too, but the script had removed that line for it. Now it removes only the one before `main` |
| `4`, a trial | Only Rattle refuses change 1119 of `safetensors_check` | The change made an array of `2^64 - 1` bytes. `rustc` refuses it too, but only when it makes the code, and the script didn't go that far. Now it does before it says so |

After that, section 1 was run again from the start, with the same seed. The other two scripts didn't change, so their first run counts. A second machine gave the same numbers for section 1, with `rustc` 1.98.1.

**A fourth one is known, and not mended.** Only whether both compilers take a program was then compared with 24 more seeds, 4, 6 to 8 and 100 to 119: 72,000 changed programs and 72,000 functions. Seed 103 found the one exception. Its change 91 of `safetensors_check` turned `state.at as usize` into `digit as usize`, where `digit` is a function. `rustc` makes a number of its address. Rattle has no such cast and refuses it, as it should. Mending the script changes what each seed makes, so it waits for `v0.3`. Until then, a seed may find it again.

## 4. All of upstream's tests

Since `v0.1.1`, `rattle/compiler/` has changed, so [`docs/DEVELOPING.md`](../DEVELOPING.md#before-a-release) asks for all of upstream's tests once. They ran on a cloud machine with the new compiler: 4,092 of 4,095 passed. The other three, all under `//tests/language/long_tuples`, didn't build, since a fix in `v0.1` had left them out of date. #47 mended them, and 6 of 6 passed there afterwards. [The record of the bootstrap](./2026-12-30-v0-2-bootstrap-and-compiler-switch.md) has the details.

## 5. The second batch of defects

| Defect | Now |
| :--- | :--- |
| Eight texts that AnTT misread (`KD-006`: `E269`, `E280`, `E281`, `E288`, `E307`, `R101`, `R111`, `R131`) | Refused, in Gate 2, in the recheck and in Gate 4's compiler. Gate 2 tests all eight. [Record](./2026-12-28-antt-batch2-seven-fixes.md) |
| Ten contracts that say less than they seem to (`KD-008`), and two more with a `pub const` | The compiler refuses ten of the twelve. `check_contract_patterns.py` refuses all twelve in Gates 1 and 4. The two that are left use a private constant that no code refers to, so `KD-008` stays open. [RFC-0008](../../rfcs/0008-v0-2-compiler-for-gate-4.md) says why |

**Still open**: `R131` is fixed for a library's root alone, `E190` moves to `v0.3`, and AnTT's own record lists more. [`TRUST_LEDGER.md`](../../TRUST_LEDGER.md) has them.
