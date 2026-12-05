# H8-IV Linux development baseline

## Source

| Item | Value |
|---|---|
| Tree | net-next (networking development tree) |
| Version | 7.4.0-rc5 |
| Commit | `d5cf954cebe4f175dfd834e1dc471a3aa203ec7d` |
| Snapshot | `https://git.kernel.org/pub/scm/linux/kernel/git/netdev/net-next.git/snapshot/net-next-d5cf954cebe4f175dfd834e1dc471a3aa203ec7d.tar.gz` |
| Fetched | 2026-12-05 |
| Local path | `/home/vadim/linux-devel/net-next` |
| Build path | `/home/vadim/linux-devel/build-net-next` (out of tree) |

The kernel tree is independent of the EdgeOS repository and of the frozen
vendor SRv6 module under `src/sr6/`. No EdgeOS or vendor-module file is patched
by this work.

## Configuration

x86_64 `defconfig` plus the networking options required by the regression
contract:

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
functional baseline because `pahole` is not installed on the build host.
`.config` SHA-256:
`b8f7b18d62e8262905921afdf6b1986f3eb41ef72977df9f23699fcf5690b581`.

## Toolchain and test environment

| Item | Value |
|---|---|
| Compiler | gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0 |
| Linker | GNU ld (GNU Binutils for Ubuntu) 2.42 |
| Make | GNU Make 4.3 |
| QEMU | 8.2.2 (Debian 1:8.2.2+ds-0ubuntu1.18) |
| iproute2 (host, for initramfs) | 6.1.0, libbpf 1.3.0 |
| Execution | QEMU/KVM x86_64, initramfs, console on ttyS0 |

The VM test environment is disposable and has no external network, no
Kubernetes and no FRR dependency. Conditions A and B are reproduced with
`ip netns`, veth pairs, dummy devices and SRv6 LWT routes only.

## Upstream survey (2026-12-05)

The purpose is to avoid duplicating an existing correction.

- `torvalds/linux` commit history for `net/ipv6/seg6_iptunnel.c` was inspected
  through the GitHub API. The newest change is `549484dd3e80` ("seg6: validate
  state in netfilter continuations", 2026-11-06). No merged change addresses
  SRv6 LWT encapsulation MTU failure, tunnel PMTU or ICMPv6 error relay.
- Patchwork project 399 ("Netdev + BPF") was queried for `seg6`, `srv6`,
  `lwtunnel` and `packet too big`, newest first. The newest pending seg6 work
  is the End.X PSP flavour series and an SRH `segments_left` out-of-bounds
  read fix (both 2026-12-02, state `new`); lwtunnel work concerns extack and
  GFP flags. No pending patch addresses the encapsulation-MTU or tunnel-PTB
  path.
- `lore.kernel.org` returned HTTP 403 (bot protection) from this host, so
  Patchwork and the commit history were used for the survey instead.
- The H8-III survey already rejected the merged dst_cache series
  (`c3812651b522`, `32dfd742f06a`) as the cause; that negative result is
  preserved.

## Reproduction status

The baseline build and the Conditions A/B reproduction are recorded in
`manifests/h8-iv/evidence/`. The baseline is expected to fail both conditions;
a baseline failure is a prerequisite for developing a correction, not a
regression.
