# Public Audit Log: Gate 3 Expands a Header Twice (2026-12-27)

This records a repair of Gate 3 ([`scripts/run_c_suites.py`](../../scripts/run_c_suites.py)), as [`GOVERNANCE.md`](../../GOVERNANCE.md#when-a-change-needs-an-rfc) asks for. It only refuses more headers than before, so it needs no RFC. It changes nothing in `antt/`, `rattle/` or `x86-model/`, so it needs no bootstrap.

## What was wrong

Gate 3 tests three C headers that anyone may change, with test programs that are locked. It has gcc expand the header, checks the text that comes out, and compiles that text with the test.

Gcc expands the text once more when it compiles it, and the check didn't allow for that. C also has a second spelling of `#`, which is `%:`. A header could put an empty macro before a `%:` line. In the first expansion that line is no directive, since something stands before it. The macro then disappears, and in the second expansion the line is one. The check looked only for lines that begin with `#`.

So a header could turn `assert` or `exit` into nothing, and the locked test then passed whatever the header did.

| Header, with `v0.1.0` | Result |
| :--- | :--- |
| `slice_guard.h` that accepts all slices | Refused |
| The same, with `assert` switched off by `%:` lines | **Passed**, also with the sanitizers |
| `bitmap64.h` whose allocation marks no slot | Refused |
| The same, with `exit` switched off by `%:` lines | **Passed**, also with the sanitizers |
| `safetensors_header.h` with `%:` lines | **Passed** the check |

This was so with gcc 13.3, 14.2 and 15.2.

## What it didn't affect

- **The proof of `slice_guard`.** Gate 4 and its recheck don't rest on Gate 3. The proved program contains no C code of ours.
- **What is in the repository.** None of the three headers has such a line. A maintainer has to approve each change, too.

## The change

1. A line that begins with `#`, `%:` or `??=` counts as a directive, and only constants with our own names may be defined.
2. The checked text has to stay the same when gcc expands it again. This is about the cause, so it doesn't depend on how a directive is spelled.
3. The text also has to be the same without the test. Before, a header could ask whether `<stdio.h>` had been included, and show the test other code than it shows its users.

## Evidence

- All 11 runs of the C suites pass with gcc 13.3, 14.2 and 15.2, so no honest header is refused.
- `gate3_end_to_end.py` has the attacks above. It fails if any one of the three rules is taken out.
- Gemini and Claude each tried other ways to get past the new check, 29 in all, with a few that both tried. 21 were refused. The other 8, such as `__COUNTER__` or `__DATE__`, are allowed, and can't change a test.

## What it doesn't cover

A header still runs in the same process as its test, so a hostile one may find another way. [`docs/DEVELOPING.md`](../DEVELOPING.md) says so, and changes to these headers still need a person to read them.

## Credits

Gemini found this in its audit of `v0.1.0`. Claude confirmed it and wrote the fix, and Gemini tested that with gcc 15.2.

## Reproduce

```bash
python3 -I scripts/run_c_suites.py --sanitize
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 13 gate3_end_to_end.py
```
