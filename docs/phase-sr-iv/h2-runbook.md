# SR-IV H2 experiment runbook

Status: **prepared, not authorized, not executed.** This runbook stops at the H2
authorization gate. It is not an instruction to run the experiment.

## Scope and prohibitions

The only intended mutation is temporary loading of the frozen standalone module from
RAM-backed storage, followed by a normal unload. The experiment must not:

- install routes, SRv6 SIDs or lwtunnel state;
- send SRv6 traffic;
- modify interfaces, addresses, sysctls or the firewall;
- change production BGP or start/stop FRR;
- install the module persistently or enable autoload after reboot;
- force-load or force-unload the module;
- modify firmware, bootloader or boot configuration;
- reboot the router.

## Preconditions

| Precondition | Threshold / check |
|---|---|
| Authorization | Separate written H2 authorization and maintenance window; no authorization exists in SR-IV |
| Recovery package | Configuration and firmware hashes verified; independent local recovery path established; TFTP host ready; physical power/console access available |
| Fresh baseline | Routes, RPDB, sysctls, BGP and firewall captured and hashed immediately before the experiment |
| Production stability | 2 IPv4 BGP neighbors, 1 established; no config commit or topology change during the window |
| Candidate | SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`; vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`; 19,452 bytes |
| Module state | No `srv6_core` loaded; no seg6/seg6local routes; no experimental module installed |
| Memory | `MemAvailable` ≥ 96 MB (baseline 128 MB) |
| Storage | Root filesystem free ≥ 100 MB (baseline 124 MB); `/tmp` free ≥ 64 MB (baseline 123 MB) |
| Load | 1-minute load average < 6 (baseline 1.3–2.5); abort if sustained > 8 |
| Management | Independent wired management path and local power access confirmed |

## Procedure

1. **Verify the production baseline.** Re-capture and hash routes, RPDB, sysctls, BGP,
   VXLAN, firewall counters and memory. Compare with the private baseline. Abort on any
   unexpected difference.
2. **Verify the candidate.** Recompute the module SHA-256 and read `vermagic`; confirm the
   size and ABI identity against `manifests/sr-iv/candidate.json`. Abort on mismatch.
3. **Stage in RAM.** Copy the module to a RAM-backed path (`/tmp` or `/dev/shm`), mode
   `0600`, and recompute the hash there. Do not install it under `/lib/modules`.
4. **Load only the standalone module.** `insmod /tmp/srv6_core.ko`. Do not load any other
   experimental module.
5. **Verify registration and absence of side effects.** Check `/proc/modules` (refcount 0),
   `dmesg` (no `WARN`, `BUG`, `Oops`, `KASAN`), `ip -6 route show table all` (unchanged),
   forwarding sysctls (unchanged), interface list (unchanged), and confirm no autoload or
   persistence entry was created.
6. **Observe.** For at least 300 seconds, sample `dmesg`, `MemAvailable`, load, BGP
   neighbor state, management reachability and ordinary production forwarding every
   10–30 seconds. Do not generate SRv6 traffic.
7. **Verify reference ownership.** `/proc/modules` refcount must be 0; no route, lwtunnel
   state or namespace may pin the module.
8. **Unload normally.** `rmmod srv6_core`. Never use `rmmod -f` or a forced removal.
9. **Verify restoration.** Re-check routes, RPDB, sysctls, BGP, VXLAN, firewall counters,
   memory and `dmesg`. The production baseline must match the pre-experiment snapshot.
10. **Clean up.** Remove the temporary module file and any temporary logs; verify the file
    is absent and no module persists after a future reboot.

## Abort conditions

Abort immediately, unload if safe, and recover if any of the following occurs:

- any `WARN`, `BUG`, `Oops`, `KASAN` finding, lockdep splat, refcount warning or hung task;
- unexpected module refcount, route, lwtunnel state, sysctl, netdevice or firewall change;
- BGP neighbor loss, management loss, or degraded ordinary production forwarding;
- `MemAvailable` below 96 MB, sustained load above 8, or storage exhaustion;
- any need to force unload or any sign that the module cannot be removed normally;
- any production impact that cannot be explained and reversed within the window.

A shared-kernel panic or deadlock may not be recoverable remotely. Do not claim that
namespace isolation or an automated rollback script protects against that case.

## Cleanup verification

The experiment is complete only when:

- `srv6_core` is absent from `/proc/modules`;
- routes, RPDB, sysctls, interfaces, BGP, VXLAN and firewall counters match the baseline;
- no temporary module or log file remains on the router;
- no persistent module-loading or autoload configuration exists;
- `dmesg` contains no new kernel-safety finding;
- memory and load have returned to the baseline range.

## Recovery limitations

A documented TFTP procedure is not a rehearsed restoration. The live Ubiquiti article
could not be retrieved from this host, and no destructive rehearsal was performed on the
sole production router. Recovery readiness is **PARTIAL**; H2 remains **BLOCKED**.
