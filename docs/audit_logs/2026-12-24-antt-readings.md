# Public Audit Log: Texts That AnTT Misread, and Twelve Fixes from Open Rattle (2026-12-24)

Per [`GOVERNANCE.md`](../../GOVERNANCE.md), this records a Track-1 change with two parts: fixes for `antt/`, and a new rule in Gate 2. Both only refuse more than before, so there is no RFC. Nothing changes in `rattle/` or `x86-model/`, and no bootstrap is needed before the merge.

## The problem

The proof kernels check what AnTT hands them. They can't know whether that is what the text says. AnTT's own [record](../../antt/docs/soundness-record.md) lists places where it isn't, and four of them were tried here with RattleX's `antt`:

| Row | Example | Before | Now |
| :--- | :--- | :--- | :--- |
| E302 | `suc zero «package».lib.X.+ suc zero package.lib.X.+ suc zero` is 0, with a block named `«package»` in which 1 + 1 is 0. As written, it is 1. | Proved | Refused |
| R89 | A `mutual` block says that `⋆` groups from the right, and `a ⋆ b ⋆ c` is grouped from the left | Proved | Refused |
| E172 | Two `use` lines bring one operator with two groupings, and their order decides what `a ⋆ b ⋆ c` means | Accepted | Refused |
| E291 | A library is mounted at a path that AnTT can't read, where another module may lie | Accepted | Refused |

None of this touched RattleX's theorems. They use no such notation, and their meanings in `THEOREM_SIGNATURES.lock` are the same with the fixed AnTT.

## The fixes

