# Phase H3 records

Status: **EXECUTED — H3 PASS for the isolated physical experiment.** The exact H2-qualified
module was inserted once into the production ER-X, H3-A to H3-E passed with actual packet
forwarding, the experiment was torn down and the module was removed normally. Production
invariants were preserved. This is **not** production readiness: the stock-core validator
residual remains unwaived, hardware offload/performance/security were not qualified, and H4
was not started.

H3 was the isolated physical MT7621 forwarding qualification. The four-namespace, veth-only
harness was rehearsed on Malta and then executed on the ER-X with the exact EdgeOS `ip`
binary. All experimental interfaces, routes, SIDs and namespaces were confined to the
dedicated test namespaces; no production route, RPDB, firewall, BGP, VXLAN or sysctl was
changed.

Draft PR: <https://github.com/downwithbgp/edgeos-srv6/pull/1>

| Document | Status | Purpose |
|---|---|---|
| [`edgeos-compatibility.md`](edgeos-compatibility.md) | **PASS (physical + off-device)** | Exact EdgeOS `ip` binary, iproute2 grammar, utility and module-dependency record |
| [`rehearsal.md`](rehearsal.md) | **PASS (off-device)** | Malta rehearsal execution, hashes, per-checkpoint results and limitations |
| [`physical-results.md`](physical-results.md) | **PASS** | Actual physical execution, packet evidence, invariants, teardown and removal |
| [`runbook.md`](runbook.md) | **EXECUTED** | Physical P0/P1, checkpoint, monitoring, abort, removal and evidence runbook |
| [`results.md`](results.md) | **PASS (isolated)** | Per-checkpoint statuses and the reached decision gate |

Specification: [`../../spec/h3/requirements.md`](../../spec/h3/requirements.md),
[`design.md`](../../spec/h3/design.md), [`tasks.md`](../../spec/h3/tasks.md).

Harness: [`../../test/h3/h3-forwarding.sh`](../../test/h3/h3-forwarding.sh),
[`../../test/h3/abort-drill.sh`](../../test/h3/abort-drill.sh),
[`../../test/h3/preserve-drill.sh`](../../test/h3/preserve-drill.sh),
[`../../scripts/h3/run-physical.sh`](../../scripts/h3/run-physical.sh),
[`../../scripts/h3/run-malta-h3.sh`](../../scripts/h3/run-malta-h3.sh),
[`../../scripts/h3/build-tools.sh`](../../scripts/h3/build-tools.sh).

Invariant tooling: [`../../scripts/h3/capture-invariants.sh`](../../scripts/h3/capture-invariants.sh),
[`../../scripts/h3/compare-invariants.py`](../../scripts/h3/compare-invariants.py).

Manifests: [`../../manifests/h3/candidate.json`](../../manifests/h3/candidate.json),
[`../../manifests/h3/gates.json`](../../manifests/h3/gates.json),
[`../../manifests/h3/physical.json`](../../manifests/h3/physical.json).

The Malta rehearsal is evidence about the harness and the 4.14.54 reference. The physical
run is the H3 qualification for the isolated experiment; it is not a production-readiness
or security-waiver claim.
