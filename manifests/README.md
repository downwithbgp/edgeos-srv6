# Manifests

Machine-readable records for Phase SR-I. All values are derived from the artifacts and
commands described in `docs/research/`; see the evidence records under
`docs/research/evidence/`.

| File | Schema |
|---|---|
| `target.json` | Target identity, stock `ipv6.ko` identity, effective SRv6 state |
| `artifacts.json` | Source artifact hashes, build identity, stock/rebuilt comparison, probe result |
| `kernel-config.csv` | `option,defconfig,expanded_config,confidence,evidence` |
| `symbol-dependencies.csv` | `symbol,provider,export_type,stock_status,used_by,notes` |
| `srv6-fix-inventory.csv` | Post-4.14.54 SRv6 fixes and their applicability to stock/A/B |
| `frr-interop.csv` | FRR 10.7.1 behavior / netlink encoding / 4.14.54 support |

## Conventions

- Hashes are lowercase SHA-256.
- `absent` in `kernel-config.csv` means the option was not written in the vendor
  defconfig; `not set` means the expanded `.config` explicitly disables it; `not visible`
  means a Kconfig dependency prevents the option from being offered.
- `confirmed` in `symbol-dependencies.csv` means the name is present in the stock export
  list (the `ipv6.ko` list for that provider, or the vmlinux export blob).
- Commit IDs in `srv6-fix-inventory.csv` are 12-hex-character upstream IDs.
- Strategy columns use `carry` (backport into the strategy), `residual risk` (cannot be
  fixed by that strategy), `required` (mandatory for that strategy), `not applicable`, or
  `analyze` (needs case-by-case assessment).

Validate with:

```sh
python3 scripts/research/check-manifests.py
```
