# SR-II manifests and evidence

| File | Contents |
|---|---|
| `artifacts.json` | Module/kernel/initramfs hashes, build and runtime results |
| `gates.json` | G1–G12 status and scope |
| `backports.csv` | Per-commit disposition and residual risk |
| `kernel-config-a.txt` | Exact x86-64 reference kernel config for the recorded run |
| `evidence/qemu-a-15.log` | Legacy QEMU/KVM test log (19 PASS / 0 FAIL) |
| `evidence/modern-native.txt` | Modern native reference smoke result |
| `evidence/mips-build.log` | MIPS module build log (no modpost warnings) |
| `evidence/mips-imports.txt` | MIPS module undefined imports (41) |
| `host-tools.txt` | Host/QEMU/busybox/iproute2 versions for the recorded run |

Binaries are deliberately not committed. The module was built from `src/sr6/` with
`scripts/sr-ii/build-module.sh`; the kernel and initramfs are reproducible from the
committed config and test scripts.

Validate JSON/CSV shape with:

```sh
python3 scripts/research/check-manifests.py
python3 scripts/sr-ii/check-sr-ii-manifests.py
```
