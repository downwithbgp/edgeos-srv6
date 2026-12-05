# H8 — IPv6-only distributed Kubernetes service fabric (off-device)

Status: **FIRST INCREMENT EXECUTED — OFF-DEVICE ONLY.** A two-site
IPv6-only SRv6 service fabric was built and executed with modern Linux
gateways. The core fabric lab passed 53/54 checks; the one failure is
the ICMPv6 PTB observation (MTU/PMTUD is PARTIAL). A real Cilium
1.20.3 BGP control plane advertised an IPv6 LoadBalancer service prefix
to a gateway; that advertisement/import passed. The full Cilium
service-data path through SRv6 remains **NOT_TESTED**.

No production Kubernetes cluster was modified, no service was exposed
publicly, and no physical ER-X mutation was performed. The external D2
`RECOVERY_REQUIRED` state was observed read-only and preserved.

## What was built

- **Core fabric** (`scripts/h8/fabric_lab.py`): two gateways on the host
  6.8 kernel with VRF red/blue VPNv6, per-VRF End.DT6 SIDs, a cluster
  BGP speaker (FRR stand-in) advertising disjoint service prefixes, a
  live decoy, dynamic remote encapsulation, red/blue TCP/UDP delivery,
  paired isolation negatives, a live global-table service, a
  legacy-envelope participant, speaker withdrawal/restoration, bgpd
  restart, locator/service separation and MTU measurement.
- **Cilium attempt** (`docs/phase-h8/cilium-attempt.md`): a disposable
  IPv6 kind cluster with Cilium 1.20.3 and the BGP control plane.
  Cilium allocated `2001:db8:500::` to a LoadBalancer service and
  advertised `2001:db8:500::/128` to the gateway; the gateway session
  established and selected the prefix.
- **ER-X selective participant** (`capability-matrix.md`): a
  provenance-qualified evaluation of what the demonstrated ER-X
  envelope can and cannot do. The lab's legacy participant is an
  emulation, not a physical ER-X run.

## Verdict summary

| Area | Verdict |
|---|---|
| Core two-site fabric | **53/54 PASS** |
| Cilium IPv6 service-prefix advertisement/import | **PASS** (advertisement/import only) |
| Cilium full service data path through SRv6 | **NOT_TESTED** |
| MTU/PMTUD | **PARTIAL** — 64-byte overhead measured, oversized DF payload dropped, fitting payload delivered, ICMPv6 PTB not observed |
| ER-X selective participation | **Evaluated with provenance** — global-table classic endpoint/transit only; no VPNv6/VRF termination; dynamic global-table service not physically qualified |

## Documents

- [`results.md`](results.md) — executed results, assignment traceability and limitations.
- [`capability-matrix.md`](capability-matrix.md) — fabric vs ER-X participant matrix with provenance.
- [`cilium-attempt.md`](cilium-attempt.md) — the real Cilium advertisement attempt.

## Evidence

- [`../../manifests/h8/evidence/h8-fabric-lab.log`](../../manifests/h8/evidence/h8-fabric-lab.log) — core fabric, 53/54.
- [`../../manifests/h8/evidence/h8-cilium-lab.log`](../../manifests/h8/evidence/h8-cilium-lab.log) — Cilium advertisement/import.
- [`../../manifests/h8/verdicts.json`](../../manifests/h8/verdicts.json) — machine-checked verdict map.
- [`../../spec/h8/requirements.md`](../../spec/h8/requirements.md), [`design.md`](../../spec/h8/design.md), [`tasks.md`](../../spec/h8/tasks.md) — plan and gates.

## Boundaries

Two sites on one host kernel are not a real failure domain. The Cilium
attempt proved advertisement/import, not service delivery. The legacy
participant is an emulation; the physical ER-X was not touched. No
IPv4/NAT64/DNS64 is used in the fabric data plane (management-plane
IPv4 was used for image pulls and recorded). No tag, release, merge,
production deployment or security waiver is included.
