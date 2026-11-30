# Phase SR-IV records

Phase SR-IV covers repository establishment, deployment preparation and control-plane
qualification. It does **not** authorize H2, physical module loading, production-router
mutation, firmware/bootloader changes or a security waiver.

| Document | Status | Purpose |
|---|---|---|
| [`publication-audit.md`](publication-audit.md) | PASS | All-history publication audit and disposition |
| [`provenance.md`](provenance.md) | PASS | Source, license and external-component provenance |
| [`repository-status.md`](repository-status.md) | PASS | Official remote, branches, commit mapping, publication state |
| [`baseline.md`](baseline.md) | PASS | Public-safe read-only production baseline |
| [`recovery-readiness.md`](recovery-readiness.md) | PARTIAL | Public-safe recovery package checklist and residual risk |
| [`recovery-mechanisms.md`](recovery-mechanisms.md) | PARTIAL | Vendor recovery mechanisms; TFTP observed, live docs blocked |
| [`candidate.md`](candidate.md) | PASS (frozen; fault injection NOT TESTED) | Exact H2 candidate manifest and reproduction |
| [`h2-security-scope.md`](h2-security-scope.md) | PASS | Insertion-only impact and residual assessment |
| [`h2-runbook.md`](h2-runbook.md) | PREPARED, NOT AUTHORIZED | Bounded H2 procedure; stops at the authorization gate |
| [`frr-runtime.md`](frr-runtime.md) | BLOCKED — root cause found; runtime not established | FRR 10.7.1 management runtime and ordinary static route |
| [`sid-anchor.md`](sid-anchor.md) | PARTIAL | SID route-anchor compatibility matrix; dummy available but unqualified |
| [`frr-sid-programming.md`](frr-sid-programming.md) | BLOCKED — depends on C1 and a qualified anchor | FRR SID programming and dataplane evidence |
| [`firewall-gaps.md`](firewall-gaps.md) | NOT EXECUTED — gaps recorded; no new enforcement claim | Restricted-firewall gap execution and EdgeOS expressibility |
| [`strategy-b-disposition.md`](strategy-b-disposition.md) | PASS — not selected, remains unqualified | Strategy B disposition record |
| [`results.md`](results.md) | PASS | SR-IV decision gate, remaining blockers and H2 status |

Production baselines and recovery artifacts are kept outside Git. Only sanitized
summaries and procedure templates may appear here.

Specification: [`../../spec/sr-iv/requirements.md`](../../spec/sr-iv/requirements.md),
[`design.md`](../../spec/sr-iv/design.md), [`tasks.md`](../../spec/sr-iv/tasks.md).
Architecture decision: [`../architecture/ADR-0006-single-device-deployment-strategy.md`](../architecture/ADR-0006-single-device-deployment-strategy.md).
