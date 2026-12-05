# H6-P2 closure — separate verdicts

H6-P remains **PARTIAL**. Its original record is preserved unchanged in
[`README.md`](README.md), [`results.md`](results.md) and
[`limitations.md`](limitations.md); this closure record does not retroactively
turn H6-P into a full pass.

Status: **CLOSURE CAMPAIGN EXECUTED; SEPARATE VERDICTS; REBOOT NOT_TESTED.**
No production reboot, saved startup configuration, external SID exposure,
firmware/kernel change, security waiver, H7, merge, tag or release was
performed.

## Verdicts

| Area | Verdict | Basis |
|---|---|---|
| Native CLI integration | **PASS** | The 0.1.8 closure campaign applied the native configuration, ran all seven `show srv6` commands, repeated commits idempotently, changed segment lists/routes/SIDs/service routes/trust, disabled/re-enabled and deleted the subtree. |
| Functional SRv6 forwarding | **PASS** | Single-segment End.DT6 delivered a real UDP datagram on 0.1.8 (`RECEIVED 7 bytes`); the two-segment encapsulation route was installed in table 200 with both segments in order. Multi-segment End.X + End.DT6 delivery is accepted from the original H6-P 0.1.0 campaign (`RECEIVED 9 bytes`). A direct 0.1.8 multi-segment packet and TCP remain **NOT_TESTED**. |
| Operational status accuracy | **PASS** | Read-only status defaults to the committed active source; all show commands passed; firewall health reported `in_sync`, detected a deleted rule and a non-head jump, and reconcile restored both. Off-device normalization discriminators cover missing, reordered, retargeted, re-prefixed, duplicate-jump and rate-limit alterations while ignoring counters. |
| Rate-limit enforcement | **PASS** | Below limit 30/30 allowed/0 dropped; above limit 120/85/35; burst 12/9/3; aggregate over SID1/SID4 20/14/6; 10→5 pps update 40/24/16; removal restored the unlimited path. SRH-less and destination-option packets were counted; sender-fragmented inner datagrams counted two SID traversals; control and pre-encapsulation traffic left the bucket unchanged. HBH produced zero limiter counters and is an observation, not a pass. |
| Experimental security boundaries | **PARTIAL** | Measured controls pass: trusted SID traffic accepted; unauthorized source/SID and remote locator contained; h4u1 → h4u0 untrusted ingress contained by the generic underlay rule; service pre-encapsulation policy; control traffic. Closure probes measured SRH-less authorized acceptance (allow 1/jump 1), SRH-less unauthorized containment (locator 0→1), Destination Options (1/1), local End SID invocation through the PREROUTING boundary (1/1), local non-SID delivery as vendor INPUT with the limiter unchanged, inner-fragment delivery and unauthorized-fragment containment. HBH was rejected before the boundary (no policy claim); outer non-first fragments were not delivered and remain unqualified; decoy non-delivery and external SID exposure are **NOT_TESTED**. |
| Transactional configuration lifecycle | **PASS** | Segment-list/route-table replacement, SID/service-route/trust changes, disable/re-enable, deletion and tamper/reconcile passed physically. Missing-state reconciliation passed physically (state removed; health ok, 3 SIDs, 5 routes); failure injection is off-device evidence; the 0.1.6 physical rejection exercised fail-closed commit withdrawal. |
| Package installation, upgrade, rollback and removal | **PASS** | Clean/inert/repeated install, dependency refusal, upgrade 0.1.0 → 0.1.8, rollback 0.1.8 → 0.1.0 → 0.1.8, withdrawal, removal/purge and no residual hooks or owned state. |
| Boot persistence | **NOT_TESTED** | The vendor boot/post-hook path, `/var/lib` persistence and startup ordering are assessed in [`reboot-runbook.md`](reboot-runbook.md); no reboot or saved startup configuration was performed. |
| Production readiness | **NOT CLAIMED** | H6-P remains PARTIAL. The closure verdicts are per-area evidence, not a production, security-waiver, standards-compliance or hardware-performance claim. |

## Exact identities

- H6-P2 package source commit: `bb7a17006355c3cc63a0b76e979d0a51a0b231a2` (0.1.8).
- Closure campaign execution HEAD: `971cb7c`.
- Module `srv6_core.ko`: 19,452 bytes; SHA-256
  `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`.
- `edgeos-srv6-kmod` 0.1.8 (`mipsel`): 10,132 bytes; SHA-256
  `97d14c1f3e1a0ad302500130ca62c7bac04f536bca5f278919aa2fdbdc7a8115`.
- `edgeos-srv6` 0.1.8 (`all`): 34,292 bytes; SHA-256
  `9edbdad08d7a9d60cd344aa1b1fbed7957d1283cca954acfbc0441cb6fb2eef1`.
- Production `config.boot`: `92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd`.
- The rejected 0.1.6 and 0.1.7 identities remain archived in
  `manifests/h6/package-0.1.6.json` and `package-0.1.7.json`; the original
  H6-P 0.1.0 identities remain in the preserved H6-P record and
  `manifests/h6/package-0.1.0.json`.

## Evidence

- [`closure-results.md`](closure-results.md) — H6-P2 closure physical evidence,
  package lifecycle, native CLI transcripts, forwarding, limiter measurements,
  security controls, closure security/fragment probes, lifecycle and
  restoration.
- [`../../spec/h6-p/closure-tasks.md`](../../spec/h6-p/closure-tasks.md) —
  closure task record.
- [`README.md`](README.md), [`results.md`](results.md),
  [`limitations.md`](limitations.md) — preserved original H6-P partial record.
- [`reboot-runbook.md`](reboot-runbook.md) — separate reboot gate,
  **NOT_TESTED**.
- [`reboot-readiness.md`](reboot-readiness.md) — reboot/persistence readiness,
  **NOT_TESTED**.
- [`security-limitations.md`](security-limitations.md) — security limitation
  register.
- [`../phase-h6-p3/README.md`](../phase-h6-p3/README.md) — H6-P3 targeted
  closure.
- [`../../manifests/h6/package-0.1.8.json`](../../manifests/h6/package-0.1.8.json)
  and [`../../manifests/h6/package.json`](../../manifests/h6/package.json) —
  closure package identities.

The full closure console log and private evidence remain outside the
repository; the published material is sanitized. The closure probes used an
explicit four-hour watchdog window (`H6P2_WINDOW_SECONDS=14400`) rather than a
fixed wall-clock deadline.

## Residuals

- Physical reboot, saved experimental startup configuration and `/var/lib`
  persistence across boot.
- The H6-P2 direct 0.1.8 multi-segment End.X + End.DT6 and TCP residual was
  subsequently closed by H6-P3; see
  [`../phase-h6-p3/README.md`](../phase-h6-p3/README.md).
- Outer non-first fragments were not delivered in the closure attempt; inner
  fragments passed and unauthorized fragments were contained. HBH was
  rejected before the boundary (no policy claim); decoy non-delivery and
  external SID exposure remain **NOT_TESTED**. Local non-SID delivery is
  vendor INPUT; no additional INPUT chain is required for SID invocation.
- The stock-core validator residual remains unwaived.
- No production readiness, standards-compliance, hardware-performance or
  security-waiver claim is made.
