# SR-IV recovery mechanisms

Status: bootloader capability **observed**; live official-documentation verification
**blocked**. No bootloader update, reset, recovery-mode entry, firmware reinstall or
reboot was performed in SR-IV.

## Official sources and retrieval status

| Source | Intended use | Retrieval status |
|---|---|---|
| `https://help.ui.com/hc/en-us/articles/360018363198-EdgeRouter-TFTP-Recovery` | TFTP recovery procedure | **BLOCKED**: Cloudflare 403 from this host; no browser engine; no archive snapshot |
| `https://help.ui.com/hc/en-us/articles/360018363238-EdgeRouter-Reset-to-Factory-Defaults` | Reset/default procedure | **BLOCKED**: same |
| Installed bootloader image (`/dev/mtd2`) | Direct capability evidence | **OBSERVED (read-only)** |
| Ubiquiti firmware artifact | Exact firmware image | **VERIFIED**: SHA-256 `e3d3fe0697bc01d8d9347f3df2b38ce093c2db69f6fa8ea65170270d59a8fb3d` |

The bootloader evidence is stronger than a documentation summary for capability, but it
does not replace the official button timing and TFTP host/file convention. Those remain
unverified until the live article is read or a U-Boot prompt is observed.

## Bootloader evidence

Read-only strings from the installed bootloader partition show:

- `U-Boot 1.1.3 (UBNT Build Version: e50_002_4c817) (May 27 2019)`
- `tftpboot - boot image via network using TFTP protocol`
- `urescue - start TFTP server and wait for firmware`
- `Start TFTP recovery`
- `Start TFTP recovery mode`
- `bootcmd=tftp`, `bootdelay=1`, `baudrate=57600`

MTD layout: `Bootloader`, `Config`, `eeprom`, `Kernel1`, `Kernel2`, `RootFS`. The
bootloader partition was read only; it was not written, erased or updated.

## Procedure template

This is a template, not an authorized procedure and not a rehearsed restoration:

1. Establish local physical access: power control, a wired Ethernet path to the recovery
   host and, if available, a serial console at 57600 8N1.
2. Prepare a TFTP host serving the exact `ER-e50.v3.0.1.5862409.tar` image; verify its
   SHA-256 before serving it.
3. Confirm the bootloader’s recovery subnet, TFTP server address and expected file name
   from the live official article or the U-Boot prompt. Do not guess them during an
   incident.
4. Enter TFTP recovery by the documented button/power sequence. Do not interrupt power
   during transfer or flash write.
5. Verify the running image, kernel and stock `ipv6.ko` identity after recovery.
6. Restore the configuration and custom extensions in the recorded order.
7. Verify the expected post-recovery state before returning the router to production.

## Constraints

- SR-IV did not enter recovery mode, reset the router, reinstall firmware, update the
  bootloader or reboot the device.
- A documented procedure is not a rehearsed restoration; the remaining recovery risk is
  recorded in [`recovery-readiness.md`](recovery-readiness.md).
- H2 remains blocked until recovery readiness is complete and separately authorized.
