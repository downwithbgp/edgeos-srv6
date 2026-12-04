# H8-II — Real Kubernetes service fabric (first increment)

Status: **TWO INCREMENTS EXECUTED OFF-DEVICE.** A real Cilium
LoadBalancer service datapath through a site PE, VPNv6, SRv6 and a
remote consumer passed **31/31**. A two-site Kubernetes fabric with
independent Cilium BGP speakers, real services/backends, bidirectional
workload and external TCP/UDP, red/blue service-domain separation and
a real-but-unadvertised decoy VIP passed **88/88**. The service
lifecycle and convergence matrix passed **17/17** with measured
intervals, and application-MTU qualification passed **10/10**. The
independent PMTUD lab reproduced the missing ICMPv6 PTB in condition A
and localized the first failing transition to the SRv6 headend egress;
the precise root cause, the minimal standalone reproducer and
independent condition B remain **NOT_TESTED**.

The external D2 `RECOVERY_REQUIRED` guard was observed read-only and
remains binding. No physical ER-X mutation, production cluster,
production routing, public service, release, tag or merge is included.

## Executed verdicts

| Area | Verdict |
|---|---|
| Control-plane reachability (Cilium VIP, BGP, PE VRF, VPNv6 SID, dynamic encap) | **PASS** |
| Data-plane delivery (real TCP/UDP backend, remote consumer, return path) | **PASS** |
| Source behavior (Cilium translation mode, backend/consumer view) | **PASS** (recorded, not assumed) |
| PMTUD (conditions A and B) | **FAIL** — oversized DF packet dropped; no ICMPv6 PTB at the sender |
| Application recovery / lifecycle (convergence intervals measured) | **PASS (17/17)** |
| Two-site Kubernetes core (bidirectional workload and external TCP/UDP) | **PASS (88/88)** |
| Two-site service-domain isolation/decoy and no global-table fallback | **PASS** |
| Application-level MTU qualification (boundary, sustained, underlay reduction) | **PASS (10/10)** |

## Documents

- [`results.md`](results.md) — executed results, PMTUD root cause and remaining work.
- [`../../manifests/h8-ii/verdicts.json`](../../manifests/h8-ii/verdicts.json) — machine-checked verdicts.
- [`../../spec/h8-ii/tasks.md`](../../spec/h8-ii/tasks.md) — plan and gates.

## Evidence

- Two-site fabric 88/88: [`../../manifests/h8-ii/evidence/h8ii-twosite.log`](../../manifests/h8-ii/evidence/h8ii-twosite.log)
- Lifecycle/convergence 17/17: [`../../manifests/h8-ii/evidence/h8ii-lifecycle.log`](../../manifests/h8-ii/evidence/h8ii-lifecycle.log)
- Application MTU 10/10: [`../../manifests/h8-ii/evidence/h8ii-mtu.log`](../../manifests/h8-ii/evidence/h8ii-mtu.log)
- Cilium datapath 31/31: [`../../manifests/h8-ii/evidence/h8ii-cilium-datapath.log`](../../manifests/h8-ii/evidence/h8ii-cilium-datapath.log)
- PMTUD condition A: [`../../manifests/h8-ii/evidence/h8ii-pmtud-a.log`](../../manifests/h8-ii/evidence/h8ii-pmtud-a.log)
- PMTUD condition B: [`../../manifests/h8-ii/evidence/h8ii-pmtud-b.log`](../../manifests/h8-ii/evidence/h8ii-pmtud-b.log)

## Reproducers

- `scripts/h8/cilium_datapath.py` — one-cluster real Cilium datapath.
- `scripts/h8/pmtud_lab.py A|B` — independent static-SRv6 PMTUD lab.

## Boundaries

The historical H8 53/54 result and its Cilium `full_service_path:
NOT_TESTED` record are preserved unchanged. The one-cluster datapath is
not a two-site or multi-tenant isolation qualification. The PMTUD
failure is a functional finding, not a pass. No release, tag, merge,
production deployment or security waiver is included.
