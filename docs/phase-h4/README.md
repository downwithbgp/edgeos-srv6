# Phase H4 records

Status: **OFF-DEVICE REHEARSAL PASS. PHYSICAL EXECUTION NOT AUTHORIZED. THE OWNER GATE IS
PREPARED — AWAITING OWNER.**

H4 is the physical ER-X to modern Linux SRv6 interoperability experiment. This phase
record contains the transport and topology decision, the security-boundary design, the
authorization runbook, the minimal external-ingress reproduction and the off-device
rehearsal result. No physical interface, route, firewall, sysctl or module mutation was
performed.

The exact candidate is unchanged at SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`. The exact artifact
was probed on a `-UBNT` Malta kernel and rejected by the loader with `relocation overflow`;
the H3-qualified Malta reference module was used for the rehearsal, and loading is never
forced. The physical run, if ever authorized, must use the exact artifact.

The H4-R1 root cause is a harness policy-placement defect, not an SRv6 implementation
defect: the kernel's seg6 `ENCAP` lwtunnel performs an input redirect (`seg6_input()`)
before netfilter `FORWARD`, so the inner service-egress policy must live in mangle
`PREROUTING`; the post-decap inner chain must be anchored on the real ingress
(`eth0`/`h4j0u`), not the `h4a0` anchor. The corrected harness passes two clean R2 macvlan/VXLAN full rehearsals at **131 pass / 0 fail / 4 classified observations** each,
plus **12 repeated H4-F checkpoints at 184 pass / 0 fail (180 H4-F records plus 4 teardown records)**. The original intermediate flake
(90/2/4) remains preserved and is reproduced with a deliberately delayed receiver start;
the readiness/output residual is resolved. Details:
[`root-cause.md`](root-cause.md) and [`rehearsal.md`](rehearsal.md).

| Document | Status | Purpose |
|---|---|---|
| [`topology.md`](topology.md) | **PREPARED** | Transport selection, discovered environment, topology, addressing, route/SID plan |
| [`security-boundary.md`](security-boundary.md) | **PREPARED** | Threat model, exact boundary rules, containment, production-firewall and residual authorization |
| [`transport-reassessment.md`](transport-reassessment.md) | **PREPARED** | Read-only reassessment of the existing isolated lab VXLAN and containment |
| [`root-cause.md`](root-cause.md) | **EVIDENCE** | Minimal reproduction, packet-disposition trace, exact defect, corrected policy and candidate integrity |
| [`authorization-package.md`](authorization-package.md) | **PREPARED — AWAITING OWNER** | Single authorization request: identity, transport, every mutation, exact rules/insertion points, ER-X globals, Jayne unchanged status, cleanup order, limitations and required confirmations |
| [`rehearsal.md`](rehearsal.md) | **PASS — OFF-DEVICE (R2 qualified)** | Exact-artifact probe, fallback, harness, two R2 runs, 12 repeated H4-F checkpoints, observations and repeatability |
| [`runbook.md`](runbook.md) | **PREPARED — EXECUTABLE** | Authorization checklist, exact intended mutations, monitoring, abort, recovery and teardown; physical execution awaiting authorization |
| [`results.md`](results.md) | **PASS — AWAITING OWNER** | Preparation status, two clean rehearsal runs, gate status and next steps |

Specification: [`../../spec/h4/requirements.md`](../../spec/h4/requirements.md),
[`design.md`](../../spec/h4/design.md), [`tasks.md`](../../spec/h4/tasks.md).

Harness: [`../../test/h4/h4-legacy.sh`](../../test/h4/h4-legacy.sh),
[`../../test/h4/h4-init`](../../test/h4/h4-init),
[`../../scripts/h4/run-rehearsal.py`](../../scripts/h4/run-rehearsal.py),
[`../../scripts/h4/run-minimal.py`](../../scripts/h4/run-minimal.py).

Manifests: [`../../manifests/h4/candidate.json`](../../manifests/h4/candidate.json),
[`gates.json`](../../manifests/h4/gates.json),
[`rehearsal.json`](../../manifests/h4/rehearsal.json).

This is not production readiness and not a security waiver. The stock-core validator
residual remains unwaived.
