# H4-R3 — renewed physical run record: H4 PASS

Status: **H4 PASS — one complete compliant physical execution.** The renewed authorized
run on execution commit `b99faaf68ca76f1da79c6bba9cf8e9dd1ab6605a` (published HEAD
`6d0fb35ec9896bfa3b117436c782a624c68526cf`) completed H4-A through H4-G, every mandatory
assertion passed, the resource gates and production invariants passed, and the corrected
automated teardown succeeded in the same execution.

Machine-readable record:
[`../../manifests/h4-r3/physical-run-r4.json`](../../manifests/h4-r3/physical-run-r4.json).
Raw private evidence:
`~/edgeos-srv6-private/h4/run-r4/` (summary, log and ER-X evidence tar; hashes in the
manifest).

## 1. Execution identity

| Item | Value |
|---|---|
| Published HEAD | `6d0fb35ec9896bfa3b117436c782a624c68526cf` |
| Qualified execution commit | `b99faaf68ca76f1da79c6bba9cf8e9dd1ab6605a` |
| Candidate | SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes |
| Harness | `test/h4/h4-legacy.sh`, SHA-256 `fc2ac3c3…`; staged at `/tmp/h4/h4-legacy.sh` |
| Ping wrapper | `test/h4/h4-ping6`, SHA-256 `e0ad5c08…` |
| Transport | Existing isolated lab VXLAN VNI 900; macvlan private attach |
| Mutation manifest | Unchanged: [`../../manifests/h4/mutations.json`](../../manifests/h4/mutations.json) |
| Resource policy | Unchanged owner-approved 80/72/64/48 MiB experimental guardrails |
| Firewall policy | Unchanged exact H4_BOUNDARY/H4_INNER ownership and ordering |

## 2. Prerequisites

- One complete clean off-device A–G rehearsal on the corrected tree passed:
  **165 PASS / 0 FAIL / 38 classified**, rc=0, with all checkpoints A–G and teardown PASS.
- Read-only preflight PASS: module absent, no experiment namespaces (ER-X or local),
  `/tmp/h4` clean, target utilities hash-verified, `MemAvailable` 115,028 kB, no OOM or
  allocation-failure diagnostics.
- Owner confirmations for presence, maintenance window, independent observer, recovery,
  single-peer overlay and the frozen scope were recorded before execution.

## 3. Mandatory checkpoint results

| Checkpoint | Result |
|---|---|
| H4-A | **21 PASS / 0 FAIL** |
| H4-B | **11 PASS / 0 FAIL** |
| H4-C | **11 PASS / 0 FAIL** |
| H4-D | **9 PASS / 0 FAIL** |
| H4-E | **31 PASS / 0 FAIL** |
| H4-F | **19 PASS / 0 FAIL** |
| H4-G | **34 PASS / 0 FAIL**, plus 3 `OBSERVED` and 1 `NOT_QUALIFIED` (the preserved boundary observations) |
| **Checkpoint subtotal** | **136 PASS / 0 FAIL** |

The four G classified records remain observations, not security PASS. The stock-core
residual remains unwaived for production deployment.

## 4. Lifecycle and classified records

The corrected controller recorded **40 lifecycle PASS / 0 FAIL**: resource and headroom
gates, staging verification, ER-X pre/post invariant capture and comparison, guest
cleanup, module drainage, normal module removal, guest residual verification, host
teardown, production-invariant comparisons, staging removal after verified teardown, and
the final residual-state record.

The complete result is **176 PASS / 0 FAIL / 6 classified** (182 records):

- 3 `OBSERVED` G boundary outcomes;
- 1 `NOT_QUALIFIED` G Hop-by-Hop outcome;
- 2 `WARN` records for a post-teardown direct-reclaim stall of +18. The post-teardown
  resource gate itself passed; warnings are recorded, not converted into gate failures.

## 5. Resources and staging

- Starting gate: `MemAvailable` 115,072 kB; rootfs 126,800 kB; `/tmp` 126,412 kB;
  load 1.45.
- Pre-staging headroom: PASS at 114,976 kB against the 81,920 kB requirement.
- Staging: **5,240 kB allocated** (`du -sk /tmp/h4`); Shmem moved 5,080 → 10,316 kB,
  a **5,236 kB** delta. The allocated size and the total Shmem change are reported
  separately; the old 5 kB parser artifact did not recur.
- Pre-mutation gate: PASS at 109,724 kB.
- Pre-insertion headroom: PASS at 109,676 kB against the 73,728 kB requirement, with the
  measured 5,240 kB staging.
- Runtime `MemAvailable`: **101,716–107,572 kB**, always above the 64 MiB warning and
  48 MiB hard floor. No OOM kills or new allocation-failure diagnostics.
- Post-teardown gate: PASS at 113,592 kB.

## 6. Teardown and post-run state

1. Guest cleanup returned `H4_LEGACY_CLEANUP PASS`.
2. Module references drained to **0**.
3. One normal `rmmod srv6_core` succeeded; removal was not forced.
4. Independent guest residual verification passed: harness present before removal, module
   absent, namespaces absent, experiment routes absent.
5. ER-X pre/post invariants: **INVARIANTS PASS**.
6. Host teardown passed: exact SID/service routes, settings, interfaces, saved boundary
   set, protective boundary and namespaces.
7. `/tmp/h4` was removed only after the guest and host teardown and residual verification.
8. Post-teardown residual verification passed.

Independent post-run verification:

- `srv6_core` absent;
- `/tmp/h4` absent;
- no `h4*` experiment namespaces;
- no experiment routes;
- forwarding restored to 1;
- kernel taint unchanged at 4097.

## 7. Independent production monitoring

The independent observer log was active throughout the execution window and recorded
**0 router or internet outages**. It added 119 up samples during the window (13,176 up
samples in total, 13,188 log samples at the final check).

## 8. Verdict and preservation

**H4 PASS.** One complete compliant physical execution satisfied every mandatory
checkpoint assertion, the resource gates, the production invariants and the automated
teardown. The previous failed execution records are unchanged and are not reclassified:

- the original physical H4 FAIL [`../../manifests/h4/physical.json`](../../manifests/h4/physical.json);
- the authorized R3 run [`../../manifests/h4-r3/physical-run.json`](../../manifests/h4-r3/physical-run.json),
  which remains not a compliant pass;
- the lifecycle correction record
  [`../../manifests/h4-r3/lifecycle-correction.json`](../../manifests/h4-r3/lifecycle-correction.json).

No automatic retry was used. No H5 execution, kernel change, transport redesign,
resource-policy revision, persistent installation, production deployment, security waiver,
merge, tag or release is part of this result. The H4 decision gate is reached and the
qualification stops here.
