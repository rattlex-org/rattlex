# Security Policy

## Scope

RattleX treats both **conventional security vulnerabilities** and **formal-verification soundness defects** as high-priority security issues, including:

1. **Proof-Kernel or Spec-Gate Soundness Bugs** — Any way to make one of the gates pass (`scripts/check_assumptions.py`, `antt`, `antt-core --kernel both`, `scripts/check_verdicts.py` or `scripts/recheck_verdicts.py`) while sneaking in an unapproved axiom, `?hole`, unchecked `SPEC_LOCK.sha256` bypass, or unsound proof term.
2. **Memory & FFI Boundary Violations** — Out-of-bounds access, integer wraparound, `Tainted<T>` bypass, or write-seal (`F_SEAL_WRITE`) circumvention in `runtime/` or `verified_libs/`.
3. **Syscall / Sandbox / Upstream Compiler Vulnerabilities** — Unmodeled side effects in whitelisted syscalls (`TRUST_LEDGER.md` `ASM-*` assumptions) or memory corruption in compiler/runtime code.

## Supported Versions

| Version | Supported |
| :--- | :---: |
| `main` / `v0.2.0` | Yes |
| `v0.1.1`, `v0.1.0`, `v0.1-alpha` | No. Please use `v0.2.0`: all three accept proofs and contracts that say something else than they seem to, in ways that are public and refused since. The proof of `slice_guard` in `v0.1.1` and `v0.1.0` still holds |
| Upstream `anthropics/rattle` (`3237c149`) | Report upstream issues directly to upstream maintainers |

## Reporting a Vulnerability

**Please do not open a public GitHub issue for an undisclosed security or soundness vulnerability.**

Instead, use **GitHub Private Vulnerability Reporting** on this repository:

- Go to **Security -> Advisories -> Report a vulnerability**:
  https://github.com/rattlex-org/rattlex/security/advisories/new

Please include:
- A minimal reproducer (`.antt`, `.rt`, `.c`, or CI bypass input),
- Which gate or assumption (`ASM-*`) is violated,
- Expected vs. observed behavior.

## Response & Disclosure Process

- We aim to acknowledge reports within **72 hours** and provide an initial triage assessment within **7 days**.
- Confirmed soundness or TCB defects are tracked explicitly in [`TRUST_LEDGER.md`](./TRUST_LEDGER.md) once patched, with full credit to the reporter unless anonymity is requested.
