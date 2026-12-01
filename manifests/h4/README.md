# H4 manifests

Status: **OFF-DEVICE REHEARSAL PASS. PHYSICAL EXECUTION NOT AUTHORIZED. THE OWNER GATE IS
PREPARED — AWAITING OWNER.**

Two clean final-harness full rehearsals pass at 92/0/4. One intermediate final-harness
attempt is preserved and classified as an H4-F negative-receiver/serial flake (90/2/4; the
PTB and unreachable ICMPv6 controls passed; the negative receiver files were empty); it is
never counted as a PASS. The negative-receiver readiness/output is a residual harness
hardening item before the physical run.

| File | Purpose |
|---|---|
| [`candidate.json`](candidate.json) | Exact candidate identity, transport/topology decision, rehearsal status, authorization flags |
| [`gates.json`](gates.json) | Per-gate status; `H4_HARNESS`/`H4_REHEARSAL` are `PASS`; `H4_OWNER_GATE` is `PREPARED — AWAITING OWNER` |
| [`rehearsal.json`](rehearsal.json) | Build identities, exact-artifact Malta rejection, fallback, two clean-run counts and evidence hashes, root cause, observations and next actions |
| [`evidence/rehearsal.log`](evidence/rehearsal.log) | First clean full rehearsal (`H4_REHEARSAL_RESULT pass=92 fail=0 other=4`) |
| [`evidence/rehearsal-repeat.log`](evidence/rehearsal-repeat.log) | Second clean full rehearsal from a freshly initialized lab (`H4_REHEARSAL_RESULT pass=92 fail=0 other=4`) |
| [`evidence/rehearsal-flake.log`](evidence/rehearsal-flake.log) | Classified intermediate H4-F negative-receiver/serial flake (`pass=90 fail=2 other=4`; the ICMPv6 controls passed; not a PASS) |
| [`evidence/minimal-t0.log`](evidence/minimal-t0.log) | SR-III-C connected positive control (`T0`, 5/0) |
| [`evidence/minimal-t1.log`](evidence/minimal-t1.log) | Minimal H4 external-ingress reproduction (`T1`, 7/0) |
| [`evidence/minimal-probe.log`](evidence/minimal-probe.log) | Forwarding/seg6 inheritance probe (`6/0`) |
| [`evidence/abort-drill.log`](evidence/abort-drill.log) | Abort/preserve drill (`H4_ABORTED checkpoint=H4-B`; verified teardown) |
| [`evidence/root-cause-trace.log`](evidence/root-cause-trace.log) | Single-packet disposition trace excerpts (55/119-byte defect, corrected policy) |
| [`evidence/exact-artifact-probe.log`](evidence/exact-artifact-probe.log) | Exact vendor artifact probe on the `-UBNT` Malta kernel; loader rejection (`relocation overflow`), not forced |

The candidate is unchanged at SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`. The exact
artifact was probed on Malta and rejected by the loader; the H3-qualified Malta reference
module was used for the off-device rehearsal, exactly as H3 documented. Loading is never
forced.

The off-device rehearsal passes with every mandatory assertion green. Four observations
are classified separately (two raw-injection tool limitations, one native extension-header
rejection and one not-qualified extension-header case); none is counted as a security
PASS. Physical H4 execution is not authorized; the owner gate is prepared for the final
authorization request.
