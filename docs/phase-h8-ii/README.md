# H8-II — Real Kubernetes service fabric (first increment)

Status: **FIRST INCREMENT EXECUTED OFF-DEVICE.** A real Cilium
LoadBalancer service datapath through a site PE, VPNv6, SRv6 and a
remote consumer passed **31/31**. The independent PMTUD lab reproduced
the missing ICMPv6 PTB in condition A and localized the first failing
transition to the SRv6 headend egress; condition B is not independently
evaluable because the same headend drop occurs first. Two-site Kubernetes,
service lifecycle/convergence and application-level MTU qualification
remain **NOT_TESTED** in this increment.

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
| Application recovery / lifecycle | **NOT_TESTED** |
| Two-site Kubernetes connectivity and isolation | **NOT_TESTED** |
| Application-level MTU qualification | **NOT_TESTED** — blocked by the PMTUD defect |

## Documents

- [`results.md`](results.md) — executed results, PMTUD root cause and remaining work.
- [`../../manifests/h8-ii/verdicts.json`](../../manifests/h8-ii/verdicts.json) — machine-checked verdicts.
- [`../../spec/h8-ii/tasks.md`](../../spec/h8-ii/tasks.md) — plan and gates.

## Evidence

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
