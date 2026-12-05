# SR-IV-B recovery preparation

Status: **documentation verified; private package prepared and integrity-tested; NOT
executed.** No reboot, reset, recovery-mode entry, firmware or bootloader change occurred.

## Official sources

- UISP Help Center, “EdgeRouter - Manual TFTP Recovery”:
  <https://help.uisp.com/hc/en-us/articles/22591244620311-EdgeRouter-Manual-TFTP-Recovery>
- UISP Help Center, “EdgeRouter - How to Update the Bootloader”:
  <https://help.uisp.com/hc/en-us/articles/22591243829911-EdgeRouter-How-to-Update-the-Bootloader>

The live pages are Cloudflare-protected; the article bodies were retrieved through the
UISP help-center API. The manual procedure is the source of record for the e50 TFTP path.

## Target and bootloader verification

| Item | Observed |
|---|---|
| Model | Ubiquiti ER-e50 (EdgeRouter X) |
| Running firmware | EdgeOS 3.0.1 build 5862409 (`v3.0.1.5862409.250924.1407`) |
| Kernel | Linux 4.14.54-UBNT |
| Installed bootloader | U-Boot 1.1.3 `e50_002_4c817` |
| Bootloader md5 | `152b37ac18d23006c1787ed8920c1ea2` |
| Console | 57600 8N1 on e50; `baudrate=57600` in the U-Boot environment |
| Recovery interface | `eth0` |

The official bootloader changelog says bootloader **002** added TFTP recovery support
(EdgeOS v2.0.4 / v1.10.10). The installed bootloader is exactly 002. No bootloader update
is required, and none is authorized. The official manual article's e50 example uses the
documented example workstation/router addresses and default post-recovery management
address; those exact values are recorded in the private runbook, not reproduced here. They
are documentation examples, not production addressing.

## Authentic e50 recovery images

The recovery images are official `dl.ui.com` artifacts referenced by the manual article,
obtained separately from the EdgeOS 3.0.1 upgrade archive:

| Image | Size | SHA-256 |
|---|---|---|
| `ER-e50.recovery.v2.0.6.5208541.190708.0508.16de5fdde.img` | 107,022,336 | `76736cd9f593cc027347a75036f8ee5a7a2162f622cc9a0153ad510bbbbf480d` |
| `ER-e50.recovery.v1.10.10.5210345.190714.1127.16de5fdde.img` | 105,617,408 | `926c7db075b203158ce263435381b59b05fd6e26a9747a485ecec4f97c0804f2` |
| `ER-e50.v3.0.1.5862409.tar` (upgrade, not recovery) | 73,891,840 | `e3d3fe0697bc01d8d9347f3df2b38ce093c2db69f6fa8ea65170270d59a8fb3d` |

Both recovery images verify as u-boot legacy uImage Linux/MIPS kernels (3.10.107-UBNT).
They install EdgeOS **2.0.6** or **1.10.10**, not 3.0.1; the 3.0.1 upgrade archive must be
applied afterwards.

## Recovery sequence (prepared, not executed)

1. **Normal power-cycle after a nonpersistent kernel fault.** Power-cycle from local power;
   the module is not persistent, so the router boots from flash and the production
   configuration returns. Verify module absence, image/kernel identity, configuration hash,
   routes/RPDB, BGP/VXLAN, firewall and independent production connectivity. If the fault
   repeats before management is reachable, use the TFTP path.
2. **Normal boot but failed network management.** Use the serial console, inspect
   interfaces/addresses/routes/configuration, repair the management interface or restore
   the configuration from the private backup. If the OS cannot be repaired locally, use the
   TFTP path.
3. **Bootloader/TFTP recovery after failed boot.** Connect console (57600 8N1) and `eth0`,
   start the read-only TFTP server, hold `1` during power-on, select option 1, enter the
   device/server addresses and the exact recovery image filename, wait without interrupting
   power, then manage the recovered 2.0.6 system at its default address on `eth0`.
4. **Restore EdgeOS 3.0.1.** Upload the exact 3.0.1 upgrade archive through the normal
   upgrade path; verify the running image, kernel and stock `ipv6.ko` hash.
5. **Restore configuration.** Restore the private `config.boot`, commit it, and verify its
   hash and the interface/route/RPDB/BGP/VXLAN/firewall invariants.
6. **Restore custom packages.** Install `edgeos-vxlan` 0.3.0 then
   `edgeos-vxlan-kmod` 0.3.0; verify versions. `edgeos-ipv6-sadr` is not installed; its
   policy is captured in the configuration backup.
7. **Verify production routing, firewall and connectivity.** Compare every invariant with
   the private baseline and an independent observer; confirm `srv6_core` is absent and no
   experimental module is persistent.

## Portable offline package

A private, self-contained package on Jayne contains the two recovery images, the 3.0.1
upgrade archive, the configuration backup and commands, the two extension packages, a
read-only Python TFTP server, a static BusyBox fallback, integrity verification and the
detailed runbook. It does not depend on Internet access, Jayne's continued accessibility or
a working router; it can be copied to a recovery laptop or removable media.

- The payload is hashed in `SHA256SUMS`; verification passes.
- The Python TFTP server completed a real BusyBox `tftp` transfer, including `tsize`
  option negotiation.
- The server serves only the image directory and rejects write requests.

## Owner physical actions — awaiting owner action

- Local power access and an independent wired management path.
- A USB-TTL serial adapter and terminal program for the e50 console (57600 8N1).
- A recovery laptop on the article's documented example subnet, running the portable TFTP
  server with the image directory copied locally.
- Ability to hold `1` during power-on and select option 1.
- An independent observer for production connectivity during a future H2 window.
- A maintenance window and explicit H2 authorization (separate decisions).

These are owner-dependent prerequisites, not engineering failures. SR-IV-B prepares them
and does not execute recovery.

## Distinction

A documented recovery procedure is **not** a rehearsed restoration. No destructive
rehearsal was performed on the sole production router. The recovery readiness remains
conditional on the owner actions above.
