# SR-III-B executed results

This is the execution report for branch `sr-iii-b/gate-closure-execution`, baseline
`978464ab0034f4994c247a858ce7e419096ddfc5`. It records actual runtime results, not
source inspection or test-script existence.

## 1. Exact candidate builds

Fresh builds from the committed source:

| Target | SHA-256 | Identity |
|---|---|---|
| vendor MIPS `srv6_core.ko` | `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` | `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`, 41 imports |
| x86 legacy `srv6_core.ko` | `44c0e70bfdf140f1fe70a61472601698eb115961f059cfdd7bb2fde347ab97b5` | `4.14.54 SMP mod_unload` |
| x86 KASAN `srv6_core.ko` | `433e003b3ea5a4a05e1a6de5febbb070edab0133684eab35d7655cd4b7c5b1e5` | `4.14.54 SMP mod_unload` |
| x86 debug `srv6_core.ko` | `6d5465964568927c9fff26bfb3e69fe2224310473a5b8c2338d0f6b4c4d9aed4` | `4.14.54 SMP mod_unload` |
| x86 netfilter `srv6_core.ko` | `163523ef102073d2d9b5ad70abb48b39f7fae8affd37b5f930563cf37664cbe1` | `4.14.54 SMP mod_unload` |

The fresh MIPS build is byte-identical to the SR-II artifact, so the vendor ABI artifact
equivalence is explicit rather than assumed. The x86 hashes differ from SR-III because
the output/build path differs; source, vermagic and imports are recorded.

The vendor MIPS tree is `/home/vadim/kernel_e50_v3rc9/kernel/kernel`; its
`ipv6.ko` is `303d9c0f…`, `.config` `c2008b1d…`, `Module.symvers` `b792b855…`.

## 2. Isolation suite

Executed under KASAN in the five-node legacy topology:
`manifests/sr-iii-b/evidence/qemu-isolation-kasan.log`
(SHA-256 `b60f398cd69bb8da2724f0b2446b06428fcc1acf3f404a6434ea9ebaec6632e4`).

```
SRIII_isolation_RESULT pass=7 fail=2 skip=0
```

Passed: empty service table did not fall back to main; table 401 delivered while
table 402 was unreachable; withdrawal stopped delivery; identical SIDs in independent
namespaces; namespace teardown.

Failed:

- `FAIL: service route re-add failed to restore delivery` — the table-401 route was
  present after re-add, but the service did not receive the packet. Root cause is not
  yet separated between stale destination/neighbour state and module behavior.
- `FAIL: nonmatching inner source unexpectedly delivered` — the test did **not** pin
  the source address, and the default source may have been the `::3` address that has a
  matching route. The delivery therefore does not by itself prove a module defect; the
  result is recorded as an unresolved harness/behavior finding.

G6 is **FAIL** because the route re-add failure is an actual delivery failure. The
source-dependent assertion is not used as proof of module behavior until it is rerun
with an explicit nonmatching source.

## 3. Netfilter traversal and boundary

Executed on the netfilter kernel; log:
`manifests/sr-iii-b/evidence/qemu-netfilter.log`
(SHA-256 `6c9ec9bc93180aa903b53ce20113d3adcdca57c452219d8767d1c0da4c528c6b`).

```
SRIII_netfilter_RESULT pass=9 fail=0 skip=0
COUNTER outer_input=0 outer_forward=0 inner_forward=1
COUNTER outer_prerouting=1
```

Measured behavior:

- Outer SRv6 local-SID packets are visible in mangle PREROUTING (counter 1).
- The `FORWARD -d 2001:db8:ffff::/48` counter is vacuous because that prefix is local
  on r2; `outer_forward=0` is not used as proof of a forwarding-path bypass.
- The INPUT counter returned 0; INPUT/FORWARD are not used as the boundary.
- PREROUTING DROP prevents service delivery.
- PREROUTING locator-prefix allow/drop works for a valid vs unauthorized SID.
- Decapsulated inner traffic is visible in FORWARD and FORWARD DROP prevents delivery.
- Explicit allow rules under a fail-closed policy delivered the allowed path.

This supports a **restricted PREROUTING boundary model**, not a claim that ordinary
INPUT/FORWARD rules enforce SRv6 policy. SRH-less packets to local service SIDs and
nftables-specific enforcement were not tested. G8 is **PASS for the restricted
PREROUTING model**; the INPUT/FORWARD observation is a deployment constraint, not a
claim that no other hook can be found.

## 4. Stock networking regression

KASAN guest: `manifests/sr-iii-b/evidence/qemu-regression-kasan.log`
(SHA-256 `3fc74beb1c0c96d22cb599575b5fced0cdd384c5ed04047749ff1b9fe32c4dbf`).

```
SRIII_regression_RESULT pass=3 fail=0 skip=2
```

