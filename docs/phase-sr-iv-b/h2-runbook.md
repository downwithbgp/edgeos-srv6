# SR-IV-B H2 runbook

Status: **prepared, not authorized, not executed.** This runbook hardens the SR-IV procedure
without expanding its scope. It stops at the H2 authorization gate.

## Scope

One exact candidate (`25488f45...`), one insertion, one normal removal. No route
installation, no SRv6 traffic, no FRR, no persistent state, no automatic loading on reboot,
no interface or sysctl modification, no production BGP change and no firmware/bootloader
change.

## Preconditions

| Precondition | Requirement |
|---|---|
| Authorization | Separate written H2 authorization and maintenance window; none exists |
| Recovery | Verified configuration/firmware/stock-module package; independent local recovery path; TFTP host and physical power/console access |
| Candidate | `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes, exact vermagic |
| Baseline | Fresh invariant snapshot captured and hashed immediately before the window |
| Resources | `MemAvailable` ≥ 96 MB; rootfs free ≥ 100 MB; `/tmp` ≥ 64 MB; load < 6 |
| Observer | An independent observer confirms ordinary production connectivity throughout |
| Concurrency | No concurrent VXLAN, SADR or FRR production mutation; coordinate with the other qualification work |
| Module state | No `srv6_core` loaded; no seg6/seg6local routes; no persistent module install |

## Invariant versus dynamic baseline

| Invariant — abort on change | Dynamic — record, do not fail the baseline |
|---|---|
| Explicit IPv4/IPv6 routes and RPDB rules/tables | Neighbour/ND cache entries and ages |
| Configuration hash (`config.boot`) | Interface packet/byte counters |
| Interface admin/oper state and addresses | BGP uptime, timer values and learned-route churn within the existing policy |
| Firewall policy, rules and ruleset ordering | Kernel log timestamps and ordinary timer messages |
| Loaded module set (excluding the candidate) | CPU load and memory within the thresholds below |
| IPv6 forwarding and relevant sysctls | Firewall counter increments |
| BGP neighbour state (up/down) and control-plane configuration | Neighbour discovery and ARP/ND activity |

Unexpected route, RPDB, configuration, module, firewall or control-plane changes remain
abort conditions even if they look dynamic. The observer distinguishes production impact
from baseline noise.

## Procedure

1. Capture the fresh invariant snapshot and hashes.
2. Verify the candidate hash, size and vermagic.
3. Stage the module in RAM-backed storage (`/tmp` or `/dev/shm`), mode `0600`, and re-hash.
4. Load only `srv6_core` with `insmod`; do not install it under `/lib/modules`.
5. Verify registration, refcount 0, no routes/RPDB/interface/sysctl changes, no autoload or
   persistence, and a clean dmesg.
6. Observe for at least 300 seconds: dmesg, memory, load, BGP neighbour state, observer
   connectivity and ordinary forwarding.
7. Verify reference ownership; no route, lwtunnel state or namespace may pin the module.
8. Unload normally with `rmmod`; never force.
9. Verify the invariant snapshot is restored and dmesg is clean.
10. Remove temporary files; verify absence and no persistent module configuration.

## Error actions

| Event | Action |
|---|---|
| Insertion failure | Capture dmesg and the exact error; verify the module is absent; do not retry more than once; abort |
| Unexpected module reference | Do not force; inspect routes/lwtunnel/netns; if unresolved, leave loaded and recover per package; abort |
| Normal unload refusal | Do not force; capture refcount and route state; recover per package; abort |
| Kernel warning or Oops | Capture dmesg; unload if safe; abort; if the kernel is unstable, use local recovery |
| Management connectivity loss | Observer declares loss; use independent local console/power; do not rely on an SSH rollback script |
| Kernel deadlock or panic | Power-cycle/local recovery; TFTP recovery if boot fails; accept that an automated rollback cannot recover every shared-kernel fault |

No forced removal, no ABI bypass and no security waiver.

## Log preservation and cleanup

Before removing temporary files from the router, copy the experimental logs, dmesg, hashes
and observer record to private storage on Jayne. Then remove the RAM-backed module and
temporary logs, and verify absence. Do not commit production logs or recovery material.

## Owner physical actions — awaiting owner action

- Local power access and an independent wired management path.
- USB-TTL console at 57600 8N1 for e50.
- Recovery laptop with the portable TFTP package.
- Independent production-connectivity observer.
- Maintenance window and explicit H2 authorization.

## Distinction

A documented procedure is not a rehearsed restoration. No destructive rehearsal was
performed on the sole production router. Recovery readiness remains conditional on the
owner actions above and on the live recovery-documentation convention.
