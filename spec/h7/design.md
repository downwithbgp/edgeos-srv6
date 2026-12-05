# H7 design — FRR control-plane integration on the frozen 4.14 baseline

## 1. Starting point

The SR-IV-B work already reproduced a working FRR 10.7.1 management runtime
(mgmtd → zebra → staticd/vtysh) and a classic table-based End.DT6 SID with
actual forwarding in the Malta 4.14.54 reference guest. H7 reuses that
runtime, `sr0` dummy anchor and the `staticd` uDT6 path. No FRR fork or second
distribution is introduced.

## 2. Runtime

- Runtime prefix: `/usr/lib/edgeos-frr/10.7.1`; configuration directory
  `/usr/lib/edgeos-frr/10.7.1/etc/frr`; run directory `/run/edgeos-frr`.
- Daemons: `mgmtd`, `zebra`, `bgpd`, `staticd`; management `vtysh`; no
  service units. Start `mgmtd`, then `zebra`, then the northbound clients.
- The exact startup recipe is the SR-IV-B recipe; the runtime root is
  reproducible with `scripts/sr-iv-b/build-malta-frr-runtime.sh`.
- The H7-A reproduction is recorded in
  [`../../docs/phase-h7/results.md`](../../docs/phase-h7/results.md) and the
  fresh evidence logs under `manifests/h7/evidence/`.

## 3. Capability model

The kernel/FRR matrix is machine-readable in
[`../../manifests/h7/kernel-capability.json`](../../manifests/h7/kernel-capability.json).
The key constraints are:

- Classic SRv6 encapsulation, End, End.X and table-based End.DT6 are
  supported by the qualified module; table termination is supported.
- VRF termination, End.DT4 and End.DT46 are unsupported: `NET_VRF` is absent
  from the vendor kernel.
- Full-length classic SIDs are supported. NEXT_CSID/uSID and compressed-SID
  flavors are unsupported; FRR's uDT6 flavor is silently ignored by the 4.14
  UAPI and the installed action is classic End.DT6.
- NH6, table, SRH and OIF attributes have the support recorded in
  `manifests/frr-interop.csv`. The OIF attribute on End.X is silently ignored.
- A successful netlink acknowledgment is not proof of installed behavior.
  Verify the kernel action/table/device and packet delivery.
- FRR's explicit SID compose requires the SID value in the locator function
  field; argument-bit SIDs are not reproduced and are unqualified.

## 4. Control-plane ownership

The detailed domain rules are in
[`../../docs/phase-h7/ownership.md`](../../docs/phase-h7/ownership.md). The
design uses protocol/table/ownership marks and recorded state, not global
flushes:

- native EdgeOS configuration/reconciler: `service srv6`, owned `proto 99`
  routes, `edgeos-srv6-owned` chains/jumps and `/var/lib/edgeos-srv6`;
- FRR zebra: the RIB/netlink manager and routes it owns (`proto 196`);
- FRR staticd: static routes and static SIDs;
- BGP: learned routes and attributes within the FRR domain;
- vendor routing, VXLAN/EVPN/SADR: their existing domains, never flushed by
  native reconciliation.

Static native SRv6 remains usable without FRR. Native reconciliation removes
only its recorded owned state. FRR restart/withdrawal must not remove native
state, and native withdrawal must not remove FRR state. Service reachability
is withdrawn before protection, and protection is installed before service
SIDs become reachable.

## 5. Progression

- **H7-A — FRR management and static SID:** reproduced; PASS.
- **H7-B — Native CLI/FRR coexistence:** design and task ledger prepared; not
  executed because physical FRR activation is not authorized and the Malta
  reference has no EdgeOS native CLI. The ownership model is proto/table
  based and is tested only as a model until the native-CLI/FRR environment is
  authorized.
- **H7-C — Dynamic locator reachability:** FRR `bgpd` is present; the BGP
  locator harness is planned. Not yet executed.
- **H7-D — BGP SRv6 service signaling:** FRR 10.7.1 contains VRF-centric BGP
  SRv6 L3-service/VPN SID code. The frozen kernel has no VRF and no
  End.DT46/VRF-table action; classic End.DT6 table SIDs can be statically
  programmed but RFC 9252 dynamic service signaling is blocked without a
  VRF-capable kernel or a separately qualified control-plane translator. No
  fake VRF or manual-route substitution is used.
- **H7-E — Multi-service isolation:** table separation is the available
  experimental mechanism; full VRF/tenant isolation is not claimed.
- **H7-F — Failure/lifecycle:** planned; FRR restart, session failure, route
  replacement, unsupported attributes, locator loss and reconciliation must
  not expose unprotected SIDs.

## 6. Security and reboot

The H6-P3 campaign and the separate security limitation register define the
experimental security envelope. The stock-core validator residual remains
unwaived. The H6 reboot readiness package prepares the separate reboot gate;
no save or reboot is performed here.

## 7. Physical gates

No physical FRR activation, replacement of vendor routing processes, startup
save or production reboot is authorized. The minimum physical H7 plan is
recorded in the results document and requires a separate owner authorization
covering the exact package/runtime, peer, security boundary, rollback and
window.