Ordinary IPv6 and IPv4 neighbor/ICMP paths passed; oversize IPv6 datagram path passed.
VXLAN link creation returned `RTNETLINK answers: Operation not supported`; ip6tables was
absent in this profile. G11 is **PASS for the tested subset** (IPv4/IPv6/ND/oversize);
VXLAN and full firewall regression remain NOT TESTED subgates.

## 5. Generic MIPS Malta runtime

Built a separate little-endian MIPS32r2 Malta kernel and module:

| Artifact | SHA-256 |
|---|---|
| `vmlinux` | `1148b496e71a3000d3b1a4b1f28ff5e8743ea7f3be491f67915bcb96da9a425d` |
| Malta `srv6_core.ko` | `5f9348401174c9fddbb7b29d7accaa08573690dc2770e1a5582fa581b045b486` |
| static MIPS iproute2 | `61c953a28781beaa9037654701333d17c7800333eb9455022938e38cb15e2c06` |
| static MIPS BusyBox | `738509f96c0f95b5d495bf2bfb15d32233a35b6134399b231dbb3fd0b6ed121c` |
| Malta initramfs with iproute2 | `2dff0db0e3ad94e96b77af5faa54b460f20f8b43bb3fd083bf6f0adb1e8f2b22` |

Runtime log: `manifests/sr-iii-b/evidence/qemu-malta-3.log`
(SHA-256 `f7dfc726987eae17c9b6c96350b6972d35d1c7b947bca1ae9ad5711604cf7305`).

Observed:

- `MALTA_BOOT Linux ... 4.14.54 ... mips GNU/Linux`.
- e1000 link up; IPv4 `10.0.2.15/24`; ping to `10.0.2.2` succeeded.
- `ipv6.ko` and `srv6_core.ko` loaded.
- IPv6 address `2001:db8:aa::1/64` configured.
- End.X SEG6LOCAL route accepted.
- End.DT6 route appeared as
  `unreachable 2001:db8:ffff::10 encap seg6local action End.DT6 table 100 dev lo ... error 4294967168`;
  route installation is therefore not qualified.
- No packet forwarding through the Malta module was executed.

G10 is **BLOCKED**: boot/network/module and End.X route installation pass, but the
End.DT6 route installation is a FAIL (shown unreachable/error) and forwarding is NOT
TESTED. This is not MT7621 qualification.

## 6. FRR 10.7.1 F1/F2

Exact qualified MIPS package:
`edgeos-frr-runtime_10.7.1+edgeos3.0.1.e50-1_mipsel.deb`,
SHA-256 `565fb7d664495d9558e81cd27b48dec05b4d909219d0fb70ceb72edcc10ac8bf`,
FRR commit `f8c0b08dcb0c78f9e42b9b86ae70b049e4e617c1`, glibc max required 2.19.

The package plus glibc 2.24 runtime was booted on the Malta guest. Log:
`manifests/sr-iii-b/evidence/qemu-malta-frr-6.log`
(SHA-256 `de33af7b43c4d436472acfd08ab860ee82328a8dc1bfc38353f7bf1c8728c822`).

Observed:

- `zebra` and `staticd` processes start.
- `vtysh` works and reports locator `MAIN` `2001:db8:ffff::/48` **Up**.
- `show segment-routing srv6 sid` is empty.
- No SID route is installed (`ip -6 route show` has no SID).
- zebra logs repeated northbound notifications for `/frr-interface:lib/interface[name="eth0"]/state`
  with `generic error` and `BE-client ... closed connection`.

The exact FRR config used is committed under
`manifests/sr-iii-b/evidence/frr-config/`; it contains the locator and a static `uDT6`
SID. `staticd` starts but the SID table remains empty; zebra also logs northbound
interface-state notification errors. F1/F2 are not demonstrated. G9 is **BLOCKED** at
the FRR-daemon/northbound configuration path, not at package availability.

## 7. Not executed

- Connected legacy/modern interoperability (G5): NOT TESTED. No connected topology was
  attempted in this phase.
- Strategy B prototype and A/B comparison: NOT TESTED. No vendor `ipv6.ko` was rebuilt
  or substituted.
- Lifecycle/concurrency/fault injection expansion (G7): NOT TESTED; only the prior
  registration/rollback/refcount/repeated-load suite was run.
- SRH-less local-SID netfilter policy: NOT TESTED.
- MT7621 physical runtime: NOT TESTED; unauthorized.

## 8. Resource and environment

Jayne: 20 CPUs, 49.8 GB RAM, ~177 GB free at start. QEMU 8.2.2/KVM. MIPS builds used
`lochnair/debian-crossenv:mipsel` (GCC 6.3.0-18 cross1, binutils 2.28, glibc 2.24).
No production ER-X or physical hardware access was used.
