# H8-III — SRv6 PMTUD defect isolation

Status: **EXECUTED OFF-DEVICE.** Root cause **ESTABLISHED**; PMTUD
verdict remains **FAIL**; condition B **FAILS independently**; the
`dst_cache` hypothesis **REJECTED**; no configuration-only correction
exists.

The H8-II functional baseline is preserved unchanged and was not
re-qualified: two-site fabric **88/0**, lifecycle **17/0**, application
MTU **10/0**. Cilium source translation remains a recorded deployment
property.

## Verdicts

| Area | Verdict |
|---|---|
| Two-site fabric (preserved, not re-measured) | **PASS (88/0)** |
| Lifecycle (preserved, not re-measured) | **PASS (17/0)** |
| Application MTU (preserved, not re-measured) | **PASS (10/0)** |
| PMTUD | **FAIL** |
| PMTUD root cause | **ESTABLISHED** |
| Condition A | **FAIL** |
| Condition B | **FAIL** (independent of A) |
| Upstream `dst_cache` series as the cause | **REJECTED** |
| Configuration-only correction | **NONE** |
| Regression test | **fails on the affected path, passes on the control** |

## Documents and artefacts

- [`results.md`](results.md) — root cause, conditions, upstream comparison, correction and verification.
- [`../../manifests/h8-iii/verdicts.json`](../../manifests/h8-iii/verdicts.json) — machine-checked verdicts.
- [`../../test/h8-iii/srv6_pmtu_notify.sh`](../../test/h8-iii/srv6_pmtu_notify.sh) — standalone regression test.

## Evidence

- Failing-path trace: [`../../manifests/h8-iii/evidence/h8ii-pmtud-trace.log`](../../manifests/h8-iii/evidence/h8ii-pmtud-trace.log)
- Condition B: [`../../manifests/h8-iii/evidence/h8iii-condb.log`](../../manifests/h8-iii/evidence/h8iii-condb.log)
- Regression test: [`../../manifests/h8-iii/evidence/h8iii-selftest.log`](../../manifests/h8-iii/evidence/h8iii-selftest.log)
- Mitigation: [`../../manifests/h8-iii/evidence/h8iii-fix.log`](../../manifests/h8-iii/evidence/h8iii-fix.log)

## Boundaries

Off-device only. D2 `RECOVERY_REQUIRED` remains binding; no physical
ER-X mutation, no change to the qualified EdgeOS module, strictly
IPv6-only data plane, no production Kubernetes change, public service,
permanent deployment, security waiver, merge, tag or release.
