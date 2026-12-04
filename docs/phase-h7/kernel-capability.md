# H7 kernel and FRR capability matrix

The machine-readable matrix is
[`../../manifests/h7/kernel-capability.json`](../../manifests/h7/kernel-capability.json).
This page explains the classifications and their evidence.

## Status meanings

- **supported** — the exact qualified module installs the action/attribute and
  the dataplane behavior was observed.
- **unsupported** — the action/attribute is absent or rejected by the exact
  kernel.
- **supported-with-silent-ignore** — the netlink request is acknowledged but
  the kernel realizes only the classic behavior. The silent part is recorded,
  not advertised.
- **unqualified** — not yet executed in H7; no claim.
- **blocked** — the available FRR path requires a kernel capability that the
  frozen target does not have.
- **supported-off-device** — the behavior was demonstrated in a disposable
  environment (host kernel and/or Malta reference), not on the physical
  ER-X.
- **source-level-established** — the behavior follows from the inspected
  vendor kernel source and the measured physical 1/1 case; not a new
  physical matrix.
- **observed-not-by-this-session** — an operational event recorded by this
  session but not caused by it.
- **not-tested** — no executed result; no claim.

## Matrix summary

| Capability | Status | Evidence |
|---|---|---|
| SRv6 encapsulation | supported | H6-P2/H7-A |
| End | supported | H6-P2 |
| End.X | supported (OIF silently ignored) | FRR interop; H6-P2 |
| End.DT6 | supported, classic table | H6-P2/H7-A |
| Table-based termination | supported | H6-P2/H7-A |
| VRF-based termination | unsupported | no `NET_VRF` |
| End.DT4 | unsupported | 4.14.54 action table |
| End.DT46 | unsupported | requires VRF/newer kernel |
| Full-length SID | supported | H6-P2/H7-A |
| NEXT_CSID / uSID flavors | unsupported | no `SEG6_LOCAL_FLAVORS` |
| FRR uDT6 | supported with silent flavor ignore | H7-A: RIB uDT6, kernel classic End.DT6 |
| FRR uDT4/uDT46 | unsupported | FRR interop matrix |
| FRR uDX6/uDX4/uDX2/uB6ENCAPS | supported | FRR interop matrix |
| FRR uN/uA | supported | FRR interop matrix |
| BGP locator reachability | supported (physical, old baseline) | H7-C physical; Option A 46/46 |
| BGP SRv6 service SID | supported-off-device; blocked on the frozen kernel | `h9-modern-rfc9252.log`; no VRF/End.DT46 on the ER-X |
| IPv6 VPNv6 per-VRF service SID | supported-off-device | `h9-modern-rfc9252.log` (43/43) |
| Global-table SRv6 service SID | supported-off-device | `h9-option-c-global-table.log` (17/17): `End.DT6 table main`, no VRF |
| SRv6 receive minimum | source-level-established | vendor `ipv6_srh_rcv`; physical boundary 26/26; Malta module evidence |
| FRR startup lifecycle | supported-off-device | `h9-frr-lifecycle-lab.log` (23/23) |
| Production baseline | observed-not-by-this-session | config changed from `92aaf640…` to `de58ca99…` during the session |

## Truth rules

- A successful rtnetlink acknowledgment is not proof of a realized behavior.
  H7-A's uDT6 path is the concrete example: the RIB reports uDT6 while the
  kernel installs classic End.DT6 because the flavor attribute is ignored.
- Check the kernel action, table, device and actual packet delivery.
- FRR explicit SID composition requires the SID value in the locator function
  field. Argument-bit SIDs are not reproduced by the current FRR path and are
  unqualified.
- Do not advertise a VRF, compressed-SID or dynamic service-SID capability
  that the dataplane cannot realize.
- The stock-core validator residual remains outside this capability matrix
  and unwaived.

## H7 continuation observations (executed)

- **Modern kernel, VRF End.DT46:** with `net.vrf.strict_mode=1`, a SID
  installed as `End.DT46 vrftable 300 dev vrf300` decapsulates and delivers
  to a VRF-bound receiver (`SO_BINDTODEVICE`). This is the working modern
  egress behavior.
- **Modern kernel, table End.DT6 without VRF:** `End.DT6 table main dev sr0`
  decapsulates and delivers when the receive gate and the target-table route
  are present; the Option C prototype demonstrates end-to-end UDP delivery.
  The earlier probe that saw no decapsulation lacked those prerequisites.
  Table `100`/`200` with a VRF is demonstrated by the modern reference.
- **Legacy kernel, table End.DT6:** works (H6-P2/H6-P3/H7-A), including the
  FRR-installed classic End.DT6 SID.
- **uDT6 flavor:** accepted, silently installed as classic End.DT6; no
  uSID/compressed-SID support.
- **End.X OIF:** accepted, unused by the 4.14.54 implementation.
- **VRF-bound receiver:** requires a VRF execution context or
  `SO_BINDTODEVICE`; a plain wildcard bind in the root namespace does not
  receive VRF-delivered traffic.

Successful netlink acknowledgement remains insufficient proof: every row above
is an installed-behavior observation.

The physical 26/26 and 46/46 rows are scoped to the old production baseline.

## H7-P executed additions (2026-12-04)

- **SRv6 receive gate:** physical matrix **22/22 PASS**. The qualified
  out-of-tree module executes classic `End.DT6` with `all=0` and the
  ingress interface at 0; the in-kernel `min(all, ingress)` rule does not
  gate the module. The FRR-domain boundary, not `seg6_enabled`, is the
  exposure control. The no-SID and untrusted-source controls pass; the
  sysctls are restored exactly.
- **FRR lifecycle:** physical **44/44 PASS**. Sequential
  mgmtd/zebra/staticd/bgpd readiness, per-daemon metrics, aggregate peak
  RSS 32.7 MB, configuration replay, isolated BGP, and local watchdog
  release after a guard SIGKILL. Recommended running floor 62.7 MB; the
  campaign keeps a 100 MB pre-start gate and a 70 MB running floor.
- **Dynamic global-table service:** physical **45/55 PARTIAL**. Dynamic
  `End.DT6 table 254` (main), Prefix-SID/`Remote SID`, explicit
  import/export filters, decoy containment, limiter counters, protection
  ordering, withdrawal refusal and complete teardown pass. The peer's
  `encap seg6` installation and UDP/TCP data plane are **blocked** by an
  inaccessible next hop in the isolated peer; the service data plane is
  not claimed. Off-device 17/17 remains the data-plane reference; this is
  not VPNv6/VRF isolation.
- **Shared H7/EVPN runtime:** off-device **11/11 PASS**. One runtime
  `10.7.1+edgeos3.0.1.e50-1` matching the EVPN dependency; separate
  `h7`/`evpn0` pathspaces, configs, sockets and BGP ports 1179/1180;
  measured RSS 41.5 + 34.8 MB. Physical simultaneous activation remains
  a gate.
- **Legacy transport:** off-device **49/49 PASS** preserved; the
  targeted physical execution was not run. No physical legacy claim.
- **Rolling baseline:** three legacyless firewall/K8S deltas were
  observed and accepted; the current baseline is `d5dc3a0b…`. The
  external configuration is preserved and never reverted; per-phase
  drift checks and the shared mutation lock are recorded in
  [`physical-mutation-lock.md`](physical-mutation-lock.md) and the
  rolling-baseline records.

The physical 26/26 and 46/46 rows remain historical for the old
baseline. The current baseline is documented in
[`production-baseline-20261204c.md`](production-baseline-20261204c.md).
