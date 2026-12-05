# edgeos-srv6

Experimental, standalone SRv6 data plane for Ubiquiti EdgeOS 3.0.1 on the MediaTek
MT7621 (EdgeRouter X / ER-e50).

> **Status: research and qualification only. Not production-ready.**
> There are no installation instructions, packages, releases, firmware images or
> production-qualified artifacts. Do not deploy this on a production router. The stock
> IPv6 module is not replaced. The exact standalone module was temporarily loaded for the
> isolated H3 experiment on the ER-X and removed normally; production deployment remains
> unqualified and the security residual is unwaived.

This repository exists to answer a narrow question: can the missing SRv6 data plane be
added to the vendor 4.14.54 kernel as an independent GPL module, without replacing
`ipv6.ko` or the kernel image, and what would it take to qualify it safely on a single
production ER-X?

The preferred architecture is **Strategy A**: a standalone module built against the exact
vendor `4.14.54-UBNT` tree. Strategy B (rebuilding/replacing the vendor `ipv6.ko`) is not
selected. See [`docs/architecture/ADR-0001`](docs/architecture/ADR-0001-srv6-implementation-strategy.md),
[`ADR-0002`](docs/architecture/ADR-0002-runtime-strategy-decision.md) and
[`ADR-0006`](docs/architecture/ADR-0006-single-device-deployment-strategy.md).

## Qualification status

The layers below are deliberately separate. A build is not a load; generic MIPS is not
MT7621; a configuration parser accepting a command is not kernel forwarding.

| Layer | Status | What it means |
|---|---|---|
| Exact vendor ABI build | **PASS** | Module built against the vendor `4.14.54-UBNT` tree with GCC 6.3.0, exact vermagic and validated imports. The exact artifact was loaded once in the isolated H3 experiment. |
| Generic x86-64 4.14.54 runtime | **PASS** | Functional, negative, lifecycle, netfilter and isolation suites under KASAN, lockdep, RCU-debug and kmemleak. |
| Generic MIPS Malta 4.14.54 runtime | **PASS** | End.DT6/End.X forwarding, multi-segment, withdrawal/recovery, table isolation, PMTUD and modern interop on a little-endian MIPS32r2 Malta guest. |
| Physical MT7621 / ER-X | **PASS — isolated H3 experiment** | One exact-candidate insertion/removal; H3-A to H3-E actual forwarding; packet evidence; production invariants and observer PASS; no persistent install. Production readiness remains false and the stock-core residual unwaived. |
| Restricted firewall enforcement | **PASS for the restricted model** | Destination-locator prefix, ingress interface and inner-FORWARD policy are effective. SRH-presence negation is not expressible with the stock matcher; SRH-less End.DT6 is accepted; Hop-by-Hop forms are dropped by the native stack before the SID. The SR-IV gap tests (SRH-less locator DROP, fragments, counter-backed enforcement) were **NOT EXECUTED**; see [`docs/phase-sr-iv/firewall-gaps.md`](docs/phase-sr-iv/firewall-gaps.md). |
| FRR 10.7.1 integration | **BLOCKED** | `mgmtd` is shipped (`bin/mgmtd`) but the SR-III-C probe started only zebra/staticd. No functional zebra+mgmtd+staticd runtime or SID route install has been demonstrated. |
| Production readiness | **false** | The stock-core security residual is unwaived and no production security waiver exists. |

Decision record: [`ADR-0005`](docs/architecture/ADR-0005-sr-iii-c-decision.md). Phase
evidence: [`docs/phase-sr-iii-c/results.md`](docs/phase-sr-iii-c/results.md) and
[`docs/phase-h3/physical-results.md`](docs/phase-h3/physical-results.md).

The physical H3 PASS is limited to the isolated, temporary experiment; it is not production
readiness, a security waiver, hardware offload/performance qualification or a recovery
rehearsal.

## What the stock firmware provides

- Linux `4.14.54-UBNT`, MIPS32r2, name-based module ABI (`CONFIG_MODVERSIONS=n`,
  `CONFIG_MODULE_SIG=n`, `CONFIG_MODULE_UNLOAD=y`), vermagic
  `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`.
- The stock `ipv6.ko` contains the SRv6 **control plane** (`seg6.c`, generic netlink,
  per-netns tunnel source) but not the **data plane** (`CONFIG_IPV6_SEG6_LWTUNNEL=n`).
- The stock `ipv6.ko` is section-identical to a rebuild from the official GPL source and
  vendor defconfig; the whole-file hash differs only in `.symtab` ordering.
- Two non-exported functions (`seg6_validate_srh`, `ip6_route_input`) are supplied by
  source-equivalent local shims. No symbol-address hack is used.

## Explicit non-capabilities

This implementation does **not** claim and does not currently support:

- VRF, `End.DT46`, `SEG6_LOCAL_VRFTABLE` or VRF-aware SRv6 (the vendor kernel has no
  `NET_L3_MASTER_DEV`);
