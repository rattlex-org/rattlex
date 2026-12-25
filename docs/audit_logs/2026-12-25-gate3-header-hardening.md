# Public Audit Log: Gate 3 Header Hardening (2026-12-25)

Per [`GOVERNANCE.md`](../../GOVERNANCE.md), this records a Track-1 security hardening change to Gate 3 ([`scripts/run_c_suites.py`](../../scripts/run_c_suites.py)). Because it only refuses more headers than before, no RFC is required ([RFC-0004](../../rfcs/0004-when-an-rfc-is-needed.md)). Nothing changes in `antt/`, `rattle/`, or `x86-model/`, so no bootstrap is needed.

All PRs require maintainer approval under Default-Deny `CODEOWNERS`, so none of these could reach `main` unreviewed. However, Gate 3 itself reported `[PASS]` on crafted headers, which a reviewer relies on.

## What passed before (`ab882a2f8`)

| Gap | Root cause | Result before |
| :--- | :--- | :--- |
| C23 standard attribute syntax `[[gnu::section(...)]]` (and spaced `[ [ ... ] ]`, newline-split, or digraph `<:<:...:>:>`) | GCC 14/15 defaults to C23; `check_expanded()` only rejected `asm` and `_[_A-Z]` (`__attribute__`), and `check_names()` only ran `nm` without checking ELF sections | A corrupted `bitmap64.h` with `.text` bytes + `.init_array` passed `-O2` and ASan/UBSan with `[PASS]` and 0 assertions run |
| `__LINE__` divergence between checked text and compiled text | `check_header()` prepended `{begin}\n` before `content` (shifting `__LINE__` by +1), while `run_suite()` wrote raw `content` back for the real compile | A `#if __LINE__ == ...` guard showed benign code to `check_header()` and early-exit code to the real test binary |
| GNU nested functions / `__extension__` | `alone.c` was not compiled under strict `-std=c17 -pedantic-errors -Wtrampolines`, and `SAFE_RESERVED_RE` allowed `__extension__` (which silences `-pedantic-errors`) | Nested functions could generate executable-stack trampolines without any attribute |
| ELF object-file gaps | `nm` alone did not inspect ELF section headers, section types/flags, or symbol types | `.init_array*`, `.ctors*` (including numbered variants such as `.ctors.1`), `.fini_array*`, `.preinit_array`, custom sections, `OBJECT` data in `.text`, `IFUNC` symbols, and executable/missing `.note.GNU-stack` were not checked |
| Sanitizer vs non-sanitizer divergence | `check_header()` expanded only under the current invocation's flags | A `#ifdef __SANITIZE_ADDRESS__` branch could differ between plain and sanitized runs unnoticed |

## The change

1. **Compile the exact text that was checked.** `check_header()` returns the checked expanded text, and `run_suite()` writes that exact expansion (not the raw header) into the temporary header before building the test program. Any `__LINE__`-conditional or preprocessor-only divergence between check and build is eliminated.
2. **Enforce identical expansion with and without sanitizers.** For sanitizer-enabled header suites, `check_header()` expands the header both with and without `SANITIZERS` flags and refuses any difference.
3. **Compile headers under strict C17 and pin `-std=gnu17` for suites.**
   - `alone.c` now compiles with `-std=c17 -pedantic-errors -Wtrampolines -Wno-implicit-fallthrough`, and `__extension__` (along with `__int128`, unused by headers) is removed from `SAFE_RESERVED_RE`. On GCC 13, 14, and 15 this refuses C23 `[[...]]` attributes in every spelling (plain, spaced, newline-split, `<:<:...:>:>`), nested functions, and GNU extensions at the compiler's own parser, without false positives on strings like `"[[...]]"` or honest `switch` fallthrough.
   - `GCC` pins `-std=gnu17` and `-Wno-implicit-fallthrough` so test compilation does not drift across GCC default standards and accepts comment-stripped `switch` fallthrough in expanded headers.
