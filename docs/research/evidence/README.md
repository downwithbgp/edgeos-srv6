# Evidence index

This directory holds compact, human-readable evidence records. Large binaries and firmware
are never committed. Reproduce the records with `scripts/research/`.

| File | Contents |
|---|---|
| `ipv6-ko-comparison.txt` | Stock vs GPL-rebuild `ipv6.ko`: hashes, sections, symbol-table explanation |
| `vmlinux-export-blob.txt` | Stock vs rebuilt kernel exported-symbol blob |
| `probe-build.txt` | Baseline and shimmed out-of-tree module builds |
| `frr-seg6local-encoding.txt` | FRR 10.7.1 netlink encoding for End.DT6/End.DT46 |
| `security-references.txt` | Commit/CVE references used in the gap report |
| `nvd-query-summary.txt` | NVD query URLs, dates and selected SRv6 CVE results |

Evidence classes follow `docs/research/` conventions: Observed, Derived, Inferred, Unknown.
