# Shared FRR runtime compatibility contract (H7 / edgeos-evpn)

Status: **COMPATIBILITY CONTRACT v1, SUPPORTED BY EXECUTED EVIDENCE; NOT A
DEPLOYMENT.** This record coordinates the H7 SRv6 work with the existing
`edgeos-evpn` runtime architecture. It does not refactor `edgeos-vxlan` and
does not deploy a second FRR copy.

## 1. Shared package

Both consumers use the same `edgeos-frr-runtime` package and the same
versioned prefix (`/usr/lib/edgeos-frr/<version>`). The runtime manifest is
the authority for paths, version, target profile and payload digests; a
consumer fails closed on a missing/mismatched manifest. The exact package
version is pinned by each consumer; the upstream FRR version string alone is
not a compatibility mechanism.

One runtime package is installed. H7 must not install a second FRR tree, a
second `vtysh`, or a private copy of `mgmtd`/`zebra`/`bgpd` on the 256 MB
ER-X. The H7 experiment used the existing 10.7.1 runtime tree under
`/usr/lib/edgeos-frr`; the physical package baseline remains the qualified
`edgeos-srv6` 0.1.8 artifact.

## 2. Instance and pathspace

| Item | H7 | edgeos-evpn |
|---|---|---|
| Pathspace | `h7` | `evpn0` (consumer-defined) |
| Run dir | `/run/edgeos-frr/frr/h7` | `/run/edgeos-frr/frr/<instance>` |
| Libstate dir | `/run/edgeos-frr/lib/frr/h7` | `/run/edgeos-frr/lib/frr/<instance>` |
| Generated config | consumer-owned `/tmp/h7...` or `/run/.../frr` | consumer-owned `/run/edgeos-evpn/<instance>/frr` |
| Daemon set | `mgmtd`, `zebra`, `staticd`, `bgpd` | `mgmtd`, `zebra`, `bgpd` |
| VTY | private Unix sockets; no default TCP ports | private Unix sockets; `-P 0` |
| BGP listener | isolated `bgpd -p 1179` in the physical experiment | consumer-selected |

One instance must not share another instance's pathspace, sockets or
generated configuration. The H7 `bgpd` on 1179 and the vendor `bgpd` on 179
coexisted in the physical Option A campaign; the vendor daemon was never
restarted or replaced.

## 3. Configuration ownership

- The runtime prefix is package-owned and read-only to consumers.
- Each consumer owns its generated configuration and its pathspace.
- H7's `write memory` stays inside the H7 pathspace; it does not write
  `/config/config.boot`.
- EVPN's desired state comes from the EdgeOS configuration; its FRR
  configuration is generated under its own instance directory.
- No consumer writes `/etc/frr` or the vendor's configuration.

## 4. Startup, readiness and resource controls

Both consumers must:

1. Start `mgmtd` first and wait for backend registration.
2. Start the remaining daemons sequentially, not as an unobserved batch.
3. Use a bounded start timeout and an explicit readiness check per daemon.
4. Gate on available memory and load; the H7 qualified campaign used
   `MemAvailable >= 100 MB` and load <= 2.0.
5. Keep logging at `info` (or a bounded level) and bound log growth.
6. Verify the management listeners independently.
7. Fail closed and roll back only their own processes on failure.
8. Install a local watchdog that can release the instance without the
   controller session.

The H7 guard/watchdog pair (`scripts/h7/frr_guard.sh`,
`scripts/h7/frr_watchdog.sh`) is a reference implementation, not a shared
supervisor. EVPN keeps its own lifecycle supervisor. Sharing the pattern is
recommended; sharing a single process manager is not required and would
couple unrelated failure domains.

## 5. Recovery and package transactions

- H7's watchdog kills only `$H7_RUN/*.pid` experiment processes and runs a
  caller-owned cleanup; it does not kill vendor daemons.
- EVPN's lifecycle model uses per-instance locks, a package transaction
  marker and last-known-good state.
- A package upgrade/removal must not replace or remove files under a running
  instance. The runtime's lifecycle lock/package marker is the shared
  mechanism; both consumers must fail closed if it is present or if another
  instance holds the lock.
- A killed supervisor must not silently permit package replacement while a
  child still holds a lock.
- `--recover` may clear a stale marker only after no instance lock or live
  consumer record remains.

## 6. Kernel capability discovery

A shared, read-only probe should report at least:

- kernel version and target profile;
- presence/identity of `srv6_core` and the `seg6local` actions actually
  available (`End`, `End.X`, `End.DT6`, `End.DT46`);
- `all`/`default`/underlay `seg6_enabled` values;
- VRF support and `net.vrf.strict_mode`;
- VXLAN/FDB support for EVPN;
- the FRR runtime manifest/version and package state.

The H7 capability matrix (`manifests/h7/kernel-capability.json`) and the
EVPN target-capability record are the current evidence sources. Consumers
must fail closed on an unsupported required capability; they must not
silently substitute a different dataplane.

## 7. Differences that must stay explicit

