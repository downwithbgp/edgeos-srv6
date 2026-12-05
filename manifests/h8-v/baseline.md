# H8-V target trees and baseline

## EdgeOS evidence

| Item | Value |
|---|---|
| EdgeOS evidence HEAD | `bf716a1` |
| Branch | `sr-iv-b/h2-readiness` |
| Draft PR | #1 (open, draft) |

## Linux trees

| Item | Value |
|---|---|
| Development baseline | net-next `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d`, imported as local snapshot commit `02c5f0a67` |
| Intended target | net `e9d78fc6741ac06d438cf64e314c28e57014432a`, Linux 7.4.0-rc5 |
| Local baseline path | `/home/vadim/linux-devel/net-next` |
| Independent target snapshot | `/home/vadim/linux-devel/net-target` |
| Helper source | `/home/vadim/edgeos-srv6/scripts/h8/` |
| Kernel development tree | `/home/vadim/linux-devel/net-next` (branch `h8v-a` for the submission candidate; `h8v` for the experimental full series) |
| Patch output | `/home/vadim/linux-devel/patches-h8v-a3/` (A-only submission); `/home/vadim/linux-devel/patches-h8v/` (experimental full series) |
| Config SHA-256 | `b8f7b18d62e8262905921afdf6b1986f3eb41ef72977df9f23699fcf5690b581` |

The development tree and the target snapshot are outside the EdgeOS
repository and the frozen vendor SRv6 module.  No EdgeOS or vendor-module
file is patched by this work.

## Configuration

x86_64 `defconfig` plus:

```
CONFIG_NET_NS=y
CONFIG_VETH=y
CONFIG_DUMMY=y
CONFIG_NET_VRF=y
CONFIG_NET_L3_MASTER_DEV=y
CONFIG_IP_ADVANCED_ROUTER=y
CONFIG_IP_MULTIPLE_TABLES=y
CONFIG_IPV6=y
CONFIG_IPV6_MULTIPLE_TABLES=y
CONFIG_IPV6_SUBTREES=y
CONFIG_IPV6_SEG6_LWTUNNEL=y
CONFIG_IPV6_SEG6_HMAC=y
CONFIG_IPV6_SEG6_BPF=y
CONFIG_IKCONFIG=y
CONFIG_IKCONFIG_PROC=y
CONFIG_DEVTMPFS=y
CONFIG_DEVTMPFS_MOUNT=y
CONFIG_PACKET=y
```

`CONFIG_DEBUG_INFO` and `CONFIG_DEBUG_INFO_BTF` are disabled for the
functional builds because `pahole` is not installed.

## Toolchain and test environment

| Item | Value |
|---|---|
| Compiler | gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0 |
| Linker | GNU ld (GNU Binutils for Ubuntu) 2.42 |
| QEMU | 8.2.2 (Debian 1:8.2.2+ds-0ubuntu1.18), KVM |
| iproute2 in test VM | iproute2-next 7.3.0, libbpf 1.5.0 |
| Test rootfs | Debian trixie userland, disposable initramfs |
| Execution | QEMU/KVM x86_64, initramfs, console on ttyS0 |

The VM has no external network, no Kubernetes and no FRR dependency; the
topology uses netns, veth pairs and SRv6 LWT routes only.  The test VM is
disposable.

## Historical sources

- Linux v4.10 source snapshot, inspected for the introducing commit
  `6c8702c60b88` and for the absence of the two corrections.  The v4.10
  kernel image built with the current toolchain did not reach the console;
  that execution attempt is recorded as a limitation, not as evidence.
- Linux v6.1 source snapshot, built and executed in the same disposable VM.
  Both defects reproduce there.
