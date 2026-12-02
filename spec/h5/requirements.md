# H5 requirements — physical performance characterization on MT7621

Status: **OFF-DEVICE DESIGN AND HARNESS PREPARATION.** No physical H5 execution is
authorized until the consolidated campaign confirmation is recorded.

Baseline: published H4 PASS HEAD
`91452a76fe1d6201bc7d88b9455417bc40d8097c`. The exact H4-qualified candidate
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` (19,452 bytes) is
frozen. All prior successful and unsuccessful execution records are preserved.

## 1. Scope

Characterize the SRv6 implementation on the physical MT7621 ER-X using Jayne, the
existing isolated macvlan/VXLAN transport and the corrected H4 controller. No new
hardware, kernel implementation change, transport redesign, resource-policy revision or
production mutation is authorized.

## 2. Requirements

### R1 — Frozen implementation and records

- Retain the exact candidate, size and existing macvlan/VXLAN VNI 900 transport.
- Do not modify the kernel implementation during baseline characterization.
- Preserve H2, H3, the original physical H4 FAIL, the previous R3 run and the H4 PASS
  records unchanged.
- Record any candidate optimization as a separate finding; a changed physical kernel
  candidate requires separate qualification and authorization.

### R2 — Bounded autonomous authority

- The owner grants standing authority for read-only production discovery, off-device
  development, harness corrections, experiment-owned temporary state, normal module
  insertion/removal, bounded physical functional/performance experiments, controlled
  traffic, understood harness retries and automatic safe teardown.
- One consolidated confirmation covers the maintenance window, recovery readiness and
  independent monitoring. No separate permission is requested for individual commands,
  checkpoints, benchmark cases or ordinary harness corrections.
- Use an exclusive physical qualification lock shared with other ER-X engineering
  activities. No concurrent physical EVPN, VXLAN, SADR, FRR or other SRv6 experiment.

### R3 — Campaign limits and retries

- Define campaign duration, traffic limits, restoration deadline and watchdog behaviour
  before execution. The campaign is bounded by the agreed maintenance deadline, not by a
  fixed physical-attempt count.
- Permit an initial physical attempt and time-bounded retries within the approved
  maintenance window. Track physical setup cycles, module insertion cycles and actual
  performance-exposure seconds separately.
- A retry is permitted only when the previous failure is understood and classified as a
  harness or measurement defect, complete restoration is independently verified, the
  corrective change passed applicable off-device regression, the candidate and mutation
  scope are unchanged, and sufficient time remains for execution and guaranteed
  restoration.
- No automatic retry after kernel faults, unexplained forwarding defects, production
  connectivity degradation, unsafe cleanup or a watchdog-triggered emergency. Never
  repeatedly execute an unchanged failing configuration.
- Stop at the approved deadline or when the restoration reserve is reached.

### R4 — Benchmark architecture

- Reuse Jayne, the physical ER-X and the qualified isolated macvlan/VXLAN transport.
- Generate traffic externally where possible. Distinguish router-local namespace
  measurements, external forwarding measurements, VXLAN transport overhead, SRv6
  processing overhead, traffic-generator limitations and hardware-offload effects.
- Do not present a VXLAN-constrained measurement as absolute native SRv6 forwarding
  capacity. If a plain non-VXLAN transport is unavailable, report the limitation.

### R5 — Methodology

Implement reproducible tests for native IPv6 forwarding, VXLAN forwarding, SRv6
encapsulation, End, End.X, End.DT6, multi-segment forwarding and SRv6 over VXLAN. Keep the
native baseline in dedicated experiment namespaces and prefixes, independent of the
optional SRv6 service addresses and SID state. Verify bidirectional ICMPv6, UDP and TCP
delivery before any performance traffic; a route lookup alone is not proof of connectivity.
Characterize unidirectional and bidirectional traffic where feasible. Test small,
intermediate and maximum supported packet sizes. Distinguish application payload, IPv6
packet, Ethernet frame and wire-rate accounting. Test UDP for controlled offered load and
TCP for application-level throughput. Begin at low offered load, increase incrementally,
and use bounded measurement intervals and recovery periods. Establish warm-up, duration,
repetition count and acceptance criteria before collecting.

### R6 — Measurements

Collect, where supported: Mbit/s, offered/received PPS, loss, median/p95/p99 latency,
jitter, per-core CPU, softirq, interrupt and network-device counters, interface/queue
drops, MemAvailable, direct reclaim/allocation stalls, Slab/SUnreclaim, socket memory,
module references and thermal measurements. Avoid excessive monitoring overhead. Stream
evidence to Jayne. Distinguish unavailable measurements from zero-valued measurements.

### R7 — Hardware offload

Determine the current HWNAT configuration and diagnostic interfaces by read-only
discovery. Establish whether ordinary forwarding is accelerated while experimental SRv6
traffic uses software forwarding. Use isolated reference traffic to assess coexistence.
Do not assume acceleration from module presence or throughput. Do not disable or
reconfigure production HWNAT, reload its module or alter global offload configuration
without separate authorization. If isolating software and hardware forwarding requires a
prohibited global mutation, classify the comparison as `NOT_TESTED`.

### R8 — Safety envelope

Retain the qualified H4 memory policy: starting 80 MiB, pre-insertion 72 MiB, runtime
warning 64 MiB, runtime hard abort 48 MiB, plus the existing storage and kernel-diagnostic
requirements. Define separate functional-idle and controlled-load CPU criteria; high CPU
during benchmarking is a measurement, not automatically a failure. Protect production
responsiveness and recovery. Use a rate-limited generator with an independent
maximum-duration watchdog and reliable stop. Stop increasing load on sustained
unacceptable loss, CPU saturation with production degradation, management
unresponsiveness, queue growth, resource pressure, thermal concern or unexpected kernel
diagnostics. Never deliberately induce OOM, panic, deadlock or uncontrolled resource
exhaustion.

### R9 — Lifecycle

Reuse the corrected H4 controller and its fail-closed lifecycle. Before each attempt verify
artifact identity, production baseline, experiment exclusivity, resource readiness,
absence of residual state and monitoring/recovery readiness. Keep protective boundaries
until experimental forwarding exposure is removed. Retain recovery tooling if cleanup
fails. Never force module removal. Never overwrite or delete unrelated production state.
Verify complete restoration before releasing experiment ownership.

### R10 — Analysis

Produce performance curves rather than a single peak number. Identify maximum sustainable
forwarding rate, loss onset and saturation, CPU cost per forwarded packet, incremental
cost of additional SIDs, ingress/transit/termination differences, VXLAN and MTU effects,
HWNAT coexistence, traffic-generator bottlenecks, measurement uncertainty and
repeatability. Separate demonstrated findings from hypotheses. Do not claim RFC-compliant
benchmarking unless the corresponding methodology is satisfied.

### R11 — Deliverables

Create `spec/h5/`, `docs/phase-h5/`, `test/h5/` and `manifests/h5/`. Include reproducible
tooling, publication-safe raw measurements, machine-readable results, methodology,
plots, limitations and teardown evidence. Preserve private addressing and raw sensitive
captures on Jayne. Commit logically separated changes, run `make check`, the publication
audit and applicable CI, and push without force to draft PR #1.

### R12 — Decision gate

Complete H5 autonomously within the approved campaign. Report exact HEADs, methodology,
measured results, resource observations, bottleneck analysis, HWNAT findings, production
invariants, teardown results and remaining limitations. Stop at the H5 decision gate. No
persistent installation, production SRv6 deployment, firmware change, security waiver,
merge, tag, release or H6 execution is authorized. The stock-core validator residual
remains unwaived.

## 3. Acceptance criteria

- The H5 controller, harness, parser and analysis pass off-device contract/regression
  tests and `make check`.
- The physical campaign runs inside the confirmed maintenance window and campaign limits,
  with the exclusive lock held.
- Every attempted case either completes within its watchdog or aborts safely; no
  production degradation, OOM, kernel fault or unsafe cleanup occurs.
- The corrected automated teardown completes with zero module references, no residual
  experiment state and preserved production invariants.
- Publication-safe measurements, curves, methodology and limitations are committed and
  pushed to draft PR #1; no H6 or production deployment follows.
