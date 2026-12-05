# Phase SR-II documentation

Status: isolated implementation and qualification; architecture decision gate.
Not production-ready.

| Document | Purpose |
|---|---|
| [`implementation-report.md`](implementation-report.md) | What was built, hashes, build results, runtime summary |
| [`security-backport-ledger.md`](security-backport-ledger.md) | Per-commit backport disposition and residual risk |
| [`runtime-qualification.md`](runtime-qualification.md) | Environment A/B, 19/19 legacy suite, limitations |
| [`module-lifecycle.md`](module-lifecycle.md) | Registration, refcounts, unload, stress, untested lifecycle paths |
| [`netfilter-and-isolation.md`](netfilter-and-isolation.md) | Table isolation, namespace/netfilter gaps |
| [`frr-compatibility.md`](frr-compatibility.md) | FRR 10.7.1 source-level matrix; runtime blocked |
| [`architecture-specific-validation.md`](architecture-specific-validation.md) | MIPS build vs MIPS runtime |
| [`../architecture/ADR-0002-runtime-strategy-decision.md`](../architecture/ADR-0002-runtime-strategy-decision.md) | SR-II decision and next phase |

Machine-readable manifests: `manifests/sr-ii/`.
