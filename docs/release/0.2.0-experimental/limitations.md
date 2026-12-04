# 0.2.0 experimental limitations

Status: **EXPLICIT LIMITATIONS — NO WAIVER.** These limitations apply to
any experimental use of the 0.2.0 candidate. They are not bugs to be
worked around silently; they bound the claim.

## 1. Supported hardware and firmware

- Only the Ubiquiti EdgeRouter X (ER-e50), MediaTek MT7621.
- Only firmware `EdgeRouter.ER-e50.v3.0.1.5862409.250924.1407`.
- Only kernel `4.14.54-UBNT`, MIPS32r2, name-based module ABI,
  `CONFIG_MODVERSIONS=n`, `CONFIG_MODULE_SIG=n`,
  `CONFIG_MODULE_UNLOAD=y`.
- No other board, firmware, kernel, module build or architecture is
  supported. A generic MIPS build is not the ER-X artifact.

## 2. Exact kernel artifact

- `srv6_core.ko` must be exactly 19,452 bytes with SHA-256
  `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`
  and vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`.
- The vendor `ipv6.ko` and kernel image are not replaced.
- The module is not auto-loaded; the reconciler loads it with `insmod`
  only during an authorized reconcile.
- The stock core's SRv6 receive path is not modified; the module is an
  out-of-tree dataplane sharing the vendor kernel.

## 3. Qualified endpoint behaviors

- `End`, `End.X` (`nh6`) and classic `End.DT6` with an explicit table
  (1..252) and device are the qualified behaviors.
- `End.DT6 table main` is the global-table FRR path; it is not a
  VPN/VRF service.
- `End.DT46`, VRF-table actions, uSID/compressed SID, HMAC, EVPN and
  `End.DX*` variants beyond the implemented set are not supported.
- The legacy UAPI silently ignores uDT6; the installed action is classic
  `End.DT6`. This is a silent ignore, not uSID support.
- The physical receive matrix shows the module is not gated by
  `seg6_enabled`; the owned boundary is the exposure control.

## 4. Dynamic locator routing

- FRR 10.7.1 can learn an IPv6 locator over BGP, install it as a proto
  186 route, deliver SRv6 traffic over it, withdraw/restore it and
  survive a `bgpd` restart from the persisted pathspace configuration.
- This was physically qualified on the old production baseline. It is
  an optional FRR integration, not part of the native package.
- Locator reachability is underlay state. It is not a service route and
  does not by itself provide service forwarding.

## 5. Global-table service support

Actual H7-P evidence (physical 45/55, `PARTIAL`):

- **PASS**: dynamic global-table `End.DT6 table 254` SID allocation and
  installation; service advertisement with the SRv6 service SID received
  by the peer; BGP import/export filtering; inner destination containment;
  aggregate limiter; withdrawal refusal while the SID is installed;
  withdrawal after the SID is gone.
- **FAIL**: actual UDP/TCP forwarding (`rx=0`); the peer did not install
  the dynamic encapsulation because its next hop was inaccessible, and
  the local trusted-probe delivery through the registered SID also
  failed.
- **FAIL**: restart recovery of the peer encapsulation and delivery after
  `bgpd` restart, although the session and SID reallocated.
- The BGP UPDATE packet capture did not observe the attribute; the peer's
  received RIB is the advertisement evidence and the capture is a
  recorded limitation.

The global-table service is therefore **not a qualified forwarding
product**. Do not deploy it as one. It is a single service namespace,
not VPNv6 and not tenant isolation.

## 6. No VRF-backed VPN service on the legacy kernel

- The frozen 4.14.54-UBNT kernel has no `NET_VRF`, no `End.DT4`/`End.DT46`
  and no VRF-table action.
- FRR 10.7.1's VRF-centric BGP SRv6 L3-service/VPN SID code cannot be
  realized on this kernel.
- Modern RFC 9252 VPNv6 is an off-device positive control on a
  VRF-capable Linux kernel (43/43), not an ER-X capability.
- No per-VRF dynamic VPN service, tenant isolation or VPNv6 termination
  is claimed on the ER-X.

## 7. H5 performance limitations

- H5 is **PARTIAL — measured and safety-limited**, not a throughput
  qualification.
- The campaign collected 30 valid low-rate cases and stopped when the
  management SSH probe was starved at SRv6 multi-segment 512 B /
  50 Mbit/s. The independent production observer stayed up; that is a
  management-plane responsiveness finding, not a data-plane outage.
- Only two 10 s repetitions exist per point; medians/ranges are not a
  safe sustained production throughput claim.
- Absolute values are transport-constrained (VXLAN/macvlan), not native
  SRv6 forwarding capacity. HWNAT coexistence is `NOT_TESTED`; thermal
  sensors are unavailable.
- Treat the aggregate limiter as a protection input, not a benchmark.
  Bounded low-rate workloads only.

## 8. Shared FRR runtime requirements

- One `edgeos-frr-runtime` package (`10.7.1+edgeos3.0.1.e50-1`); no
  second FRR tree, `vtysh` or daemon copy on the 256 MB ER-X.
- One consumer pathspace per instance (`h7`, `evpn0`), with separate
  run/libstate/config/socket directories and BGP listeners.
- The shared manifest/version pin and the runtime lifecycle
  lock/package transaction marker are mandatory. A consumer fails closed
  on a missing/mismatched manifest or a held lifecycle marker.
- Sequential daemon startup, readiness checks, management checks, the
  memory/load gate and the local watchdog are required.
- Physical simultaneous H7+EVPN activation was not executed; the
  off-device 11/11 result is a preparation gate, not a physical result.

## 9. Unqualified reboot persistence

- Reboot persistence is **NOT_TESTED**. No startup save, systemd unit,
  autoload path or permanent production deployment is included.
- `/var/lib/edgeos-srv6` is assumed reboot-persistent by the design, but
  this is not physically qualified.
- A saved enabled `service srv6` configuration must not be committed to
  startup until a reboot campaign is authorized and executed.
- Recovery after a reboot with an active experimental configuration is
  not a qualified procedure.

## 10. Unwaived stock-core security residual

- The stock vendor kernel's SRv6 receive path has not been proven free
  of other defects. The stock-core validator residual is **unwaived**.
- No production security waiver exists.
- The module shares the production kernel; namespace isolation does not
  protect against a shared-kernel fault.
- The restricted firewall model is effective for its stated dimensions,
  but SRH-presence negation is not expressible with the stock matcher;
  SRH-less End.DT6 is accepted, and complete first/non-first-fragment
  and extension-header coverage is not claimed.
- The firewall gap tests (SRH-less locator DROP, fragments,
  counter-backed enforcement) were `NOT EXECUTED`.

## 11. Release boundary

No tag, release, package publication, PR merge, production deployment,
kernel replacement, firmware change, deliberate reboot, startup save or
security waiver is authorized by this document.
