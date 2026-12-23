# Public Audit Log: Public Surface Lock (2026-12-23)

Per [`GOVERNANCE.md`](../../GOVERNANCE.md), this records a Track-1 change to Gate 2. It changes nothing in `antt/`, `rattle/` or `x86-model/`, so no bootstrap is needed.

## The problem

`scripts/check_theorem_signatures.py` judged whether a public declaration looked like a theorem, and only then required it in `THEOREM_SIGNATURES.lock`. A declaration that didn't look like one passed:

```antt
abbrev pub every_slice_is_memory_safe : {P : Type 0} → P → P
every_slice_is_memory_safe p = p
```

This raised a module's declaration count, which is locked too. Moving a private lemma into the proof that used it lowered the count again, and then Gates 1 and 2 both passed.

## The change

Gate 2 now checks every public name of `rattlex_core` in two ways:

1. **The names.** The lock lists all 159, and Gate 2 fails if one is added, removed or changed. The list comes from the interfaces that `antt check` writes, so `antt` decides what is public. The script doesn't parse source for it.
2. **What each name means.** Each name must be a locked theorem, or a locked theorem's statement must use it. `antt-core --show` prints every definition below a statement in full, and `block_sha256` already covered that text. Today's 159 names all meet this rule.

The 41 theorem entries that were already locked haven't changed.

Listing a public value as if it were a theorem isn't enough if other modules can unfold it, since an entry holds only its type.

The script itself now also refuses a lock that doesn't ask for both kernels, or that allows a native extension other than `nat`. Until now only `SPEC_LOCK.sha256` guarded those lines.

## The declaration count is no longer locked

The lock held the number of declarations in each file, to catch public ones that the older check missed. The list of public names does that now. The count also stopped every private helper lemma until a maintainer updated the lock, so it is gone.

It caught one more thing by accident. The workflow ran `antt check src | tee`, which hides a failure of `antt check`, so a broken private module showed only as a wrong count. The step now sets `pipefail`, and the script requires `antt check` to report that it accepted every file and the whole library.

## Who updates the lock

A contributor can now lock a new theorem with `--update --add <theorem>`, and a maintainer reviews the statement. That needs no RFC. Changing or removing a locked entry still does. The steps are in [`docs/DEVELOPING.md`](../DEVELOPING.md#6-adding-a-theorem-or-a-public-definition).

## An earlier version that was not enough

The first version of this change was never merged. It locked the text of each `pub` line. The maintainer's review found that `antt` reads more than such a line shows. Each edit below compiled and left the locked text as it was:

| Edit | What changed |
| :--- | :--- |
| A blank line in a declaration, then more of it | The type, a new constructor, or one more re-exported name |
| `mod _ where` becomes `mod _ (hyp : 1 ≤ 0) where` | Every declaration in the block gets a false hypothesis |

Checking those turned up two more, which no lock of the declaration's own text can catch:

| Edit | What changed |
| :--- | :--- |
| A private `abbrev` that a public type uses | The public type |
| The value of a public definition | What each user of it computes |

The names and definitions of that time were covered by `block_sha256`, so these edits needed a public definition or re-export that no locked theorem used.

## Evidence

`scripts/gate2_end_to_end.py` runs in Gate 2. It makes each of the edits above on a copy of `rattlex_core`, compiles it with the real `antt`, and requires Gate 2 to refuse it. It also requires an edited proof, a new private lemma, a new private module and a comment with the word `pub` to pass, unless `antt` refuses them.

The unit tests of Gate 1 went from 25 to 31. Each of 43 deliberate faults in the new code fails at least one test.

## What it doesn't cover

- It shows that a public name or its meaning changed. Whether the new one says anything useful is for the reviewer.
- A locked theorem about a definition can be trivial, such as `f ≡ f`. That locks what `f` is, and proves nothing about it.
- An entry for a public value that is not an `abbrev` or `unfoldable`, and not a theorem, holds its type but not its value. The reviewer sees that the entry states no fact.
- For a name re-exported from another library, it locks which item the name stands for, but not that item's definition.
- It covers `rattlex_core` alone, and no `.rt` code.
- The older check still reads source text. It refuses two harmless forms: a public theorem in a `mod _` block, and `pub from ... use`. Neither is in use today.
- The other findings of the same review, `SEC-01`, `SEC-02`, `SEC-04` and `SEC-05`, are still open.

## Credits

A Gemini review of `13e8f455f` found the problem (`SEC-03`). J. Logos found the gaps in the first version and proposed to use the compiler's own output. Claude wrote and tested both versions.

## Reproduce

```bash
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 31 \
  test_check_assumptions.py test_check_theorem_signatures.py
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 6 gate2_end_to_end.py
```

The second command needs `antt` and `antt-core`. For the rest of Gate 2, run the commands in [`docs/DEVELOPING.md`](../DEVELOPING.md).