They come from [Open Rattle](https://github.com/openrattleorg/rattle), another fork of the same upstream. [`NOTICE`](../../NOTICE) has every commit and author, and each fix is a commit of its own here.

| Fix | How it was checked here |
| :--- | :--- |
| E302, R89, E172 | The texts above are now tests of Gate 2. All three tests fail with the `antt` of before. |
| E291: a path that can't be read is an error | Tried with the command, before and after. Its own tests pass, also without root rights, which one of them needs. |
| C125: a check stops if it can't remove old results | Its own tests pass |
| Counts of 2^32 or more are refused in the kernel `proved` | Read line by line, and its own test. See below. |
| Shared values stay alive while they are written, so that a new one can't pass for an old one | Its test fails without the fix |
| An archive with two parts of one name is refused | Its test fails without the fix |
| Sealed definitions are listed among the names of a file | Its test fails without the fix |
| Equal sets of reads are written as equal bytes | Its test fails without the fix |
| A char literal must be exactly one char | Its test fails without the fix |
| A bool must be written as 0 or 1 | Its test fails without the fix |

**The change in the kernel `proved`.** A crafted file of 4 GiB could make a count wrap around to 0, and so skip the check of which class a variable has. Upstream found nothing false that follows from it. The change is in `grammar.rs`, `books.rs` and `lib.rs`. These are the parts of that kernel that people have to read, and not the parts that its proof in Lean covers, so that proof still holds. The counts now stop the check instead. If that happens while a result is being stored, the session is marked as torn and gives no more answers.

**The record.** AnTT's record now lists E172 as closed, which Open Rattle's still has as open. Two of its totals were wrong after the fixes, and are right here: six open ways to a false statement, and 62 open rows in which a text means something else than it says.

## The new rule in Gate 2

Of the 62 rows that stay open, 19 are about names and operators. One of them, E269, was reproduced with the fixed AnTT, and is now in [`known_fail/`](../../tests/soundness_regressions/known_fail/E269-antt-path-with-two-meanings.md). So `rattlex_core` and the goals must do without the notation that leads there. [`check_notation.py`](../../scripts/check_notation.py) refuses:

- imports that aren't a plain list of names, such as `use *`, `as`, or a module with arguments, and paths through a library or `package`;
- operators and fixities of their own, `«names»`, `open`, and block comments;
- blocks (`mod`, `module`, `mutual`), since a premise of a block counts in statements far below it;
- names of their own that look like a term: with `x+1 = 2` somewhere above, `f x ≡ x+1` says that `f x` is 2;
- a meaning of their own for a sign, for a name that needs no import such as `⊥` or `Path`, or for an imported name: if `⊥` is defined as `ℕ`, a theorem that ends in `→ ⊥` seems to say "never", and says nothing;
- characters that look like others or don't show, such as a Cyrillic `а`.

By their descriptions, 11 of the 19 rows need something from this list, and so do the usual forms of E280, which stands for a whole class. All present texts pass unchanged. `Proof.antt` is free to use everything, because the gate compares what it proves with the locked goal. The proofs of programs are too, because their claims are in Rattle and not in AnTT.

To test the rule against AnTT itself, it was run on the 121 files of the standard library. `antt tokens` finds 1,388 uses of refused notation there, and the rule found all of them.

The maintainer's review of the first draft, with Gemini, found that the draft knew `mod` but not `module`, which means the same, and that it let block comments, `package` and paths pass inside imports. The rule now takes AnTT's own list of keywords ([`words.json`](../../antt/tools/words/words.json)), and a test fails if a keyword is neither allowed nor refused. Looking for more of this kind led to the names such as `x+1`, and to signs with a meaning of their own.

The second draft looked for those meanings in the text itself. An independent review found that it missed `⊥` in some places where a name can be declared, such as `data ⊥ {ℓ}` or `λ (x : ℕ) ⊥. ⊥`, and signs with a declaration of their own, such as `¬`. AnTT has many ways to declare or bind a name, so the rule no longer looks for them. It asks AnTT instead: `antt tokens` says for each name in a text where its definition is. For a sign or a name that needs no import, that must be AnTT's prelude or a library in `antt/`, and if AnTT doesn't say, the text is refused. This also covers `Path`, `Unit` and the imported names, which AnTT lets a text define again, and which neither draft looked at.

Each of these texts is now a test in Gate 2, where the real `antt` accepts it and the rule refuses it.

## Found on the way

**Gate 1 took a part of some names for a comment.** `x--y` is a name in AnTT, but Gate 1 skipped everything after the `--`. So it didn't see the axiom in `mod _ (x--y : T) where axiom f : A`. Gate 2 did refuse that axiom. Gate 1 now sees it too, and has a test for it.

## What it doesn't cover

- **The rule is no complete list.** Among the 8 rows that it doesn't stop is E30: in a pattern, a misspelled constructor is a new variable, and AnTT mostly warns of that. What a statement means is in `THEOREM_SIGNATURES.lock` and `GOALS.lock`, and a reviewer should read it there.
- **The other 43 open rows** are about what AnTT fills in by itself, such as an implicit argument (29), and about editors and programs that embed AnTT (14). The lock shows what was filled in.
- **Gate 4 doesn't have the fixes yet.** It uses the released compiler, which has the older AnTT in it, until the next bootstrap. `slice_guard` has no operators of its own, so E302, R89 and E172 don't concern it.
- **Three of the fixes' tests don't run in CI**: the two for C125, and one of five for E291. They are part of a larger set in `antt-elab` that takes more memory to build. They were run by hand, and pass.
- **Other fixes of Open Rattle** for the compiler `rattle/` come in a later change, since they need a new bootstrap.

## Reproduce

Build `antt` and `antt-core` as [`docs/DEVELOPING.md`](../DEVELOPING.md) says, and then:

```bash
python3 -I scripts/check_proofs.py
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 14 gate2_end_to_end.py
cd antt
cargo test -p antt-bytes -p antt-text -p antt-tree -p antt-values -p antt-formats -p antt-judge -p antt-proved
cargo test -p antt-elab --test conflicting_import_fixities --test mutual_block_fixities \
  --test qualified_operators_behind_package --test qualified_operators_in_one_sequence \
  --test unreadable_module_paths
```
