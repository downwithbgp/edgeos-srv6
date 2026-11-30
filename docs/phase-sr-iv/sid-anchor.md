# SR-IV SID route-anchor compatibility matrix

Status: **PARTIAL.** The exact vendor configuration does provide a dummy device, but the
dummy anchor was not exercised on 4.14.54. Route installation alone is not forwarding.

## Availability in the exact vendor configuration

| Item | Observed |
|---|---|
| Vendor `.config` | `CONFIG_DUMMY=m`, `CONFIG_VETH=m`, `CONFIG_MACVLAN=m`, `CONFIG_TUN=m` |
| Vendor defconfig | `CONFIG_DUMMY=m`, `CONFIG_VETH=m`, `CONFIG_MACVLAN=m` |
| Production rootfs | `dummy.ko` present (9,784 bytes); `veth.ko` present (8,528 bytes) and loaded |
| Production state | `dummy` is **not loaded**; no dummy interface exists |
| Malta reference config | `CONFIG_DUMMY=m`, `CONFIG_VETH=y` |
| Generic x86-64 reference config | `CONFIG_DUMMY=y`, `CONFIG_VETH=y` |

The production router was not modified to load `dummy.ko`; doing so is outside SR-IV.

## Anchor matrix

| Anchor | Vendor availability | Route type on 4.14.54 | Actual forwarding | State change / deletion / namespace recovery |
|---|---|---|---|---|
| `lo` | built-in | **UNREACHABLE** (promoted; stored `dst.error = -ENETUNREACH`) | **NO** | G10 tested; promotion persists |
| `eth0` | built-in | **UNICAST** | **YES** (Malta End.DT6 11/11) | not separately exercised |
| `veth` | module present and loaded | **UNICAST** in lifecycle topology | **YES** in lifecycle traffic path | namespace teardown and device removal PASS in lifecycle |
| `sr0` (dummy) | **available** as `dummy.ko`, not loaded | **NOT TESTED** | **NOT TESTED** | **NOT TESTED** |
| `macvlan` / `tun` | modules present | **NOT TESTED** | **NOT TESTED** | **NOT TESTED** |

## Interpretation

- Loopback is disqualified as a SID anchor on this kernel: the route is promoted to
  `unreachable`, and route installation does not imply forwarding.
- Ethernet is a working anchor for the tested dataplane, but it consumes a real interface
  and is not a neutral anchor.
- Veth works in the isolated lifecycle topology, but it is a lab construct, not a
  persistent vendor deployment anchor.
- Dummy is **available in the exact vendor configuration** but is not yet a qualified
  anchor. It must be tested on 4.14.54 for:
  1. unicast retention after installation;
  2. End.DT6 forwarding through a separate table-100 route;
  3. interface down/up, deletion, namespace teardown and route recovery.
- No test was performed in SR-IV because loading `dummy.ko` on the production router is not
  authorized, and the Malta dummy-anchor harness was not built. This is a precise blocker,
  not a pass.

## Consequence for FRR

FRR SID programming cannot rely on `sr0` until the dummy anchor is qualified. The loopback
anchor is known to be incompatible, and using a production Ethernet interface as a SID
anchor would change the deployment model. C3 therefore remains blocked on a dummy-anchor
test and on the FRR management runtime.
