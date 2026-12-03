# H6-P — physical product qualification

Status: **PARTIAL — PHYSICAL CAMPAIGN EXECUTED; PRODUCTION RESTORED.**
H5 remains PARTIAL — MEASURED AND SAFETY-LIMITED. H2–H4 remain PASS.
No reboot, production startup configuration, external SID exposure, H7,
merge, tag or release is authorized.

## Result summary

| Area | Result |
|---|---|
| Package installation and inert state | **PASS** |
| Native EdgeOS template/CLI configuration | **PASS** |
| Single-segment End.DT6 UDP forwarding | **PASS** |
| Multi-segment End.X + End.DT6 UDP forwarding | **PASS** |
| Native deletion, withdrawal and package removal | **PASS** |
| Rate-limit enforcement | **FAIL** — kernel rejects `ipv6-route` as a match protocol; zero rule counters |
| Security negative controls, SRH/HBH/fragments, LOCAL/INPUT | **NOT_TESTED** |
| Full transactional lifecycle (disable/re-enable, repeated/incremental) | **PARTIAL** |
| Package upgrade/rollback | **NOT_TESTED** |
| Physical reboot / `/var/lib` persistence | **NOT_TESTED** |
| Production restoration | **PASS** — config hash unchanged, topology/host clean |

The native package and CLI model work on the physical ER-X. The rate limit is
not qualified and must be corrected before any production-readiness claim.
Security and reboot/boot-persistence qualification remain incomplete.

## Exact identities

- Physical source commit for the installed packages: `4bdc690`.
- `edgeos-srv6-kmod` 0.1.0 (`mipsel`): size 10,132; SHA-256
  `a86930ba608a67f0135c1da7d86e67e63d7da88adb785111a3e89c7e3848af50`.
- `edgeos-srv6` 0.1.0 (`all`): size 27,554; SHA-256
  `80c195a48f289996cc633722d61e60164b98f6f12cfe6b5f9205a2ddef1c70f0`.
- Kernel candidate unchanged: 19,452 bytes; SHA-256
  `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`.

## Deliverables

| Path | Purpose |
|---|---|
| [`../../spec/h6-p/requirements.md`](../../spec/h6-p/requirements.md) | Requirements |
| [`../../spec/h6-p/design.md`](../../spec/h6-p/design.md) | Campaign design |
| [`results.md`](results.md) | Physical evidence and defects |
| [`limitations.md`](limitations.md) | Non-claims and residuals |
| [`reboot-runbook.md`](reboot-runbook.md) | Separate reboot qualification, **NOT_TESTED** |
| [`closure.md`](closure.md) | H6-P2 closure verdicts, separate from H6-P |
| [`../phase-h6-p3/README.md`](../phase-h6-p3/README.md) | H6-P3 targeted native-product closure, separate |
| [`reboot-readiness.md`](reboot-readiness.md) | Reboot/persistence readiness, **NOT_TESTED** |
| [`security-limitations.md`](security-limitations.md) | Security limitation register |
| [`../../manifests/h6/package-0.1.0.json`](../../manifests/h6/package-0.1.0.json) | H6-P package identities |

## Decision gate

H6-P is **PARTIAL**. Native product implementation and the physical package,
native CLI and forwarding path are demonstrated. The rate limit fails, and
the security, lifecycle, upgrade and reboot gates remain untested or
incomplete. Production readiness is **not** claimed.

## H6-P2 closure

The separate H6-P2 closure campaign is recorded in
[`closure.md`](closure.md). It corrects the 0.1.6/0.1.7 userspace defects and
qualifies the non-reboot lifecycle. H6-P remains **PARTIAL** as recorded
above; the closure verdicts do not retroactively change this result.

## H6-P3 targeted closure

The targeted H6-P3 campaign is recorded in
[`../phase-h6-p3/README.md`](../phase-h6-p3/README.md). On the same 0.1.8
package it passed direct multi-segment forwarding, bidirectional TCP, decoy
non-delivery, service-table isolation, the aggregate limiter and operational
status through withdrawal. H6-P remains **PARTIAL**; reboot, saved startup
configuration, external SID exposure and the security residuals remain open.
