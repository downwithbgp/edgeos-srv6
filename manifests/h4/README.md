# H4 manifests

Status: **PHYSICAL EXECUTED — H4 DECISION FAIL.** The exact candidate was loaded once and
removed normally; H4-A failed one mandatory underlay ICMPv6 assertion because the EdgeOS
`ping6` rejected the harness `-W` option; H4-B through H4-G passed; teardown and production
invariants passed; `MemAvailable` fell below the 96 MB starting floor. No H5, merge, tag,
release or production deployment.

Two clean R2 macvlan/VXLAN full rehearsals pass at 131/0/4, and 12 repeated H4-F
checkpoints pass at 184/0 (180 H4-F records plus 4 teardown records). The pre-R2 hardened
runs (98/0/4) remain preserved as history. The original intermediate final-harness attempt remains preserved and
classified as an H4-F negative-receiver/serial flake (90/2/4; the PTB and unreachable
ICMPv6 controls passed; the negative receiver files were empty); it is never counted as a
PASS. The negative-receiver readiness/output residual is resolved: READY is published only
after bind, IDs are unique, lifetime is bounded, exit status is recorded and outcomes are
classified explicitly. A deliberately delayed-start reproduction confirms the old
missing-output mechanism.

| File | Purpose |
|---|---|
| [`candidate.json`](candidate.json) | Exact candidate identity, transport/topology decision, rehearsal status, authorization flags |
| [`gates.json`](gates.json) | Per-gate status; `H4_HARNESS`/`H4_REHEARSAL` are `PASS`; `H4_PHYSICAL`/`H4_DECISION` are `FAIL` |
| [`rehearsal.json`](rehearsal.json) | Build identities, exact-artifact Malta rejection, fallback, two R2-run counts, 12×H4-F stress, delayed-start reproduction, evidence hashes, root cause, observations and next actions |
| [`physical.json`](physical.json) | Publication-safe physical execution record: exact execution HEAD, candidate/harness hashes, owner authorization, one insmod/one rmmod, H4-A..G counts, H4-A invocation failure, memory-floor breach, teardown/invariant PASS, observer and limitations |
| [`evidence/r2-qualify-full-1.log`](evidence/r2-qualify-full-1.log) | First clean R2 macvlan/VXLAN full rehearsal (`H4_REHEARSAL_RESULT pass=131 fail=0 other=4`) |
| [`evidence/r2-qualify-full-2.log`](evidence/r2-qualify-full-2.log) | Second clean R2 full rehearsal from a freshly initialized lab (`pass=131 fail=0 other=4`) |
| [`evidence/r2-sysctl-matrix.log`](evidence/r2-sysctl-matrix.log) | ER-X `seg6_enabled` S0-S3 matrix and forwarding/`tunsrc` matrix with observed values |
| [`evidence/r2-transport-selection.log`](evidence/r2-transport-selection.log) | Scoped-counter transit comparison: IPvlan rejected, macvlan `private` selected |
| [`evidence/r2-drill-abort.log`](evidence/r2-drill-abort.log) | R2 abort drill (`H4_ABORTED checkpoint=H4-B`; verified teardown) |
| [`evidence/r2-drill-preserve.log`](evidence/r2-drill-preserve.log) | R2 preserve-mode drill (`H4_DRILL_EXIT rc=3`; state retained and snapshotted) |
| [`evidence/r2-drill-preserve-state.snapshot.txt`](evidence/r2-drill-preserve-state.snapshot.txt) | Preserved lab state at the preserve-drill stop (namespaces, macvlan, chains, parent VXLAN) |
| [`evidence/r2-drill-*.log`](evidence/) | R2 failure drills: partial setup (before/after boundary), route-removal guest+host, sysctl-restoration guest+host, boundary-set mismatch guest+host, module-drain; boundary retained on every injected failure |
| [`evidence/rehearsal-hardened.log`](evidence/rehearsal-hardened.log) | Pre-R2 first hardened full rehearsal (`H4_REHEARSAL_RESULT pass=98 fail=0 other=4`) |
| [`evidence/rehearsal-hardened-repeat.log`](evidence/rehearsal-hardened-repeat.log) | Pre-R2 second hardened full rehearsal from a freshly initialized lab (`H4_REHEARSAL_RESULT pass=98 fail=0 other=4`) |
| [`evidence/rehearsal-f-stress.log`](evidence/rehearsal-f-stress.log) | 12 repeated hardened H4-F checkpoints (`H4_REHEARSAL_RESULT pass=184 fail=0 other=0`; 180 H4-F records plus 4 teardown records) |
| [`evidence/rehearsal.log`](evidence/rehearsal.log) | Pre-hardening clean full rehearsal (`pass=92 fail=0 other=4`; preserved) |
| [`evidence/rehearsal-repeat.log`](evidence/rehearsal-repeat.log) | Pre-hardening clean full rehearsal (`pass=92 fail=0 other=4`; preserved) |
| [`evidence/rehearsal-flake.log`](evidence/rehearsal-flake.log) | Original classified intermediate H4-F negative-receiver/serial flake (`pass=90 fail=2 other=4`; the ICMPv6 controls passed; not a PASS; preserved unchanged) |
| [`evidence/rehearsal-flake-repro.log`](evidence/rehearsal-flake-repro.log) | Delayed-start mechanism reproduction: empty receiver file at the old poll, `TIMEOUT` about 2.1s later, ICMPv6 controls passing; not a qualification run |
| [`evidence/minimal-t0.log`](evidence/minimal-t0.log) | SR-III-C connected positive control (`T0`, 5/0) |
| [`evidence/minimal-t1.log`](evidence/minimal-t1.log) | Minimal H4 external-ingress reproduction (`T1`, 7/0) |
| [`evidence/minimal-probe.log`](evidence/minimal-probe.log) | Forwarding/seg6 inheritance probe (`6/0`) |
| [`evidence/abort-drill.log`](evidence/abort-drill.log) | Pre-R2 abort drill (`H4_ABORTED checkpoint=H4-B`; verified teardown) |
| [`evidence/root-cause-trace.log`](evidence/root-cause-trace.log) | Single-packet disposition trace excerpts (55/119-byte defect, corrected policy) |
| [`evidence/exact-artifact-probe.log`](evidence/exact-artifact-probe.log) | Exact vendor artifact probe on the `-UBNT` Malta kernel; loader rejection (`relocation overflow`), not forced |

The candidate is unchanged at SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`. The exact
artifact was probed on Malta and rejected by the loader; the H3-qualified Malta reference
module was used for the off-device rehearsal, exactly as H3 documented. Loading is never
forced.

The off-device rehearsal passes with every mandatory assertion green under the hardened
receiver. Four observations are classified separately (two raw-injection tool limitations,
one native extension-header rejection and one not-qualified extension-header case); none is
counted as a security PASS. The bounded physical run is **FAIL** at H4-A because the
EdgeOS `ping6` rejected the harness `-W` option; H4-B through H4-G passed and the
teardown/invariants passed. `MemAvailable` fell below the 96 MB starting floor without an
OOM or kernel diagnostic. The stock-core validator residual remains unwaived and no
security waiver is granted.
