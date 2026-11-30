# SR-II runtime qualification

Status: isolated off-device qualification. This is not MIPS or production-router
qualification.

## 1. Environment A — legacy 4.14.54 reference

| Item | Value |
|---|---|
| Kernel | Linux 4.14.54, x86-64, built on Jayne |
| Config | `IPV6=m`, `IPV6_SEG6_LWTUNNEL=n`, `IPV6_SEG6_HMAC=n`, `LWTUNNEL=y`, `DST_CACHE=y`, `MODVERSIONS=n`, `MODULE_SIG=n`, `MODULE_UNLOAD=y`, `NET_NS=y`, `VETH=y`, `DUMMY=y`, `FILE_LOCKING=y`, `POSIX_TIMERS=y` |
| Kernel image SHA-256 | `595fb051e7b63e4a287c96585c93d51c9427cb93682b839d9390ea0918bf0efd` |
| Kernel config SHA-256 | `b40cbb274298672ddd663c7354fbe231f5a4a39830a41e366841911e19bdaf09` |
| Module | `srv6_core.ko`, SHA-256 `44c0e70bfdf140f1fe70a61472601698eb115961f059cfdd7bb2fde347ab97b5` |
| Initramfs | `initramfs-a.cpio.gz`, SHA-256 `33aba2973be35bc6a5ea43ffcb6038eeac7280187745f4d0b503caf6d526584e` |
| Boot | QEMU 8.2.2, KVM, 2 vCPU, 1 GiB RAM, `console=ttyS0` |
| Test log | `qemu-a-15.log`, SHA-256 `60bdb5ed6515a0875e0a317ca4257a47b25b9c726ddd290a66ab08997970d449` |

The guest is a **semantic reference**, not an EdgeOS build. It uses the vendor-equivalent
IPv6 configuration (SRv6 data plane disabled, lwtunnel/dst_cache enabled, no module
versioning or signatures) and an unmodified upstream 4.14.54 `ipv6.ko`.

The test initramfs contains a static `udp6` sender/receiver, a static AF_PACKET SRH
observer (`sniff6`), busybox, iproute2's `ip`, and `ipv6.ko` + `srv6_core.ko`.

## 2. Negative controls

With only `ipv6.ko` loaded:

```
PASS negative: seg6local route rejected without the module:
  Error: lwt encapsulation type not supported.
PASS negative: seg6 encap route rejected without the module:
  Error: lwt encapsulation type not supported.
```

This establishes that the positive tests require the standalone module and that the stock
kernel does not silently satisfy the route installation.

## 3. Legacy suite result

**19 PASS, 0 FAIL, 0 SKIP** (`SRII_RESULT pass=19 fail=0 skip=0`).

| Test | Result | Evidence |
|---|---|---|
| Duplicate module registration rejected | PASS | `insmod ... File exists` |
| Native IPv6 forwarding control | PASS | `ping6` through router, no SRv6 route |
| End.DT6 SID installation | PASS | route add accepted; no error |
| SEG6 encapsulation route installation | PASS | route add accepted |
| UDP delivery through End.DT6 | PASS | receiver got `RECEIVED 10 bytes` |
| Outer SRH capture | PASS | `nexthdr=43`, SRH type 4, segment `2001:db8:100::1`, `segments_left=0` |
| Route lookup reports `seg6` | PASS | `ip -6 route get` |
| End / End.X / End.T / End.DX6 / End.DX4 installation | PASS (installation only) | five `ip route add` calls succeeded |
| Table 200 isolation from table 100 | PASS | `unreachable` in table 200; receiver timed out |
| Table 200 route present | PASS | `ip route show table 200` |
| `rmmod` with active SRv6 routes | PASS (refused) | `Resource temporarily unavailable` |
| `rmmod` after route cleanup | PASS | module unloaded |
| Repeated insmod/rmmod | PASS | both succeeded |
| Route-replacement stress loop | PASS | 20 replacements + 10 pings, no crash |

The installation-only tests do not prove forwarding semantics for End, End.X, End.T,
End.DX6 or End.DX4. They only prove that the vendor action table accepts the UAPI
attributes and that the SID route installs.

## 4. Packet-level observation

The captured outer packet:

```
SNIFF_IPV6 nexthdr=43 payload_len=82
SNIFF_SRH type=4 hdrlen=2 first=0 segments_left=0 nseg=1
SNIFF_SEG[0]=2001:db8:100::1
```

This confirms encapsulation with an IPv6 Routing Header and the expected SID. The inner
UDP payload was received on the far side.

## 5. Environment B — contemporary Linux native reference

A native SRv6 smoke test was run in isolated host network namespaces on Linux 6.8
(`CONFIG_IPV6_SEG6_LWTUNNEL=y`):

```
PASS modern-native: native End.DT6 UDP delivery
PASS modern-native: native encap route lookup
MODERN_NATIVE_RESULT pass=2 fail=0
```

This establishes a contemporary native reference fixture. It is **not** legacy<->modern
interoperability: the guest and host were not connected in this phase.

## 6. Not tested / blocked

| Item | Status | Reason |
|---|---|---|
| Legacy <-> modern packet interoperability | BLOCKED | No connected two-node legacy/modern harness in this phase |
| Netfilter traversal / firewall enforcement | BLOCKED | No SRv6 hooks in 4.14.54; no ip6tables/nft runtime fixture built |
| FRR F1/F2/F3 | BLOCKED | No x86 FRR 10.7.1 runtime built/attached to the guest |
| MIPS runtime | BLOCKED | No MT7621 QEMU machine model; vendor kernel is not a Malta image; no hardware |
| KASAN/lockdep/kmemleak | NOT TESTED | Production-reference kernel built without instrumentation |
| End.DX2, End.B6, multi-segment chains | NOT TESTED | No packet fixture in this phase |
| PMTUD, hop-limit, traffic-class, ICMPv6 errors | NOT TESTED | No dedicated fixture |
| Namespace teardown under traffic, device removal | NOT TESTED | No fault-injection/teardown fixture |
| Partial initialization failure | NOT TESTED | No fault-injection build |

## 7. Reproduce

```sh
# Build kernel environment A from the committed config
KERNEL_SOURCE=/path/to/linux-4.14.54 \
OUT=.work/sr-ii/linux-4.14.54 \
scripts/sr-ii/build-kernel-a.sh

# Build the module
KERNEL_TREE=.work/sr-ii/linux-4.14.54 \
OUT=.work/sr-ii/module-x86 ARCH=x86_64 \
scripts/sr-ii/build-module.sh

# Build the initramfs
KERNEL_TREE=.work/sr-ii/linux-4.14.54 \
MODULE_KO=.work/sr-ii/module-x86/srv6_core.ko \
OUT=.work/sr-ii/initramfs-a \
scripts/sr-ii/build-initramfs.sh

# Boot (KVM requires root or kvm-group membership on Jayne)
QEMU_USE_SUDO=1 scripts/sr-ii/run-qemu.sh   # or run the qemu line below as root
sudo qemu-system-x86_64 -enable-kvm -machine pc -cpu host -smp 2 -m 1024 \
  -nographic -no-reboot \
  -kernel .work/sr-ii/linux-4.14.54/arch/x86/boot/bzImage \
  -initrd .work/sr-ii/initramfs-a.cpio.gz \
  -append 'console=ttyS0 panic=-1 loglevel=7'
```

The exact kernel config used for the recorded run is in
`manifests/sr-ii/kernel-config-a.txt`; the full QEMU log is
`manifests/sr-ii/evidence/qemu-a-15.log`.