4. **Replace `nm`-only checking with an ELF section and symbol-type allowlist (`readelf -SW` and `readelf -sW`, under `LC_ALL=C`).**
   - `check_sections()` allows only standard C17 sections (`.text`, `.rodata`/`.rodata.*`, `.data`, `.data.rel.ro*`, `.bss`, corresponding `.rela.*`, `.comment`, `.note.gnu.property`, `.eh_frame`, `.symtab`, `.strtab`, `.shstrtab`, and a required non-executable `.note.GNU-stack` with empty flags). All init/ctor/fini/preinit sections (including numbered variants), custom sections, writable `.text`, and executable non-`.text` sections are refused.
   - `check_symbols()` requires all defined symbols to be `LOCAL` (`static`) with `rx_*` (or compiler-generated `.`) names, requires `.text` symbols to have type `FUNC` (refusing `OBJECT` data in `.text`), requires `.rodata*`/`.data*`/`.bss` symbols to have type `OBJECT`, refuses `IFUNC`/`GNU_IFUNC` and special symbol types, and restricts `UND` references to `COMPILER_CALLS_RE`.

## Evidence

- **All existing suites pass with zero regressions** on GCC 15.2.0 (`x86-64` Linux, `RATTLEX_REQUIRE_KERNEL=1`): 11/11 C + ASan/UBSan suite runs (`bitmap64`, `slice_guard`, `numa`, `vma_stress`, `safetensors`, `quant_vnni`).
- **Expanded Gate 3 red-team suite (`scripts/gate3_end_to_end.py`)**: increased from 8 to **13 tests**, testing honest string `"[[...]]"` literals, honest `switch` fallthrough, all C23 attribute spellings, `__LINE__` divergence, nested functions and `__extension__`, sanitizer divergence, direct `check_object()` verification against real GCC objects (`.init_array`, `.init_array.101`, `.ctors`, `.ctors.1`, `.fini_array`, `.fini_array.1`, `.preinit_array`, custom section, `OBJECT` in `.text`, `IFUNC`, executable `.note.GNU-stack`, missing `.note.GNU-stack`), and a spy test proving `check_header()` invokes `check_object()` / `check_sections()` / `check_symbols()`.
- **Self-mutation check**: 11/11 deliberate weakenings of `scripts/run_c_suites.py` (reverting checked-text compilation, dropping `-std=c17`, dropping `-pedantic-errors`, re-allowing `__extension__`, removing `check_object()`, skipping `check_sections()`, cutting section checking down to `.init_array`, allowing `OBJECT` in `.text`, allowing `IFUNC`, skipping sanitizer equality, and skipping missing `.note.GNU-stack`) caused `gate3_end_to_end.py` to fail.

## What it doesn't cover

- **Same-process execution boundary.** Because a header's functions still execute in the same address space as the test binary, static checks cannot completely prevent deliberate in-process forgery (for example, C17 does not universally block indirect calls through function pointers, even though data cannot be placed in `.text` or on an executable stack). Full isolation would require running the header's code in a separate process and having the test judge its outputs. Until such architecture is adopted, header changes continue to require human review via `CODEOWNERS` (documented in [`docs/DEVELOPING.md`](../DEVELOPING.md)).

## Credits

- A Gemini audit of `ab882a2f8` discovered and reproduced the C23 `[[gnu::section]]` + `.init_array` Gate 3 bypass on GCC 15.2.0.
- Claude's review of an initial draft identified the pre-existing `__LINE__` check-vs-compile divergence, spaced/newline/digraph `<:<:...:>:>` spellings, nested functions / `__extension__`, ELF denylist gaps (numbered variants, data-in-`.text`, `IFUNC`, executable stack), sanitizer expansion divergence, and missing mutation coverage.
- This revision implements all four layers and regression tests, verified on GCC 15.2.0.

## Reproduce

```bash
python3 -I scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --strict-tier2 --root .
RATTLEX_REQUIRE_KERNEL=1 python3 -I scripts/run_c_suites.py --sanitize
python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 13 gate3_end_to_end.py
```
