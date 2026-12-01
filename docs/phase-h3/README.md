# Phase H3 records

Status: **PREPARED — OFF-DEVICE ONLY.** H3 physical execution is **NOT AUTHORIZED** and
**NOT EXECUTED**. The H3 decision gate is **NOT REACHED**. The stock-core validator
residual remains unwaived.

H3 is the isolated physical MT7621 forwarding qualification. Off-device work adapts the
qualified Malta forwarding assertions into a four-namespace, veth-only harness, rehearses
the exact command sequence in the Malta 4.14.54 reference with the exact EdgeOS `ip` binary,
and prepares the physical runbook, invariant tooling and per-checkpoint manifests. No
physical module insertion, route, namespace, packet or production mutation is performed by
this phase.

Draft PR: <https://github.com/downwithbgp/edgeos-srv6/pull/1>

| Document | Status | Purpose |
|---|---|---|
| [`edgeos-compatibility.md`](edgeos-compatibility.md) | **PASS (off-device)** | Exact EdgeOS `ip` binary, iproute2 grammar, utility and module-dependency record |
| [`rehearsal.md`](rehearsal.md) | **PASS (off-device)** | Malta rehearsal execution, hashes, per-checkpoint results and limitations |
| [`runbook.md`](runbook.md) | **PREPARED — NOT AUTHORIZED** | Physical P0/P1, checkpoint, monitoring, abort, removal and evidence runbook |
| [`results.md`](results.md) | **NOT EXECUTED** | Physical per-checkpoint statuses and the unreached decision gate |

Specification: [`../../spec/h3/requirements.md`](../../spec/h3/requirements.md),
[`design.md`](../../spec/h3/design.md), [`tasks.md`](../../spec/h3/tasks.md).

Harness: [`../../test/h3/h3-forwarding.sh`](../../test/h3/h3-forwarding.sh),
[`../../test/h3/abort-drill.sh`](../../test/h3/abort-drill.sh),
[`../../scripts/h3/run-malta-h3.sh`](../../scripts/h3/run-malta-h3.sh),
[`../../scripts/h3/build-tools.sh`](../../scripts/h3/build-tools.sh).

Manifests: [`../../manifests/h3/candidate.json`](../../manifests/h3/candidate.json),
[`../../manifests/h3/gates.json`](../../manifests/h3/gates.json).

The Malta rehearsal PASS is evidence about the harness and the 4.14.54 reference. It is not
MT7621 hardware qualification. Physical PASS requires actual forwarding, successful
discriminating isolation tests, normal teardown and preserved production invariants.