- SRv6 HMAC;
- compressed SID / uSID, SRv6 `End.DX*` variants beyond the implemented set, or EVPN;
- SRH-presence negation in the stock `rt` firewall matcher;
- complete first/non-first-fragment and extension-header firewall coverage;
- hardware offload or MT7621 performance qualification;
- persistent installation, automatic module loading, EdgeOS configuration integration or
  FRR service deployment;
- a replacement vendor `ipv6.ko` (Strategy B);
- any production security or deployment readiness.

## Repository layout

```
src/sr6/                  standalone hardened module source
research/probes/          SR-I link-feasibility probe
research/kernel-config/   vendor defconfig and expanded build config
scripts/research/         reproducible fetch/extract/verify/build/classify automation
scripts/sr-ii|sr-iii/     QEMU/Malta build and runtime harnesses
scripts/ci/               publication audit and manifest checks
test/                     guest and host fixtures
manifests/                artifact hashes, gate manifests, traceability, evidence
docs/research/            SR-I capability, provenance, config, symbols, security
docs/phase-sr-ii/         implementation and runtime qualification
docs/phase-sr-iii*/       gate-closure, root-cause and decision records
docs/phase-sr-iv/         repository, recovery, candidate and control-plane records
docs/phase-h3/            isolated forwarding harness, rehearsal, runbook and results
docs/phase-h4/            interoperability preparation, blocked rehearsal and authorization runbook
docs/architecture/        ADR-0001 through ADR-0006
spec/                     phase requirements, design and task ledgers
LICENSES/                 GPL-2.0 and MIT texts
```

## Reproduce

The research scripts fetch public artifacts, extract the firmware/rootfs, verify hashes,
compare the stock and rebuilt `ipv6.ko`, build the probe and classify imports. A prepared
vendor kernel tree is required for the build/compare steps:

```sh
export SR_I_KERNEL_TREE=/path/to/kernel_e50      # built 4.14.54-UBNT tree
export SR_I_GPL_ARCHIVE=/path/to/GPL.mtk.v3.0.0-rc.9.5753457.tar.bz2
export SR_I_WORKDIR="$PWD/.work"
scripts/research/run-all.sh
```

`SR_I_GPL_ARCHIVE` is optional for the firmware/ABI checks but required for the full
source comparison. The committed config is `research/kernel-config/4.14.54-UBNT.config`;
the vendor defconfig is `research/kernel-config/ubnt_er_e50_defconfig`. The cross build
uses `lochnair/debian-crossenv:mipsel` (GCC 6.3.0). All work stays in `.work/`; no router
command, module load or firmware flash is performed.

`make check` validates manifests, Python/shell syntax and the publication audit without
network or Docker. Heavier QEMU and cross-build workflows are separate; see
[`.github/workflows/`](.github/workflows/) and the phase scripts.

## Security

The module shares the production kernel. Namespace isolation does not protect against a
shared-kernel fault. Read [`SECURITY.md`](SECURITY.md) before using any code or evidence
from this repository. The stock-core validator residual is unwaived; no production
security waiver exists.

## Contributing

Read [`CONTRIBUTING.md`](CONTRIBUTING.md). This is a research repository: deployment
automation, production configuration, prebuilt packages and unreviewed security claims
are out of scope.

## License

Mixed, per file. Kernel-derived and most test/build files are `GPL-2.0`; research scripts
and parts of the tooling are `MIT`; documentation prose without an identifier is `MIT`.
See [`LICENSE`](LICENSE), [`LICENSES/`](LICENSES/) and
[`docs/phase-sr-iv/provenance.md`](docs/phase-sr-iv/provenance.md). Vendor firmware and
vendor source archives are not redistributed.

## Phase history

| Phase | Scope | Outcome |
|---|---|---|
| SR-I | Source-level feasibility, ABI and provenance | Strategy A conditionally selected |
| SR-II | Hardened standalone module, isolated x86-64 runtime | 19/19 legacy suite; research candidate |
| SR-III | Instrumented kernels, lifecycle, netfilter, Malta MIPS | Gate closure with open items |
| SR-III-B | Gate-closure candidates and exact vendor build | Exact ABI artifact; main gates still blocked |
| SR-III-C | Root causes, MIPS forwarding, interop, FRR trace, firewall boundary | G5/G6/G7/G10 PASS; G9 BLOCKED; G8 restricted-model PASS; H2 BLOCKED |
| SR-IV | Repository publication, recovery preparation, exact candidate, FRR runtime and SID anchor | In progress; H2 not authorized |
| H3 | Isolated four-namespace forwarding harness, EdgeOS compatibility, Malta rehearsal and physical execution | **PASS (isolated experiment)**; production not ready; decision gate reached; H4 off-device rehearsal PASS, physical not authorized |
| H4 | ER-X to modern Linux SRv6 interoperability | **OFF-DEVICE REHEARSAL PASS** (two clean R2 macvlan/VXLAN 131/0/4 runs; 12 repeated H4-F checkpoints 184/0 (180 records + 4 teardown); pre-R2 flake preserved and reproduced); physical not authorized; owner gate prepared; no security waiver |

No release, tag, package or binary distribution exists.
