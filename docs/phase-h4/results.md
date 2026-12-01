# H4 results and gate status

Status: **PREPARED — OFF-DEVICE ONLY. REHEARSAL BLOCKED. PHYSICAL EXECUTION NOT
AUTHORIZED. THE H4 AUTHORIZATION GATE IS NOT REQUESTED.**

## 1. Evidence preservation

H2/H3 evidence is preserved and verified: the H3 manifest checker passes, the 20 physical
packet hashes match `SHA256SUMS`, the five checkpoints sum to 132 plus 19 teardown/invariant
checks = 151 with 0 fail/0 skip, the taint is `0x1001` (`P|O`, pre-existing H2 taint with the
module's own `O` sysfs taint), and execution HEAD `032f4899…` → evidence HEAD `e4dc4b8…` is
recorded in `manifests/h3/physical.json`. H3 was not repeated.

## 2. Discovery and design

Read-only discovery found that the unused ER-X ports have no path to Jayne (a virtio VM),
and that a new VLAN would require an Unraid virtual-network change. The existing isolated lab
VXLAN is the least invasive transport that exercises genuine external ER-X ingress/egress.
The two-endpoint, two-service-network topology, overlapping service prefixes, main-table
decoy, dedicated SID locators, boundary rules and rehearsal plan are in
[`topology.md`](topology.md) and [`security-boundary.md`](security-boundary.md).

The design review found and corrected the route-protocol tag, underlay catch-all, inner
policy, source trust, return paths, SID anchor, multi-segment route, MTU budget, rule
presence, sysctl semantics and evidence accounting. The final spec review had no blocking
issues.

## 3. Off-device rehearsal

- Exact vendor artifact probe on the `-UBNT` Malta kernel: **rejected** with
  `relocation overflow`; not forced; H3 Malta reference fallback used.
- Full rehearsal: **37 pass / 27 fail**.
- Working: H4-A underlay, negative boundary drops and counters, host/guest setup, EdgeOS
  runtime, normal module removal and teardown.
- Blocked: the external-ingress End.DT6/inner dataplane and the authorized-SID positive
  controls (H4-B..H4-G positives).

The same Malta module passes the isolated H3 forwarding tests; the block is in the H4
harness/topology adaptation, not a changed candidate. Details:
[`rehearsal.md`](rehearsal.md).

## 4. Gate status

| Gate | Status |
|---|---|
| H4_SPEC | PASS |
| H4_DISCOVERY | PASS |
| H4_TRANSPORT | PREPARED — owner approval pending |
| H4_HARNESS | PARTIAL — external-ingress dataplane not passing |
| H4_REHEARSAL | **BLOCKED** |
| H4_SECURITY | PREPARED — production-firewall and residual authorization required |
| H4_RUNBOOK | PREPARED — not executable until the block is cleared |
| H4_OWNER_GATE | **NOT REQUESTED** |
| H4_PHYSICAL | NOT EXECUTED |
| H4_DECISION | NOT REACHED |

No physical mutation was performed. No module was inserted. No production route, BGP,
Kubernetes, VXLAN, SADR, switch, Unraid or firmware change was made. No security waiver is
granted; the stock-core validator residual remains unwaived.

## 5. Next steps

1. Resolve the external-ingress End.DT6/inner delivery in the off-device harness.
2. Re-run the full rehearsal to PASS, including the authorized-SID positives and the inner
   policy; re-run the abort drill and normal removal.
3. Re-review the harness and evidence.
4. Only then request the owner authorization gate and the maintenance window.
5. After separate execution authorization, stop at the H4 decision gate; do not proceed to
   H5.

This is not production readiness, hardware acceleration, general standards compliance,
compressed-SID support or multi-tenant VRF isolation.
