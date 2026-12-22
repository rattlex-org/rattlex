# Public Audit & Gate Hardening Log — 2026-12-22 (`P0` / `P1` / Round-3 Micro-Hole Closure)

Per [`GOVERNANCE.md`](../../GOVERNANCE.md) (Principle 4, `v0.x` solo-maintainer Bootstrap Phase), every Track-1 specification, CI gate, or TCB change is accompanied by a public, reproducible audit record.

## Scope & Commits

| Commit | Scope | External / Independent Review Basis |
| :--- | :--- | :--- |
| `6169850b0` (`P0`) | Default-Deny `.github/CODEOWNERS`, `python3 -I` anti-`/unittest.py` isolation, `.cargo/config*` ban, `--strict-tier2` CI, `ASM-NNN` path scoping, unlisted public theorem check, `test_bitmap64.c` in Gate 3, honest `verify_task.sh` failure on unimplemented tasks | Claude comprehensive audit (`b1178dc`) + Double-blind clean-slate Gemini audit (`b1178dc`) |
| `8e458abaa` (`P1`) | Closed 4 sibling AnTT deserialization sites (`antt/kernels/proved/src/books.rs`, `rows.rs` `Object::takes`/`Rows::from`, `parts/index.rs:marks_of`, `second_reading.rs:strings`); calibrated `TRUST_LEDGER.md` (`Tier 0.5`, `Known Defects`), `BLUEPRINT.md`, `GOVERNANCE.md`, `RFC-0001`, and READMEs; synced patch to `openrattleorg/rattle#1321` (`b11b1d1ad`) | Claude audit (`b1178dc`) + Double-blind Gemini audit (`b1178dc`) |
| Round-3 Gate Closure (this commit) | Closed 3 residual gate micro-holes: (1) compiler-level per-file & total declaration-count lock (`103` total across 7 modules) + `unfoldable pub` / alias-hidden `abbrev pub` / nested `mod ... where` checks; (2) ban ANY `.cargo` entry including symlinks; (3) guarded unittest runner (`scripts/run_unittest_guarded.py`) with explicit test lists and minimum test-count assertions; plus `1.50 MiB` (`1,532 KiB`) Arena threshold precision and `tasks/*/README.md` status sync | Claude Round-2 audit (`8e458ab`) |

## Verification Evidence

- **GitHub Branch Ruleset (`protect-main`, ID `30146233`)**: Verified in GitHub UI on 2026-12-22 that `Require review from Code Owners` = ON, `Dismiss stale pull request approvals when new commits are pushed` = ON, `Organization admin` bypass = active (temporary `v0.x` solo-maintainer bootstrap), and 4/4 required checks (`DCO`, Gate 1, Gate 2, Gate 3) active.
- **Reproducible Commands Executed**:
  ```bash
  # Gate 1 guarded unit & red-team suite (blocks /unittest.py, test_aaa.py early exit, .cargo symlinks, and all 3 unlisted theorem syntax variants)
  python3 -I scripts/run_unittest_guarded.py --root-dir scripts --min-tests 25 \
    test_check_assumptions.py test_check_theorem_signatures.py

  # Gate 1 full strict scan + SPEC_LOCK.sha256 (50 locked files)
  python3 -I scripts/check_assumptions.py --ledger TRUST_LEDGER.md --spec-lock SPEC_LOCK.sha256 --strict-tier2 --root .

  # Gate 3 guarded Python FFI suite
  python3 -I scripts/run_unittest_guarded.py --root-dir prototypes/ffi_guard_python_demo --min-tests 5 \
    test_adversarial_ffi.py
  ```
- **CI Runs**:
  - `P0` (`6169850b0`): GitHub Actions Run `51050701200` — Gate 1 / Gate 2 / Gate 3 all green (47s).
  - `P1` (`8e458abaa`): GitHub Actions Run `51054109293` — Gate 1 / Gate 2 (687 AnTT tests + dual-kernel recheck) / Gate 3 all green.
  - Round-3 Gate Closure: Verified in CI immediately after push (zero changes to `antt/`, `rattle/`, or `x86-model/`).
