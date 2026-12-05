# H3 results and decision gate

Status: **PASS — isolated physical experiment.** The exact H2-qualified module was inserted
once into the production ER-X; H3-A to H3-E passed with actual packet forwarding, the
experiment was torn down and the module was removed normally, and production invariants were
preserved. The H3 decision gate is **REACHED**. This is not production readiness: the
stock-core validator residual remains unwaived, hardware offload/performance/security were
not qualified, and H4 was not started.

Draft PR: <https://github.com/downwithbgp/edgeos-srv6/pull/1>

## Per-checkpoint status

| Checkpoint | Malta rehearsal | Physical execution |
|---|---|---|
| P0 pre-insertion gate | documented only | **PASS** |
| P1 post-insertion gate | documented only | **PASS** |
| H3-A baseline namespace forwarding | **PASS** | **PASS** 9/0 |
| H3-B single-segment forwarding | **PASS** | **PASS** 23/0 |
| H3-C multi-segment End/End.X/TCP | **PASS** | **PASS** 38/0 |
| H3-D service isolation and recovery | **PASS** | **PASS** 43/0 |
| H3-E MTU and error handling | **PASS** | **PASS** 19/0 |
| Normal teardown | **PASS** | **PASS** |
| One normal removal | **PASS** | **PASS** |
| Abort drill / failure handling | **PASS** | **NOT EXERCISED** (rehearsal only) |
| Preserve-mode drill (controlled trigger) | **PASS** | **NOT EXERCISED** (rehearsal only) |
| H3 decision gate | — | **PASS (isolated experiment)** |

The physical harness reported `H3_OVERALL_RESULT pass=151 fail=0 skip=0`. Every checkpoint
and the post-removal snapshot compared **INVARIANTS PASS** against the P0 baseline; the
independent observer recorded **zero DOWN intervals**; no severe kernel diagnostic was
observed.

## Preflight status

| Preflight item | Status |
|---|---|
| Preserve-mode drill (Malta) | **PASS** |
| Candidate identity manifest and local/router artifact | **PASS** — SHA-256, 19,452 bytes and vermagic match |
| `make check`, harness audit and invariant-tooling self-test | **PASS** |
| Fresh read-only production baseline | **PASS** — pre/pre-repeat comparison |
| Kernel capabilities and module dependencies, including `veth` | **PASS** — veth already loaded; no additional kernel module |
| Concurrency, resource, storage and name checks | **PASS** |
| Owner authorization gate | **PASS** |

## What is established

- Actual physical MT7621 SRv6 forwarding on the production ER-X, not merely a module load or
  route installation.
- H3-B: outer SRH, inner source/destination preservation, End.DT6 decapsulation and actual
  UDP delivery.
- H3-C: End and End.X multi-segment forwarding with DA/SL transitions and bidirectional TCP.
- H3-D: independent-table isolation, empty-table non-fallback, unreachable handling, route
  withdrawal/recovery and source-dependent routing.
- H3-E: encapsulation overhead, IPv6 Packet Too Big and ICMPv6 unreachable handling.
- One normal insertion and one normal removal; teardown left no namespaces, interfaces, SIDs,
  SRv6 routes, persistent module or autoload configuration.
- Production configuration, routes, RPDB, firewall, BGP (2/1) and both VXLAN interfaces were
  preserved; the observer stayed up throughout.

## What is not established

- Production readiness or a security waiver. The stock-core validator residual remains
  **unwaived**.
- Hardware acceleration/offload, throughput, packet-rate or performance qualification.
- General SRv6 standards compliance.
- FRR activation or production firewall enforcement.
- Recovery rehearsal; the offline package was verified and available but recovery was not
  rehearsed.
- H4, external interoperability, performance testing or production deployment.

## Decision

**H3 PASS for the isolated, temporary experiment.** The decision gate is reached and the
work stops there. No H4, performance, production-readiness or security-waiver claim follows
from this result.

Evidence: [`physical-results.md`](physical-results.md),
[`../../manifests/h3/physical.json`](../../manifests/h3/physical.json),
[`../../manifests/h3/evidence/physical-h3.log`](../../manifests/h3/evidence/physical-h3.log),
[`../../manifests/h3/evidence/physical-packets/`](../../manifests/h3/evidence/physical-packets/),
[`../../manifests/h3/evidence/physical-observer.log`](../../manifests/h3/evidence/physical-observer.log),
[`../../manifests/h3/evidence/physical-environment.txt`](../../manifests/h3/evidence/physical-environment.txt),
[`rehearsal.md`](rehearsal.md),
[`../../manifests/h3/evidence/malta-h3.log`](../../manifests/h3/evidence/malta-h3.log).