| Area | H7 | edgeos-evpn |
|---|---|---|
| Dataplane | SRv6 (`srv6_core`), classic End/End.X/End.DT6 | VXLAN/EVPN, FDB |
| `staticd` | needed for static SID anchors | not started in EVPN v1 |
| Service model | native static SIDs + dynamic locator; modern VPNv6 off-device; global-table Option C feasibility | EVPN tenant/VNI model |
| Physical gate | ER-X boundary/Option A executed | EVPN physical gates separate |
| Isolation | native/FRR proto ownership, boundary | namespace/VNI ownership |

## 8. Evidence

- H7 boundary 26/26 and Option A 46/46 (physical, old baseline).
- H7 modern RFC 9252 43/43 (off-device, two PEs).
- H7 legacy transport 49/49 (off-device, Malta 4.14.54 transit).
- H7 Option C global-table feasibility (off-device; see
  [`option-c.md`](option-c.md)).
- H7 lifecycle lab 23/23 (off-device guard/watchdog).
- EVPN runtime contract and Phase IX-B records in
  `/home/vadim/edgeos-vxlan/docs/architecture/`.

## 9. Recommendation

1. Install one `edgeos-frr-runtime` package.
2. Give each consumer its own pathspace and generated configuration.
3. Share the manifest/version pin, the lifecycle package lock and the
   read-only capability probe.
4. Keep separate supervisors and separate failure domains.
5. Do not deploy a second FRR copy on the ER-X.
6. Re-baseline physical work after the production configuration change
   recorded in [`production-baseline-change.md`](production-baseline-change.md).

No simultaneous H7+EVPN physical coexistence run was executed in this
session; RAM/CPU headroom for both instances on the ER-X remains a physical
gate.


## 10. Off-device coexistence execution (2026-12-04)

`scripts/h7/coexistence_lab.py` executed the combined H7/EVPN preparation
off-device: **11/11 PASS**. Evidence:
[`../../manifests/h7/evidence/h7p-coexistence-lab.log`](../../manifests/h7/evidence/h7p-coexistence-lab.log).

- The shared runtime manifest is
  `package-version=10.7.1+edgeos3.0.1.e50-1`, `frr-version=10.7.1`,
  target profile `er-x-edgeos3.0.1-4.14.54-UBNT-mipsel`; it matches the
  EVPN package dependency exactly. The lifecycle hold tool is present
  (SHA-256 `e1367e43…`).
- The two pathspaces `h7` and `evpn0` have separate configs, run
  directories, PID/VTY sockets and BGP listeners (1179 and 1180; no
  vendor port 179). The configurations are distinct.
- Measured RSS: h7 41,536 kB, evpn0 34,836 kB, combined 76,372 kB. The
  combined plus a 30 MB margin (106,372 kB) fits inside the observed
  110,092 kB available on the ER-X, but physical simultaneous activation
  remains a gate, not an executed result. One runtime, two pathspaces;
  no second FRR copy.

## 11. Off-device ownership and lifecycle execution (2026-12-04)

`scripts/h7/runtime_ownership_lab.py` executed the ownership/lifecycle
contract off-device: **26/26 PASS**. Evidence:
[`../../manifests/h7/evidence/h7p-runtime-ownership-lab.log`](../../manifests/h7/evidence/h7p-runtime-ownership-lab.log).

The lab separates two concepts that must not be conflated:

| Concept | Result |
|---|---|
| **Shared binary distribution** | One runtime manifest/version (`10.7.1+edgeos3.0.1.e50-1`) and one `current` link resolving to `/usr/lib/edgeos-frr/10.7.1`; both consumer records carry the same version and prefix. |
| **Shared running daemon instances** | **Not supported.** Each consumer has its own pathspace (`h7`, `evpn0`), generated configuration, PID/VTY directories and BGP listener (1179/1180; no vendor 179). A duplicate `h7` activation is refused with `instance h7 is already active`. |

Lifecycle results:

- Both consumers held the shared runtime lock simultaneously; the
  exclusive package lock was blocked while they ran.
- A package transaction marker failed a new consumer closed
  (`package lifecycle operation is in progress (marker present)`).
- `--recover` refused while a consumer was active; with no consumer and
  a stale dead-PID marker, it removed the marker, after which a new
  consumer started and the lock was released cleanly.
- Measured RSS: `h7` 41,476 kB + `evpn0` 34,876 kB = 76,352 kB;
  combined plus a 30 MB margin = 107,072 kB, inside the observed
  110,092 kB ER-X `MemAvailable`. Physical simultaneous activation
  remains a gate, not an executed result.
- No consumer listener or PID remained at teardown.

The lab uses the image's x86 FRR 10.7.1 daemons behind the qualified
runtime layout and checks the runtime manifest as package identity; it
is an off-device contract execution, not a physical ER-X run. It does
not install a second FRR tree: the consumers use one runtime prefix and
two instances.

Coordination: the 26/26 result was sent to the active
`edgeos-vxlan`/`edgeos-evpn` session on 2026-12-04. No contract change
was requested; the EVPN dependency remains
`10.7.1+edgeos3.0.1.e50-1`.
