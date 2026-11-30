# SR-IV read-only production baseline

Status: **COMPLETE (read-only).** No router configuration, module state, firmware or
boot configuration was changed. Exact addresses, topology, configuration and serial
identifiers are stored privately; this record is sanitized.

## Target identity

| Item | Value |
|---|---|
| Model | Ubiquiti ER-e50 (EdgeRouter X) |
| Firmware | EdgeOS 3.0.1, build 5862409 |
| Running image | `v3.0.1.5862409.250924.1407` (only installed image, default boot) |
| Kernel | Linux `4.14.54-UBNT`, built 2025-09-24 |
| Compiler | GCC 6.3.0 20170516 (Debian 6.3.0-18) |
| Architecture | MIPS32r2, little-endian |
| Bootloader | U-Boot 1.1.3, UBNT build `e50_002_4c817` (May 2019) |
| MTD layout | Bootloader, Config, eeprom, Kernel1, Kernel2, RootFS |

## Module and ABI state

- 470 kernel modules present under `/lib/modules/4.14.54-UBNT`.
- Stock `ipv6.ko` SHA-256: `0582c0783289e83e46b1f59f286bb1ed89e9a755b9224cc792b98175cce4e8c9`,
  matching the SR-I manifest.
- `ipv6` and `vxlan` are loaded; no experimental `srv6_core` module is loaded.
- No module was inserted, removed or replaced during this baseline.

## Resource state

| Resource | Observed |
|---|---|
| Memory | 253,192 kB total; approximately 128,536 kB available |
| Root filesystem | 214.9 MB, 85.8 MB used, 124.4 MB available (41% used) |
| Temporary storage | 123.6 MB tmpfs on `/tmp` |
| Load average | 1.3–2.5 during collection (ordinary production load) |
| Uptime | 4 days at collection |

Exact memory/storage thresholds for a future H2 runbook are set in
`h2-runbook.md`, if produced; the baseline values are not a safety guarantee.

## Routing, policy and control plane

- IPv4 RPDB: 3 rules. IPv6 RPDB: 7 rules, including source-specific policy and a
  non-default lookup table with unreachable guards.
- IPv4 routes: 31 entries; IPv6 routes: 84 entries (including table-all headers).
- BGP/FRR: running; 2 IPv4 neighbors, 1 established; no IPv6 BGP session observed.
- VXLAN: 2 VXLAN interfaces; `edgeos-vxlan` 0.3.0 and `edgeos-vxlan-kmod` 0.3.0 are
  installed.
- `edgeos-ipv6-sadr` is not installed; the observed source-specific RPDB policy is part
  of the current configuration and is captured in the private backup.
- IPv6 firewall: multiple configured chains with packet/byte counters (for example,
  guest, HE, IOT and K8S ingress chains). The baseline did not alter any rule or counter.
- Hardware offload: **NOT VERIFIED.** The stock CLI returned no usable offload status.

## Management reachability

The router was reachable over its established private management path for read-only
commands. No new management interface, address, route or firewall rule was created.

## Evidence boundary

- Full command output, configuration backup, addresses and topology are stored under
  `~/edgeos-srv6-private/sr-iv/` on the build host, mode `0700`/`0600`, outside Git.
- The private recovery package records the configuration and firmware hashes.
- This public record contains no production address, prefix, ASN, serial number or
  credential.
