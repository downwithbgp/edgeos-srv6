# Phase H4 records

Status: **PREPARED — OFF-DEVICE ONLY. REHEARSAL BLOCKED. PHYSICAL EXECUTION NOT
AUTHORIZED. THE H4 AUTHORIZATION GATE IS NOT REQUESTED.**

H4 is the physical ER-X to modern Linux SRv6 interoperability experiment. This phase
record contains the transport and topology decision, the security-boundary design, the
authorization runbook and the off-device rehearsal result. No physical interface, route,
firewall, sysctl or module mutation was performed.

The exact candidate is unchanged at SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`. The exact artifact
was probed on a `-UBNT` Malta kernel and rejected by the loader with `relocation overflow`;
the H3-qualified Malta reference module was used for the rehearsal, and loading is never
forced. The physical run, if ever authorized, must use the exact artifact.

The rehearsal is **BLOCKED** at the external-ingress End.DT6/inner dataplane and the
authorized-SID positive controls. The full run is 37 pass / 27 fail. The boundary negatives and underlay checks pass. The gap is in the
H4 harness topology adaptation, not a changed candidate. Do not request physical
authorization until the rehearsal passes and is re-reviewed.

| Document | Status | Purpose |
|---|---|---|
| [`topology.md`](topology.md) | **PREPARED** | Transport selection, discovered environment, topology, addressing, route/SID plan |
| [`security-boundary.md`](security-boundary.md) | **PREPARED** | Threat model, exact boundary rules, containment, production-firewall and residual authorization |
| [`rehearsal.md`](rehearsal.md) | **BLOCKED** | Exact-artifact probe, fallback, harness, executed results and blocked dataplane |
| [`runbook.md`](runbook.md) | **PREPARED — NOT EXECUTABLE** | Authorization checklist, exact intended mutations, monitoring, abort, recovery and teardown |
| [`results.md`](results.md) | **PREPARED — GATE NOT REACHED** | Preparation status, rehearsal block, no physical execution |

Specification: [`../../spec/h4/requirements.md`](../../spec/h4/requirements.md),
[`design.md`](../../spec/h4/design.md), [`tasks.md`](../../spec/h4/tasks.md).

Harness: [`../../test/h4/h4-legacy.sh`](../../test/h4/h4-legacy.sh),
[`../../test/h4/h4-init`](../../test/h4/h4-init),
[`../../scripts/h4/run-rehearsal.py`](../../scripts/h4/run-rehearsal.py).

Manifests: [`../../manifests/h4/candidate.json`](../../manifests/h4/candidate.json),
[`gates.json`](../../manifests/h4/gates.json),
[`rehearsal.json`](../../manifests/h4/rehearsal.json).

This is not production readiness and not a security waiver. The stock-core validator
residual remains unwaived.
