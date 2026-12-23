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
3. **Overly narrow scope**: Memory-mapping fragmentation when zeroed and unzeroed large blocks alternate, missing minimal-safe `mmap` and modern low-precision/SIMD primitives, and proof loss across Python/C `.so` boundaries keep it isolated from real-world large-memory systems and AI infrastructure.

An architecture this promising should not remain a closed snapshot. It deserves sustained maintenance, independent auditing, and practical engineering across real machines and ecosystems.

---

## 3. Technology Must Serve People: Choosing Independence and Open Source

Building RattleX is not only a systems engineering effort—it is a commitment to developer autonomy and open-source independence grounded in four principles:

1. **Tools exist to empower, not restrict**: Within the bounds of law, basic ethics, and personal responsibility, individuals have the right to use tools they legitimately purchase or acquire to explore, build, and realize their ideas. Addressing real-world misuse is first a challenge of improving safety alignment—not shifting the burden onto lawful everyday developers.
2. **Real safety must never become gatekeeping**: We respect the importance of technical safety and recognize model providers' duty to mitigate genuine risks. Yet safety should not become a rationale for tightening access against independent developers, widening resource barriers, or concentrating frontier capabilities permanently inside a handful of large institutions. Lack of corporate backing or special authorization should never disqualify someone from advancing technology.
3. **Independence proven through engineering, not permission**: We refuse to hinge our future on any single company's license, gatekeeping, or shifting terms. Even under constraints of model access, compute, and resources, disciplined engineering, formal contracts, and open collaboration can produce reliable, genuinely valuable foundational systems.
4. **Turning individual work into shared infrastructure**: We have no interest in hoarding these results as a private moat. By staying fully open source, we turn individual contributions into durable public infrastructure that anyone can inspect, improve, and build upon.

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
