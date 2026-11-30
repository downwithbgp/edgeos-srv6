# SR-IV recovery readiness

Status: **PARTIAL — not sufficient to authorize H2.**

The recovery package exists and every non-destructive prerequisite that can be checked
from the build host has been checked. The remaining gaps are physical access,
independent local recovery, a maintenance window, live official-documentation
verification and a rehearsed restoration. A documented procedure is not a rehearsed
restoration.

## Checklist

| Prerequisite | Status | Evidence |
|---|---|---|
| Verified configuration backup | **PASS** | Private `config.boot.txt` and `config.commands.txt`, SHA-256 recorded privately, mode `0600` |
| Exact firmware identity and matching image | **PASS** | EdgeOS `v3.0.1.5862409.250924.1407`; image SHA-256 `e3d3fe0697bc01d8d9347f3df2b38ce093c2db69f6fa8ea65170270d59a8fb3d`, 73,891,840 bytes |
| Stock IPv6 module identity | **PASS** | `ipv6.ko` SHA-256 `0582c0783289e83e46b1f59f286bb1ed89e9a755b9224cc792b98175cce4e8c9` |
| Bootloader TFTP recovery capability | **PASS (observed)** | Installed U-Boot 1.1.3 `e50_002_4c817` exposes `tftpboot`, `urescue`, “Start TFTP recovery”, `bootcmd=tftp`, `bootdelay=1`, 57600 baud |
| Official Ubiquiti documentation verification | **BLOCKED** | Live help pages return Cloudflare 403 from this host; no browser engine or archive snapshot is available. The exact TFTP host/file convention therefore remains unverified from the live article. |
| Independent local recovery path | **NOT VERIFIED** | Requires the owner’s local power access, wired management and a TFTP host; not established in this phase |
| Maintenance window | **NOT SCHEDULED** | Not authorized in SR-IV |
| Destructive recovery rehearsal | **NOT PERFORMED** | Deliberately not required on the sole production router |
| Custom-extension restoration | **PASS (documented)** | `edgeos-vxlan` 0.3.0 and `edgeos-vxlan-kmod` 0.3.0 packages copied and hashed privately; `edgeos-ipv6-sadr` not installed |
| Dependency and restoration order | **PASS (documented)** | Firmware → identity verification → configuration → `edgeos-vxlan` → `edgeos-vxlan-kmod` → commit → state verification |
| Expected post-recovery state | **PASS (documented)** | Image, kernel, stock module, configuration hash, BGP/VXLAN/firewall state and absence of `srv6_core` recorded privately |
| Shared-kernel crash/deadlock recovery | **LIMITED** | A panic or deadlock may not be recoverable remotely; physical local recovery is required |

## Remaining risk

1. The live official Ubiquiti article could not be retrieved from this host. The
   bootloader capability is observed directly, but the exact TFTP server address, file
   name and button timing are not confirmed against the live article.
2. No independent local recovery path has been established. If network management fails
   during H2, recovery would depend on physical access.
3. No destructive rehearsal was performed. The procedure is documented, not proven on
   this device.
4. H2 requires a maintenance window, explicit authorization and a separate security
   decision. None is granted here.

## H2 implication

H2 remains **BLOCKED** on recovery readiness. The blocker is precise: establish the live
official recovery convention and an independent local recovery path, then schedule a
maintenance window. The availability of the firmware image and configuration backup is
not sufficient by itself.
