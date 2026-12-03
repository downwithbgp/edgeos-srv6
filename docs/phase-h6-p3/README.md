# H6-P3 — targeted native-product closure

Status: **PASS for the targeted native-product scope.** H6-P remains
**PARTIAL**; H5 remains PARTIAL. No production readiness, reboot, external SID
exposure or kernel change is claimed.

H6-P3 is a narrow follow-up to the H6-P2 closure. It runs only the remaining
native-product gaps on the exact 0.1.8 package.

## Results

| Check | Result |
|---|---|
| Direct multi-segment forwarding | **PASS** — SVC1X host-route packet delivered; both SID traversals exercised |
| Bidirectional TCP | **PASS** — client payload delivered; server `RECEIVED`; client `TCP_REPLY OK` |
| Decoy service non-delivery | **PASS** — decoy namespace timed out |
| Service-table isolation | **PASS** — table-101 SID forwarded to h4e2; table-100 SID did not leak the table-101 destination |
| Aggregate limiter with multi-segment | **PASS** — 60 offered, 44 allowed, 16 dropped, 60 limiter jumps |
| Operational status through configuration/withdrawal | **PASS** — health ok at initial/table-101/after-change; disabled reported `disabled=1`, 0 SIDs/routes; re-enabled health ok, 4 SIDs, 7 routes; deletion clean |

The campaign finished with `H6P3_CORE_PASS`, rc=0, the production
`config.boot` hash unchanged and the teardown gate reporting all experimental
state removed.

## Exact identities

- Package source: `bb7a170` (0.1.8).
- Kernel module: 19,452 bytes, SHA-256
  `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`.
- H6-P2 closure baseline: `33daad5`.
- Production `config.boot`: `92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd`.

## Evidence

- [`results.md`](results.md) — measured markers and H4 host-path note.
- [`../../scripts/h6p3/campaign.py`](../../scripts/h6p3/campaign.py) — reproducible campaign.
- [`../../spec/h6-p3/tasks.md`](../../spec/h6-p3/tasks.md) — task record.
- [`../phase-h6-p/reboot-readiness.md`](../phase-h6-p/reboot-readiness.md) and
  [`../phase-h6-p/security-limitations.md`](../phase-h6-p/security-limitations.md)
  — separate reboot/security gates.
- [`../phase-h6-p/closure.md`](../phase-h6-p/closure.md) — H6-P2 closure.
- [`../phase-h6-p/README.md`](../phase-h6-p/README.md) — preserved H6-P partial record.

The full H6-P3 console log remains private outside the repository.

## Residuals

- H6-P remains PARTIAL: physical reboot, saved startup configuration,
  `/var/lib` persistence across boot, outer non-first fragments, HBH policy,
  external SID exposure and the stock-core validator residual remain open.
- The H4 host service-return route and h4j0-namespace accepts were test
  topology only and were removed; the H6 native boundary remained the policy
  under test. The H4 host's `firewall6` string differs from the December H4
  baseline (host service drift); the vxlan interface/address/promiscuity match
  the original H4 record and no experiment rules remain.
- No production readiness, standards-compliance, hardware-performance or
  security-waiver claim is made.
