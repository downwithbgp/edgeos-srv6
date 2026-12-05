# SR-IV-B SID route-anchor qualification

Status: **PASS.** `dummy.ko` is a working dedicated SID route anchor on the legacy
4.14.54 reference: the End.DT6 route stays `unicast`, real traffic traverses the
table-100 forwarding path, and admin/removal/namespace transitions behave as required.
Loopback remains disqualified.

This was measured in a disposable Malta MIPS QEMU guest. No physical module was inserted,
no production router was touched, and `dummy.ko` was loaded only inside the reference
guest.

## Reference identity

| Item | Identity |
|---|---|
| Guest kernel | `Linux (none) 4.14.54 #1 SMP Mon Nov 30 20:59:54 UTC 2026 mips GNU/Linux` |
| `vmlinux` | `1148b496e71a3000d3b1a4b1f28ff5e8743ea7f3be491f67915bcb96da9a425d` |
| `ipv6.ko` | `064011ff7f89e50bc2f84c51c8d8c432d57f59a204bca309490f8bf23e29dbf5` |
| `srv6_core.ko` | `5f9348401174c9fddbb7b29d7accaa08573690dc2770e1a5582fa581b045b486` |
| `dummy.ko` | `10571649f754b131159c0e5e713e11b242650372facfbfcc567efa9d53b1c459` |
| Test initramfs | `138a4da7a700e5f2873b9c73910f6dcb2e69c92c8935a56b74ab8ce6d22e5bc4` |

`dummy.ko` is built from the same Malta tree as the running kernel (module version 1.0,
`rtnl-link-dummy`, vermagic `4.14.54 SMP mod_unload MIPS32_R2 32BIT`). The guest loads it
with `numdummies=0`; each test case creates its own `type dummy` device.

## Harness

- [`scripts/sr-iv-b/run-malta-anchor.sh`](../../scripts/sr-iv-b/run-malta-anchor.sh) builds
  the initramfs (reusing the Malta reference inputs) and boots QEMU Malta with a user-mode
  NIC for `eth0`.
- [`test/sr-iv-b/sid-anchor-init`](../../test/sr-iv-b/sid-anchor-init) mounts the guest,
  loads `ipv6.ko`, `srv6_core.ko` and `dummy.ko`, and runs the matrix.
- [`test/sr-iv-b/sid-anchor.sh`](../../test/sr-iv-b/sid-anchor.sh) builds one topology per
  anchor and records every step.

Topology, with the same SID and table-100 path for every anchor:

```
src --- veth --- rt: SID/128 seg6local End.DT6 table 100 dev ANCHOR
                  table 100: SERVICE/128 dev out0
rt --- veth --- dst: SERVICE/128 listener
```

The source sends a 128-byte UDP datagram to `2001:db8:100::1` encapsulated to
`2001:db8:ffff::10`; the router namespace decapsulates it via the SID route and forwards it
through table 100. The receiver proves actual forwarding, not just route installation.

## Matrix

| Anchor | Installed route | End.DT6 forwarding | Admin down | Admin up | Interface removal | Namespace teardown |
|---|---|---|---|---|---|---|
| `sr0` (`dummy`) | `unicast`, `dev sr0` | **YES** — 128 bytes received | route removed, forwarding stops | reinstall → forwarding yes | `ip link del sr0` discards route; recreate/reinstall → yes | refs 2 → 0 |
| `anc0` (veth) | `unicast`, `dev anc0` | **YES** — 128 bytes received | route removed, forwarding stops | reinstall → forwarding yes | `ip link del anc0` discards route; recreate/reinstall → yes | refs 2 → 0 |
| `eth0` (Ethernet) | `unicast`, `dev eth0` | **YES** — 128 bytes received | route removed, forwarding stops | reinstall → forwarding yes | moved out of the router namespace, route discarded; moved back/reinstall → yes | refs 2 → 0; eth0 returned to root |
| `lo` (loopback) | **`unreachable`**, `error 4294967168` (`-ENETUNREACH`) | **NO** — receiver timeout | route removed, forwarding stops | reinstall → still no | not applicable (loopback is not removable) | refs 2 → 0 |

Raw route lines from the run:

```
dummy:  2001:db8:ffff::10  encap seg6local action End.DT6 table 100 dev sr0 metric 1024 pref medium
veth:   2001:db8:ffff::10  encap seg6local action End.DT6 table 100 dev anc0 metric 1024 pref medium
eth0:   2001:db8:ffff::10  encap seg6local action End.DT6 table 100 dev eth0 metric 1024 pref medium
lo:     unreachable 2001:db8:ffff::10  encap seg6local action End.DT6 table 100 dev lo metric 1024 error 4294967168 pref medium
```

Administrative down removed the SID route for every anchor; the forwarding test then timed
out. After administrative up the test re-installed the route when it was absent and the
forwarding test passed; the test does not separately assert whether the kernel auto-restored
the route. Deleting the dummy or veth device, or moving `eth0` out of the namespace,
discarded the route (the printed route line was empty); recreating the anchor and
reinstalling the route restored forwarding. The admin-down case is the explicit
forwarding-stops control.

In every case the SID route is anchored on the named device, while the actual End.DT6
output is selected by table 100 (`dev out0`). The anchor does not need to carry the
forwarded packet; it only anchors the local SID route. This is the dedicated-anchor model
needed to avoid consuming a production Ethernet interface.

After each case's namespaces were deleted, the `srv6_core` reference count fell from 2 to
0, the module and `dummy` unloaded, and the guest reported no `BUG:`, `Oops`, `WARNING:`,
lockdep, refcount or use-after-free diagnostics.

## Notes

- The vendor iproute2 in the reference image rejects `ip link add ... type veth peer
  name ...` ("Garbage instead of arguments"). The harness detected this, created pairs with
  `ip link add type veth` and renamed `veth0`/`veth1`. This is a userspace limitation of the
  reference image, not a kernel finding; the veth devices and dataplane behaved normally.
- The Ethernet row used a `user`-mode QEMU NIC, so no host network or privilege was needed.
- `dummy.ko` must **not** be loaded on the production router. The production qualification
  remains insertion-only and route-free; the dummy anchor is a candidate for a later,
  separately authorized deployment decision.
- The loopback result confirms the earlier SR-IV finding: a SID route on `lo` is promoted
  to `unreachable` and never forwards.

Evidence: [`manifests/sr-iv-b/evidence/malta-anchor.log`](../../manifests/sr-iv-b/evidence/malta-anchor.log).

## Consequence for B3

A `dummy` device qualifies as the SID anchor for classic table-based End.DT6 on 4.14.54.
B3 can configure the SID through the working FRR vtysh/mgmtd runtime with a dummy anchor,
without relying on loopback or a production Ethernet interface.
