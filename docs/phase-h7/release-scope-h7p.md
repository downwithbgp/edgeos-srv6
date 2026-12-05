# H7-P candidate release scope (2026-12-04)

Status: **CANDIDATE SCOPE — NO TAG, RELEASE OR MERGE.** This document
prepares the scope for a future experimental release; it does not declare
production readiness and does not change any historical verdict.

## 1. Supported target

| Item | Value |
|---|---|
| Hardware | Ubiquiti EdgeRouter X (ER-e50) |
| Firmware | `EdgeRouter.ER-e50.v3.0.1.5862409.250924.1407` |
| Kernel | `4.14.54-UBNT` |
| Module | `srv6_core.ko`, 19,452 bytes, SHA-256 `25488f45…a32` |
| Shared runtime | `edgeos-frr-runtime` `10.7.1+edgeos3.0.1.e50-1` (FRR 10.7.1, MIPS32r2 ER-X profile) |

No other firmware, kernel or hardware is claimed.

## 2. Candidate capabilities

| Capability | Scope | Evidence |
|---|---|---|
| Native static SRv6 | supported within the historic 0.1.8 scope | H6-P/H6-P3, physical boundary 26/26 and Option A 46/46 (old baseline) |
| Dynamic locator reachability | supported: BGP-learned locator in the FIB, delivery, withdrawal, restoration, bgpd restart | physical Option A; H7 lifecycle; off-device H7-C |
| FRR-managed classic endpoint behaviors | End, End.X (`nh6`), classic End.DT6 `table main`; End.DT46/VRF not on this kernel | H6-P3; H7 receive/lifecycle; off-device modern reference |
| Dynamic global-table IPv6 service | **not advertised as qualified**: physical 45/55 partial; dynamic SID, local End.DT6, Prefix-SID/Remote SID, filters and containment pass; peer-installed encap and UDP/TCP delivery blocked by the isolated peer's next hop | `h7p-physical-option-c.log`; off-device 17/17 reference |
| Modern PE interoperability (RFC 9252 VPNv6) | off-device positive control only; physical per-VRF service SID blocked by the frozen kernel | `h9-modern-rfc9252.log` |
| Legacy transport | off-device 49/49 accepted; physical targeted execution not run | `h9-legacy-transport.log` |
| Shared H7/EVPN runtime | one runtime package, separate `h7`/`evpn0` pathspaces; physical simultaneous activation remains a gate | `h7p-coexistence-lab.log` |

## 3. Security and performance limitations

- **The out-of-tree module is not gated by `seg6_enabled`.** The physical
  receive matrix shows classic `End.DT6` executing with `all=0` and the
  ingress at 0. The FRR-domain boundary (locator-wide default drop,
  per-SID trust/limit rules and the inner service containment) is the
  exposure control; it must be installed before the SID and withdrawn
  only after the SID is gone.
- **The global-table service is a single service namespace**, not VPNv6
  and not VRF/tenant isolation. Explicit import/export prefix filters
  and the inner containment limit the service destinations; unauthorized
  prefixes and decoy destinations are rejected in the executed checks.
- **The dynamic peer data plane is unproven physically.** Do not deploy
  the dynamic Option C service on the strength of the physical 45/55
  result; the off-device 17/17 is the data-plane reference.
- **The previous FRR startup incident remains UNDETERMINED.** The
  physical lifecycle 44/44 proves the guard/watchdog and the measured
  admission budget (aggregate peak RSS 32.7 MB; 100 MB pre-start gate,
  70 MB running floor); it does not prove a cause for the incident.
- **Stock-core security residual remains unwaived.** No claim is made
  that the vendor kernel's SRv6 receive path is free of other defects.
- **Reboot persistence is unqualified.** The experiments restore the
  captured sysctls and remove their state; no permanent sysctl/config
  deployment is included.
- **Performance:** bounded low-rate workloads only; no throughput or
  saturation claim. The aggregate limiter is a protection input, not a
  performance benchmark.

## 4. Runtime and lifecycle requirements

1. One `edgeos-frr-runtime` package; no second FRR tree, `vtysh` or
   daemon copy on the ER-X.
2. Separate consumer pathspaces (`h7`, `evpn0`), configs, run/socket
   directories and BGP listeners. The shared manifest/version pin and
   the runtime lifecycle lock/package marker are mandatory.
3. Sequential daemon startup through `frr_guard.sh` with explicit
   readiness, management re-checks and per-daemon metrics; the local
   `frr_watchdog.sh` must be installed before the daemon set and must
   release the instance without the controller.
4. The physical mutation lock (host canonical, SADR, router native,
   EVPN probes) for the whole lifecycle; per-phase drift detection.
5. Install order: protection → module → SID/forwarding. Withdraw order:
   SID/forwarding → protection → module/sysctls. Exact restoration.

## 5. Installation, withdrawal and recovery

- Installation is an isolated experiment: stage the runtime under
  `/root.dev` (not tmpfs), load the qualified module, install the
  boundary, then enable the service. The vendor routing processes and
  `/config/config.boot` are never replaced.
- Withdrawal removes only experiment-owned SIDs, routes, chains, the
  runtime symlink, the module and the staged tree; it verifies the
  production configuration hash and the vendor BGP listener.
- Recovery: the local watchdog stops the experiment daemons and removes
  the runtime link/module on a stale heartbeat or management loss; the
  controller cleans the remaining experiment state. No obsolete
  production configuration is restored over an external change.

## 6. Explicit non-goals

- Per-VRF dynamic VPN service on the legacy router (no VRF/End.DT46).
- Kernel replacement, firmware changes, deliberate reboot, startup save,
  permanent production deployment or vendor-routing replacement.
- A security waiver for the stock core or a claim of tenant isolation.
- A tag, release or PR merge under this assignment.
- Physical simultaneous H7+EVPN activation without measured readiness.

## 7. Evidence index

- Receive matrix 22/22: `manifests/h7/evidence/h9-seg6-receive-matrix.log`
- Lifecycle 44/44: `manifests/h7/evidence/h7p-physical-lifecycle.log`
- Option C 45/55 partial: `manifests/h7/evidence/h7p-physical-option-c.log`
- Coexistence 11/11: `manifests/h7/evidence/h7p-coexistence-lab.log`
- Modern RFC 9252 43/43: `manifests/h7/evidence/h9-modern-rfc9252.log`
- Legacy transport 49/49: `manifests/h7/evidence/h9-legacy-transport.log`
- Rolling baselines: `manifests/h7/baseline-20261204*.json`
