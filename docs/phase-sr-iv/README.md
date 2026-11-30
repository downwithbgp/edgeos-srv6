# Phase SR-IV records

Phase SR-IV covers repository establishment, deployment preparation and control-plane
qualification. It does **not** authorize H2, physical module loading, production-router
mutation, firmware/bootloader changes or a security waiver.

| Document | Status | Purpose |
|---|---|---|
| [`publication-audit.md`](publication-audit.md) | PASS | All-history publication audit and disposition |
| [`provenance.md`](provenance.md) | PASS | Source, license and external-component provenance |
| [`repository-status.md`](repository-status.md) | pending | Official remote, branches, commit mapping, publication state |
| [`recovery-readiness.md`](recovery-readiness.md) | pending | Public-safe recovery package checklist and residual risk |
| [`recovery-mechanisms.md`](recovery-mechanisms.md) | pending | Vendor recovery mechanisms, including TFTP support |
| [`candidate.md`](candidate.md) | pending | Exact H2 candidate manifest and reproduction |
| [`h2-security-scope.md`](h2-security-scope.md) | pending | Insertion-only impact and residual assessment |
| [`h2-runbook.md`](h2-runbook.md) | pending | Bounded H2 procedure; stops at the authorization gate |
| [`frr-runtime.md`](frr-runtime.md) | pending | FRR 10.7.1 management runtime and ordinary static route |
| [`sid-anchor.md`](sid-anchor.md) | pending | SID route-anchor compatibility matrix |
| [`frr-sid-programming.md`](frr-sid-programming.md) | pending | FRR SID programming and dataplane evidence |
| [`firewall-gaps.md`](firewall-gaps.md) | pending | Restricted-firewall gap execution and EdgeOS expressibility |
| [`strategy-b-disposition.md`](strategy-b-disposition.md) | pending | Strategy B disposition record |
| [`results.md`](results.md) | pending | SR-IV decision gate and remaining blockers |

Production baselines and recovery artifacts are kept outside Git. Only sanitized
summaries and procedure templates may appear here.

Specification: [`../../spec/sr-iv/requirements.md`](../../spec/sr-iv/requirements.md),
[`design.md`](../../spec/sr-iv/design.md), [`tasks.md`](../../spec/sr-iv/tasks.md).
Architecture decision: [`../architecture/ADR-0006-single-device-deployment-strategy.md`](../architecture/ADR-0006-single-device-deployment-strategy.md).
