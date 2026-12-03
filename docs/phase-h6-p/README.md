# H6-P — physical product qualification

Status: **PASS — H6-P2 AUTOMATED PHYSICAL CAMPAIGN; PRODUCTION RESTORED.**
Physical reboot, saved startup configuration, a direct 0.1.8 multi-segment
packet, TCP, and the residual security controls listed in
[`limitations.md`](limitations.md) remain **NOT_TESTED**. H5 remains
PARTIAL — MEASURED AND SAFETY-LIMITED. H2–H4 remain PASS. No reboot,
production startup configuration, external SID exposure, H7, merge, tag,
release or security waiver is authorized.

## Result summary

| Area | Result |
|---|---|
| Package installation, inert state, dependency refusal, upgrade/rollback | **PASS** |
| Native EdgeOS template/CLI configuration and `show` commands | **PASS** |
| Single-segment End.DT6 UDP forwarding | **PASS** — real delivery |
| Two-segment encapsulation route and End.X SID installation | **PASS** — route and order verified |
| Direct 0.1.8 multi-segment End.X + End.DT6 packet / TCP | **NOT_TESTED** — prior 0.1.0 manual multi-segment delivery retained |
| Rate-limit enforcement, burst, aggregate scope, update and removal | **PASS** |
| Security boundary: trust/source/SID/locator, untrusted ingress, service ingress | **PASS** |
| Security residuals: LOCAL/INPUT, fragments, SRH-less containment, HBH, decoy | **NOT_TESTED** |
| Transactional lifecycle: changes, disable/re-enable, deletion, tamper reconcile | **PASS** |
| Physical reboot / `/var/lib` persistence | **NOT_TESTED** |
| Production restoration | **PASS** — config hash unchanged, host/topology clean |

The native package and CLI model work on the physical ER-X. The automated
0.1.8 campaign passed; the residuals above are not production-readiness
claims.

## Exact identities

- Qualified package source commit: `bb7a170`.
- Campaign execution HEAD: `971cb7c`.
- `edgeos-srv6-kmod` 0.1.8 (`mipsel`): size 10,132; SHA-256
  `97d14c1f3e1a0ad302500130ca62c7bac04f536bca5f278919aa2fdbdc7a8115`.
- `edgeos-srv6` 0.1.8 (`all`): size 34,292; SHA-256
  `9edbdad08d7a9d60cd344aa1b1fbed7957d1283cca954acfbc0441cb6fb2eef1`.
- Kernel candidate unchanged: 19,452 bytes; SHA-256
  `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`.
- Production `config.boot` hash:
  `92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd`.

## Deliverables

| Path | Purpose |
|---|---|
| [`../../spec/h6-p/requirements.md`](../../spec/h6-p/requirements.md) | Requirements |
| [`../../spec/h6-p/design.md`](../../spec/h6-p/design.md) | Campaign design |
| [`../../spec/h6-p/tasks.md`](../../spec/h6-p/tasks.md) | Task record |
| [`results.md`](results.md) | Physical evidence, defects and residuals |
| [`limitations.md`](limitations.md) | Non-claims and residuals |
| [`reboot-runbook.md`](reboot-runbook.md) | Separate reboot qualification, **NOT_TESTED** |
| [`../../manifests/h6/package.json`](../../manifests/h6/package.json) | Current package identity |
| [`../../manifests/h6/package-0.1.8.json`](../../manifests/h6/package-0.1.8.json) | Qualified 0.1.8 identity |

## Decision gate

H6-P is **PASS for the automated physical campaign scope**, with the
residuals above. Native package/CLI, single-segment End.DT6 delivery, the
two-segment route install, aggregate rate limiting, the measured security
controls, the transactional lifecycle, upgrade/rollback and restoration were
physically demonstrated on the ER-X. Production readiness is **not**
claimed; reboot, saved startup configuration, TCP, a direct 0.1.8
multi-segment packet and the listed security residuals remain open.
