# Phase SR-IV-B design

## 1. Branch and publication

Work on `sr-iv-b/h2-readiness` from `8717a03`, with a draft pull request against `main`
that includes the qualified SR-I through SR-IV history. Commits are logically separated;
no force push, merge, release, tag or binary publication. Private recovery material stays
outside Git.

## 2. Recovery preparation

The official UISP/HubSpot article API is the documentation source of record. The manual
TFTP procedure uses console access, `eth0`, 57600 8N1 for e50, the article's documented
example workstation/router addresses (recorded in the private runbook), bootloader option 1,
and the exact e50 recovery image. The installed bootloader is U-Boot 1.1.3
`e50_002_4c817`; the official changelog says bootloader 002 added TFTP recovery support.

The offline package is a private directory on Jayne, copyable to removable media, with:

- the exact 3.0.1 upgrade image and both e50 recovery images;
- the configuration backup and commands;
- the custom extension packages;
- a self-contained TFTP server and serial-console instructions;
- hashes, an integrity-verification script and a recovery runbook.

The public record contains only the sanitized procedure and the official example addresses.

## 3. Allocation-failure qualification

Previous `failslab` probability/times attempts did not trigger because they depended on
global `should_fail()` sampling and did not target the allocating task. SR-IV-B uses the
Linux 4.14 `/proc/<pid>/fail-nth` mechanism, which makes the Nth `should_fail()` call in a
specific task fail regardless of probability/times. A small helper performs the targeted
syscall after arming `fail-nth`:

- `socketpair()` positive control, using the documented example;
- `finit_module()` for module-loading allocation failures;
- an rtnetlink `RTM_NEWROUTE` seg6local construction for route-state failures.

The helper pre-opens files and pre-builds netlink messages before arming `fail-nth`, so
unrelated shell/startup allocations do not consume the intended fault. A systematic loop
walks N until the injector reports no injected fault. Evidence separates generic module
loader failures (dmesg `load_module`) from SRv6 implementation failures
(`srv6_init`, `seg6_iptunnel_init`, `seg6_local_init`), verifies no partial registration
survives, verifies a normal retry succeeds, and restores all injector state.

## 4. Candidate refresh

The implementation is unchanged, so the candidate remains `25488f45...`. The vendor module
is rebuilt byte-for-byte; existing KASAN, debug, netfilter and Malta kernels are rebuilt
against the frozen source and the existing functional, isolation, lifecycle, netfilter and
MIPS forwarding suites are rerun. Each result records the source commit, kernel config and
module hash.

## 5. Insertion security scope

Insertion registers only the SEG6 and SEG6LOCAL lwtunnel operations. They are global
handlers reachable by privileged rtnetlink route construction in any network namespace; no
packet path changes until a route is installed. The insertion-only test verifies no routes,
interfaces, RPDB rules, persistent configuration or sysctl changes. Namespace-scoped
capabilities limit route construction to that namespace, but the shared kernel code and a
shared-kernel fault are not isolated. The stock validator residual is pre-existing and is
not exercised without SRv6 routes/traffic.

## 6. FRR runtime

Start `mgmtd` first, create the package pathspace/run directories, then start zebra and
staticd with the integrated configuration and ZAPI socket. Prove daemon registration, a
northbound transaction, the running datastore and an ordinary static route in the kernel
before any SRv6 configuration. Capture the exact daemon error/socket/datastore state on
failure; do not modify FRR SRv6 code before ordinary management works.

## 7. SID anchor and active forwarding

Test `dummy.ko` in the legacy reference only. The matrix uses the same SID and table-100
forwarding path for loopback, Ethernet, veth and dummy, and measures route type, forwarding,
admin down/up, deletion, recovery and namespace teardown. Active-forwarding firewall tests
use discriminating positive controls and packet/byte counters; pre-hook drops are reported
separately from policy drops. Active-forwarding eligibility remains separate from H2
insertion eligibility.
