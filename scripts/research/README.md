# Research scripts

All scripts are off-device. They never run `insmod`, `modprobe`, flash firmware or touch a
router. Large artifacts and build outputs stay in `$SR_I_WORKDIR` (default `.work/`).

| Script | Purpose |
|---|---|
| `fetch-artifacts.sh` | Download/verify the firmware and upstream 4.14.54; verify the optional GPL archive |
| `extract-artifacts.sh` | Extract the firmware/rootfs, upstream tree and key GPL kernel files |
| `verify-provenance.sh` | Compare stock vs rebuilt `ipv6.ko`, export lists and optional vmlinux blob |
| `build-probe.sh` | Build the baseline and shimmed out-of-tree SRv6 probes |
| `build-kernel.sh` | Rebuild the vendor kernel/modules from the GPL source and committed config (heavy) |
| `classify-probe.py` | Map probe imports to stock export providers |
| `check-manifests.py` | Validate the JSON/CSV manifests |
| `find_blob.py` | Locate the exported-symbol blob in the stock raw kernel |
| `run-all.sh` | Run the full chain |

## Required environment

```sh
export SR_I_KERNEL_TREE=/path/to/kernel_e50      # prepared 4.14.54-UBNT tree
export SR_I_GPL_ARCHIVE=/path/to/GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2  # optional
export SR_I_WORKDIR="$PWD/.work"
```

The kernel tree must contain `Module.symvers`, `scripts/mod/modpost` and a built
`net/ipv6/ipv6.ko`. The cross build uses
`lochnair/debian-crossenv:mipsel`; override with `SR_I_CROSS_IMAGE`.

## Notes

- `fetch-artifacts.sh` verifies hashes before using anything.
- `extract-artifacts.sh` tolerates `unsquashfs` exit code 2 (minor extraction warnings on
  some hosts) but requires the stock `ipv6.ko` to exist afterwards.
- `verify-provenance.sh` writes `provenance.txt`, `stock-ipv6-exports.txt` and
  `vmlinux-exports.txt` under `$SR_I_REPORTS`.
- `build-probe.sh` asserts that the baseline has exactly the two expected warnings and
  that the shimmed build has none.
- `run-all.sh` does not load the module; runtime qualification is the next phase.
