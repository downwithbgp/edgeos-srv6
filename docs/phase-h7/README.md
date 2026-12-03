# H7 — Dynamic SRv6 control-plane integration

Status: **OFF-DEVICE DEVELOPMENT; H7-A REPRODUCED; H7-B/C NOT EXECUTED;
H7-D BLOCKED; H7-E/F NOT EXECUTED; NO PHYSICAL FRR ACTIVATION OR REBOOT.**

H6-P and H5 remain PARTIAL. The frozen kernel and H6-P2 package baseline are
retained.

## Verdicts

| Area | Verdict |
|---|---|
| FRR 10.7.1 management/static SID compatibility (H7-A) | **PASS** — mgmtd/zebra/staticd/vtysh, ordinary static route, classic table-based End.DT6 SID, real forwarding and withdrawal |
| Native CLI/FRR coexistence (H7-B) | **NOT_TESTED** — ownership design prepared; physical native-CLI/FRR activation is not authorized |
| Dynamic locator reachability (H7-C) | **NOT_TESTED** — FRR `bgpd` is available; the isolated BGP locator harness is planned |
| BGP SRv6 service signaling (H7-D) | **BLOCKED** — FRR 10.7.1's BGP SRv6 L3-service/VPN SID path is VRF-centric; the frozen kernel has no VRF/End.DT46 |
| Multi-service isolation (H7-E) | **NOT_TESTED** — table separation only; full VRF/tenant isolation not claimed |
| Failure/lifecycle (H7-F) | **NOT_TESTED** — plan recorded; no stale-state or restart result claimed |
| Physical H7 | **NOT_AUTHORIZED** — no physical FRR activation, vendor routing replacement, startup save or reboot |

## Deliverables

- [`../../spec/h7/requirements.md`](../../spec/h7/requirements.md) — requirements.
- [`../../spec/h7/design.md`](../../spec/h7/design.md) — design and ownership model.
- [`../../spec/h7/tasks.md`](../../spec/h7/tasks.md) — task ledger.
- [`kernel-capability.md`](kernel-capability.md) — capability matrix.
- [`ownership.md`](ownership.md) — control-plane ownership.
- [`bgp-srv6-investigation.md`](bgp-srv6-investigation.md) — H7-D blocker.
- [`results.md`](results.md) — reproduced evidence and minimum physical plan.
- [`../../manifests/h7/kernel-capability.json`](../../manifests/h7/kernel-capability.json) — machine-readable matrix.
- [`../../manifests/h7/evidence/frr-runtime.log`](../../manifests/h7/evidence/frr-runtime.log)
  and [`frr-sid.log`](../../manifests/h7/evidence/frr-sid.log) — H7-A evidence.

No production readiness, security waiver, VRF support or dynamic service-SID
claim is made.

## H7 continuation

[`continuation.md`](continuation.md) records the executed H7-B ownership
qualification (19 PASS / 0 FAIL / 1 FINDING), the executed H7-C dynamic
locator qualification (learn/withdraw/restore and actual SRv6 delivery PASS;
bgpd restart reconvergence FAIL), the modern RFC 9252 service-SID attempt
(VRF End.DT46 data plane PASS; per-VRF service SID not allocated in the
qualified FRR build), the inconclusive legacy transport test, the refined
capability matrix and the integration architecture decision.

[`physical-campaign.md`](physical-campaign.md) is the bounded physical H7
package. It remains **NOT EXECUTED**: physical FRR activation requires one
campaign-level owner authorization.
