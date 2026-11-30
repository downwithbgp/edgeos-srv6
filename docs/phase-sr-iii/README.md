# Phase SR-III — gate closure and security/interoperability assessment

Status: **partial gate closure**. Strategy A remains a research candidate. It is not
production-qualified, not hardware-lab eligible and not a security waiver.

## Documents

| Document | Purpose |
|---|---|
| [`baseline-audit.md`](baseline-audit.md) | SR-II reproduction, hash provenance and harness audit |
| [`functional-forwarding.md`](functional-forwarding.md) | x86-64 forwarding evidence and behavior matrix |
| [`lifecycle-and-instrumentation.md`](lifecycle-and-instrumentation.md) | Instrumented lifecycle and concurrency scope |
| [`threat-model.md`](threat-model.md) | Stock-core/module threat model |
| [`backport-ledger.md`](backport-ledger.md) | CVE and upstream-fix dispositions |
| [`strategy-b-feasibility.md`](strategy-b-feasibility.md) | Off-device Strategy B minimum-change assessment |
| [`netfilter-report.md`](netfilter-report.md) | Netfilter/interop kernel build and gate status |
| [`interoperability.md`](interoperability.md) | Connected legacy/modern status |
| [`mips-malta.md`](mips-malta.md) | Generic MIPS runtime status |
| [`frr-compatibility.md`](frr-compatibility.md) | FRR F1/F2 status |
| [`review.md`](review.md) | Independent review record and resolution |
| [`../architecture/ADR-0003-security-and-runtime-qualification.md`](../architecture/ADR-0003-security-and-runtime-qualification.md) | Decision gate |

Machine-readable artifacts and gate state are in `manifests/sr-iii/`.
