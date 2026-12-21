<!-- Modified by RattleX (P0-01): added RattleX governance & proof-gate skill reference. Original file Copyright 2026 Anthropic PBC (Apache-2.0). -->

# Working with this repository

Rattle is a Rust-like language whose contracts and proofs are written in AnTT, a proof assistant. Neither is Rust, Lean or Agda, so read the matching skill before you write any.

| To write | Read |
|---|---|
| RattleX blueprint tasks, governance, contracts or PRs | [skills/rattlex/SKILL.md](skills/rattlex/SKILL.md) (mandatory red lines & Proof-Gate workflow) |
| Rattle code, contracts or proofs (`.rt` files, `specs/`, `proofs/`) | [skills/rattle/SKILL.md](skills/rattle/SKILL.md), then the one below |
| AnTT definitions or proofs (`.antt` files) | [skills/antt/SKILL.md](skills/antt/SKILL.md) |

The compiler has to be [built from source](rattle/README.md#building-from-source) first, which takes hours. Check for `rattle/build/rattle` before you start that.
