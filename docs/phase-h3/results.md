# H3 results and decision gate

Status: **NOT EXECUTED — NOT AUTHORIZED.** Physical H3 has not been performed. The H3
decision gate is **NOT REACHED**. The Malta rehearsal is **PASS** for the harness and the
4.14.54 reference only. No production route, RPDB, firewall, BGP, VXLAN, interface,
namespace, sysctl or module state was changed by this phase.

Draft PR: <https://github.com/downwithbgp/edgeos-srv6/pull/1>

## Per-checkpoint status

| Checkpoint | Malta rehearsal | Physical execution |
|---|---|---|
| P0 pre-insertion gate | documented only | **NOT TESTED** |
| P1 post-insertion gate | documented only | **NOT TESTED** |
| H3-A baseline namespace forwarding | **PASS** | **NOT TESTED** |
| H3-B single-segment forwarding | **PASS** | **NOT TESTED** |
| H3-C multi-segment End/End.X/TCP | **PASS** | **NOT TESTED** |
| H3-D service isolation and recovery | **PASS** | **NOT TESTED** |
| H3-E MTU and error handling | **PASS** | **NOT TESTED** |
| Normal teardown | **PASS** | **NOT TESTED** |
| One normal removal | **PASS** | **NOT TESTED** |
| Abort drill / failure handling | **PASS** | **NOT TESTED** |
| H3 decision gate | — | **NOT REACHED** |

## What is established

- The four-namespace, veth-only harness exists and is resource-bounded.
- The exact EdgeOS 3.0.1 `ip` binary (`ss171113`) accepts the primary veth grammar and every
  SRv6/End/End.X/End.DT6/netns command used by the harness.
- The harness passes H3-A to H3-E in the Malta 4.14.54 reference: 146 assertions, 0
  failures, 6 reference-guest storage-check skips.
- The abort drill stops at the injected checkpoint, tears down the experimental namespaces,
  leaves the module loaded at refcount 0 and reports the abort.
- One normal removal in the reference guest leaves the module absent by `/proc/modules`.
- The physical runbook, P0/P1 gates, invariant capture/comparison, monitoring thresholds,
  abort policy, removal and evidence workflow are prepared.

## What is not established

- No physical MT7621 forwarding, no physical insertion, no physical teardown, no physical
  removal.
- No production invariant comparison from a physical run.
- No hardware acceleration, offload, performance or general SRv6 standards compliance.
- No production security readiness and no security waiver. The stock-core validator
  residual remains unwaived.
- No H4, external interoperability, performance testing or production deployment.

## Decision

A Malta rehearsal PASS is not an H3 PASS. H3 PASS requires actual physical packet
forwarding, successful discriminating isolation tests, normal teardown and preservation of
production invariants. The decision remains **prepared, awaiting separate explicit owner
authorization**; the H3 decision gate has not been reached.

Evidence: [`rehearsal.md`](rehearsal.md),
[`../../manifests/h3/evidence/malta-h3.log`](../../manifests/h3/evidence/malta-h3.log),
[`../../manifests/h3/evidence/abort-drill.log`](../../manifests/h3/evidence/abort-drill.log),
[`../../manifests/h3/gates.json`](../../manifests/h3/gates.json).
