# 0.2.0 experimental installation guide

Status: **EXPERIMENTAL, RESEARCH-ONLY.** Do not install on a production
router. The reboot/startup path is unqualified and the stock-core
security residual is unwaived. This guide describes an isolated,
reversible experiment on the exact target.

## 1. Preconditions and identity checks

| Check | Required value |
|---|---|
| Board | ER-e50 (EdgeRouter X) |
| Firmware | `EdgeRouter.ER-e50.v3.0.1.5862409.250924.1407` |
| Kernel | `4.14.54-UBNT` |
| Module | 19,452 bytes, SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` |
| Free memory | At least 100 MB `MemAvailable` for the FRR layer; the native layer needs less but must respect the router's headroom |
| Production baseline | Captured read-only; no external recovery marker is active (see [D2 gate](../../phase-h7/d2-recovery-handoff.md)) |

Do not use this guide while an external recovery transaction (for
example the edgeos-vxlan D2 `RECOVERY_REQUIRED` state) is active. The
shared physical mutation wrapper fails closed in that state.

## 2. Build the candidate (not published)

The exact module is an external input to the builder. Build the
candidate into a private directory; do not commit the `.deb` files:

```sh
EDGEOS_SRV6_VERSION=0.2.0 \
EDGEOS_SRV6_BUILD_OUT="$TMPDIR/edgeos-srv6-0.2.0" \
EDGEOS_SRV6_MANIFEST="$TMPDIR/edgeos-srv6-0.2.0/package.json" \
  scripts/h6/build-package.sh
scripts/h6/validate-package.sh "$TMPDIR/edgeos-srv6-0.2.0"
```

The builder verifies the module size/hash, writes a deterministic
manifest and does not activate anything. The 0.2.0 candidate contains
the same native dataplane and userspace as the qualified 0.1.8 product;
the version change does not add a new kernel capability.

## 3. Native static installation

1. Capture the current production configuration hash and the vendor BGP
   listener state read-only. Establish an out-of-band recovery path.
2. Copy both packages to the router under a scratch path (not tmpfs).
3. Install the exact pair in one `dpkg` invocation, or the kmod first:

```sh
dpkg -i edgeos-srv6-kmod_0.2.0_mipsel.deb edgeos-srv6_0.2.0_all.deb
```

The packages verify the firmware/board/kernel, unpack the exact module
and install the templates, reconciler and commit hook. **Installation
does not load the module, create a SID, install a route or activate the
service.** The module is loaded only by `vyatta-srv6` during an
authorized reconcile.

4. Verify the installed identity without mutating state:

```sh
vyatta-srv6 module --json
vyatta-srv6 config --json
show srv6 status
```

`module --json` must report the expected size and SHA-256. A mismatch is
a stop condition; do not load the module.

5. Apply the native configuration from
   [`configuration.md`](configuration.md) in an isolated lab, then
   validate and reconcile. The owned boundary is installed before
   forwarding; the transactional reconciler refuses residue and rolls
   back a failed apply.

## 4. Optional FRR integration

The FRR layer is **not** part of the native package and is not required
for native static SIDs. If it is installed for an isolated experiment:

1. Install **one** shared `edgeos-frr-runtime` package
   (`10.7.1+edgeos3.0.1.e50-1`). Do not install a second FRR tree,
   `vtysh` or private daemon copy.
2. Give the consumer its own pathspace (`h7`), run/libstate directories,
   generated config and BGP listener. Do not share the vendor `bgpd` or
   `/etc/frr`.
3. Honor the runtime lifecycle lock/package transaction marker. Do not
   upgrade or remove the runtime while a consumer instance is running.
4. Start `mgmtd` first, then the remaining daemons sequentially with
   readiness checks; gate on `MemAvailable >= 100 MB` and load <= 2.0;
   install the local watchdog before the daemon set.
5. Install the owned boundary before any SID or service route becomes
   reachable, and withdraw the SID/route before removing the boundary.

The shared-runtime contract is
[`../../phase-h7/shared-frr-runtime.md`](../../phase-h7/shared-frr-runtime.md).
Physical simultaneous H7+EVPN activation remains an unexecuted gate.

## 5. Stop conditions

Stop and withdraw experiment state if any of the following occurs:

- module size/hash/`modinfo` mismatch;
- production configuration hash changes unexpectedly;
- the vendor BGP listener or management listener is lost;
- the boundary cannot be installed or verified before forwarding;
- memory falls below the measured running floor or the router becomes
  unmanageable;
- an external recovery marker appears;
- the configured service starts forwarding beyond the authorized
  destination/trust scope.

## 6. What this guide does not do

It does not authorize a permanent deployment, startup save, reboot,
kernel replacement, firmware change, security waiver or release. It
does not claim reboot persistence, production readiness or dynamic
global-table service forwarding.
