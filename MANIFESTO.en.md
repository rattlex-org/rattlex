# The RattleX Manifesto

> **Many Machines. One Contract. Verified by Design.**
>
> *中文版：[MANIFESTO.md](./MANIFESTO.md)*

---

## 1. Why Rattle Matters

As large language models generate an increasing share of production software, engineering faces a structural bottleneck: code generation now outpaces human review and conventional testing. When systems are written at machine speed, sampling-based tests alone can no longer guarantee correctness or safety.

**Rattle**, open-sourced by Anthropic as a research preview, introduced an important architecture. By pairing a Rust-like systems language with an AI-oriented proof assistant and end-to-end verification down to machine-code bytes, it shifts human oversight from sprawling implementations to concise, machine-checked contracts.

That direction is too important to leave unfinished.

---

## 2. Why It Must Evolve

As released, upstream Rattle leaves three clear gaps:

1. **No ongoing maintenance**: Upstream explicitly states that the repository is unmaintained and does not accept community contributions.
2. **Incomplete verification and auditing**: Key components of the trusted computing base remain unaudited and single-checker, leaving parts of the original vision unproven in practice.
3. **Overly narrow scope**: Memory-mapping fragmentation around 64 GiB, missing minimal-safe `mmap` and modern low-precision/SIMD primitives, and proof loss across Python/C `.so` boundaries keep it isolated from real-world large-memory systems and AI infrastructure.

An architecture this promising should not remain a closed snapshot. It deserves sustained maintenance, independent auditing, and practical engineering across real machines and ecosystems.

---

## 3. Defending Open Source and Community Autonomy

Building RattleX is also a defense of open-source autonomy.

As commercial labs increasingly restrict how independent developers access frontier intelligence and model-training infrastructure, critical foundational tooling cannot depend on the goodwill or roadmap of any single company. The open-source community must own neutral, durable, high-assurance tools of its own.

We will not prove the community's capability with slogans, but with verifiable artifacts: formal proofs checked by independent kernels, differential tests against real silicon, and production-grade benchmarks. **The community is capable of advancing frontier systems work on its own.**

---

## 4. Our Commitment

Every line of RattleX—source code, formal specifications, hardware models, proof checkers, and blueprints—remains **fully open source** under four public commitments:

- **Open direction**: End-state goals and dependency graphs live publicly in [NORTH_STAR.md](./NORTH_STAR.md) and [BLUEPRINT.md](./BLUEPRINT.md).
- **Explicit trust**: Every remaining assumption and TCB component is tracked openly in [TRUST_LEDGER.md](./TRUST_LEDGER.md) for independent audit.
- **Machine-checked collaboration**: Frozen contracts, automated proof gates, and hardware differential testing—not politics—govern merges for both humans and AI agents.
- **Shared utility**: No private gates and no closed-core capture.

**Everyone contributes to one shared foundation; that foundation serves everyone in return.**

If you share this goal, pick an open task in [BLUEPRINT.md](./BLUEPRINT.md) or audit our assumptions in [TRUST_LEDGER.md](./TRUST_LEDGER.md).
