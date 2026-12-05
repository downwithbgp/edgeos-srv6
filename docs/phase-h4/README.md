# Phase H4 records

Status: **PHYSICAL EXECUTED — H4 DECISION FAIL.** The H4-A mandatory bidirectional
underlay ICMPv6 assertion was not satisfied because the EdgeOS `ping6` rejected the
harness `-W` option; H4-B through H4-G passed with bidirectional SRv6 traffic on the
physical MT7621 hardware; teardown and production invariants passed; `MemAvailable` fell
below the H3 96 MB starting floor. No H5, merge, tag, release, persistent installation or
production deployment.

H4 is the physical ER-X to modern Linux SRv6 interoperability experiment. The committed
runbook and authorization package were executed with the exact candidate, one ordinary
`insmod`, one normal `rmmod`, the qualified fail-closed teardown and the production
invariant comparison. The full result is [`results.md`](results.md).

The exact candidate is unchanged at SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`. The exact artifact was
probed on a `-UBNT` Malta kernel and rejected by the loader with `relocation overflow`; the
H3-qualified Malta reference module carried the off-device rehearsal, and loading was
never forced. The physical run used the exact candidate.

The H4-R1 root cause is a harness policy-placement defect, not an SRv6 implementation
defect: the kernel's seg6 `ENCAP` lwtunnel performs an input redirect (`seg6_input()`)
before netfilter `FORWARD`, so the inner service-egress policy must live in mangle
`PREROUTING`; the post-decap inner chain must be anchored on the real ingress
(`eth0`/`h4j0u`), not the `h4a0` anchor. The corrected harness passes two clean R2
macvlan/VXLAN full rehearsals at **131 pass / 0 fail / 4 classified observations** each,
plus **12 repeated H4-F checkpoints at 184 pass / 0 fail (180 H4-F records plus 4 teardown
records)**. The original intermediate flake (90/2/4) remains preserved and is reproduced
with a deliberately delayed receiver start; the readiness/output residual is resolved.
Details: [`root-cause.md`](root-cause.md) and [`rehearsal.md`](rehearsal.md).

| Document | Status | Purpose |
|---|---|---|
| [`topology.md`](topology.md) | **EXECUTED** | Transport selection, discovered environment, topology, addressing, route/SID plan |
| [`security-boundary.md`](security-boundary.md) | **EXERCISED** | Threat model, exact boundary rules, containment, production-firewall and residual authorization |
| [`transport-reassessment.md`](transport-reassessment.md) | **EXECUTED** | Read-only reassessment of the existing isolated lab VXLAN and containment |
| [`root-cause.md`](root-cause.md) | **EVIDENCE** | Minimal reproduction, packet-disposition trace, exact defect, corrected policy and candidate integrity |
| [`authorization-package.md`](authorization-package.md) | **AUTHORIZED — EXECUTED** | Single authorization request: identity, transport, every mutation, exact rules/insertion points, ER-X globals, Jayne unchanged status, cleanup order, limitations and required confirmations |
| [`rehearsal.md`](rehearsal.md) | **PASS — OFF-DEVICE (R2 qualified)** | Exact-artifact probe, fallback, harness, two R2 runs, 12 repeated H4-F checkpoints, observations and repeatability |
| [`runbook.md`](runbook.md) | **EXECUTED — H4 FAIL at H4-A** | Authorization checklist, exact intended mutations, monitoring, abort, recovery and teardown; executed under the owner authorization |
| [`results.md`](results.md) | **FAIL — PHYSICAL EXECUTION** | Physical results, resource/diagnostic record, gate status and decision |

Specification: [`../../spec/h4/requirements.md`](../../spec/h4/requirements.md),
[`design.md`](../../spec/h4/design.md), [`tasks.md`](../../spec/h4/tasks.md).

Harness: [`../../test/h4/h4-legacy.sh`](../../test/h4/h4-legacy.sh),
[`../../test/h4/h4-init`](../../test/h4/h4-init),
[`../../scripts/h4/run-rehearsal.py`](../../scripts/h4/run-rehearsal.py),
[`../../scripts/h4/run-minimal.py`](../../scripts/h4/run-minimal.py).

Manifests: [`../../manifests/h4/candidate.json`](../../manifests/h4/candidate.json),
[`gates.json`](../../manifests/h4/gates.json),
[`rehearsal.json`](../../manifests/h4/rehearsal.json),
[`physical.json`](../../manifests/h4/physical.json),
[`mutations.json`](../../manifests/h4/mutations.json).

The physical run is **FAIL** at H4-A: the ER-X→Jayne underlay check's `ping6 -W` form was
rejected by the EdgeOS userland, so the mandatory bidirectional ICMPv6 assertion was not
satisfied; the reverse direction and H4-B through H4-G passed. `MemAvailable` also fell
below the 96 MB starting floor. Four H4-G observations are classified separately and none
is counted as a security PASS. The stock-core validator residual remains unwaived.
This is not production readiness; no H5, merge, tag, release or production deployment.
