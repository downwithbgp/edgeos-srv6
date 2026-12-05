# SR-II scripts

| Script | Purpose |
|---|---|
| `build-kernel-a.sh` | Build the x86-64 4.14.54 reference kernel from the committed config |
| `build-module.sh` | Build `srv6_core.ko` against a prepared kernel tree |
| `build-initramfs.sh` | Build the QEMU initramfs with busybox, iproute2, modules and test tools |
| `run-qemu.sh` | Boot the legacy guest and capture the log |
| `check-sr-ii-manifests.py` | Validate the SR-II manifests/evidence references |

All scripts are off-device. `run-qemu.sh` supports `QEMU_USE_SUDO=1` for hosts where
`/dev/kvm` is not accessible to the current user. No script loads a module on a physical
router or changes firmware.
