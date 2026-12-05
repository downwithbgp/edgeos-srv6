# Documentation index

This repository records SRv6 research and qualification for EdgeOS 3.0.1 on the
MediaTek MT7621. The project is experimental and not production-ready; see the root
[`README.md`](../README.md) and [`SECURITY.md`](../SECURITY.md).

## Research (SR-I)

| Document | Purpose |
|---|---|
| [`research/stock-capability-report.md`](research/stock-capability-report.md) | Stock capability matrix |
| [`research/vendor-source-provenance.md`](research/vendor-source-provenance.md) | Firmware/GPL/upstream artifact chain |
| [`research/kernel-config-matrix.md`](research/kernel-config-matrix.md) | Effective configuration and evidence |
| [`research/symbol-dependency-matrix.md`](research/symbol-dependency-matrix.md) | Exports, imports and the two-shim link result |
| [`research/srv6-security-and-standards-gap.md`](research/srv6-security-and-standards-gap.md) | Post-4.14.54 fixes, standards gaps, FRR interoperability |
| [`research/evidence/`](research/evidence/) | Compact command/hash evidence |

## Phases

| Phase | Records |
|---|---|
| SR-II | [`phase-sr-ii/`](phase-sr-ii/) — implementation, lifecycle, netfilter, FRR, MIPS |
| SR-III | [`phase-sr-iii/`](phase-sr-iii/) — instrumented kernels, functional, netfilter, MIPS, review |
| SR-III-B | [`phase-sr-iii-b/`](phase-sr-iii-b/) — exact vendor build and gate-closure candidates |
| SR-III-C | [`phase-sr-iii-c/`](phase-sr-iii-c/) — root causes, MIPS forwarding, interop, FRR trace, firewall boundary, Strategy B |
| SR-IV | [`phase-sr-iv/`](phase-sr-iv/) — publication, recovery, candidate, FRR runtime, SID anchor, firewall gaps |
| H3 | [`phase-h3/`](phase-h3/) — isolated four-namespace harness; H3 PASS physical experiment; production not ready; H4 off-device rehearsal PASS; H4 physical executed with a FAIL at H4-A (B–G PASS; teardown/invariants PASS) |
| H4 | [`phase-h4/`](phase-h4/) — ER-X to modern Linux SRv6 physical interoperability: transport, topology, security boundary, root cause, runbook and physical execution; off-device rehearsal **PASS** (two clean R2 macvlan/VXLAN 131/0/4 runs; 12 repeated H4-F checkpoints, 184 total: 180 records + 4 teardown; pre-R2 flake preserved and reproduced); the original physical execution **FAIL** at H4-A remains unchanged; the renewed compliant physical execution is **PASS** on 2026-12-02 (176/0/6; all A–G, resource gates, production invariants and automated teardown PASS; H4 decision gate PASS; see [`phase-h4-r3/renewed-run-record.md`](phase-h4-r3/renewed-run-record.md)) |
| H4-R3 | [`phase-h4-r3/`](phase-h4-r3/) — off-device remediation of the physical FAIL: EdgeOS `ping6` compatibility, mandatory-checkpoint enforcement, active resource gates, memory attribution, boundary reconciliation; two clean full rehearsals 148/0/38 and all abort/preserve/failure drills PASS; execution-lifecycle correction (authoritative staged-harness path, staging retention on failed teardown, anchored staging parser) and targeted off-device requalification PASS; renewed physical H4 **PASS** on execution commit `b99faaf` (176/0/6; automated teardown PASS; no H5) |
| H5 | [`phase-h5/`](phase-h5/) — physical performance characterization of the frozen SRv6 candidate on the MT7621 ER-X: campaign plan, plain IPv6/VXLAN and SRv6 case matrix, methodology and limitations; the renewed time-bounded campaign collected **30 valid cases** (14 baseline, 16 SRv6 SID1/multi-seg) and published measurements, curves and limitations; it stopped on the management-plane watchdog at the approved SRv6 multi-segment 50 Mbit/s exposure with the production observer up; H5 decision gate **PARTIAL — MEASURED AND SAFETY-LIMITED** |
| H6 | [`phase-h6/`](phase-h6/) — native EdgeOS SRv6 extension: native `service srv6`/`show srv6` templates, a transactional Perl reconciler with owned boundary/inner chains and head jumps, and exact-artifact `mipsel`/`all` packages; **off-device qualified**, physical installation deferred |
| H6-P | [`phase-h6-p/`](phase-h6-p/) — physical product qualification: native packages, native CLI commit, End.DT6 and End.X/End.DT6 forwarding **PASS**; rate limit **FAIL**; security/lifecycle/reboot **PARTIAL/NOT_TESTED**; production restored; H6-P remains **PARTIAL** |
| H6-P2 | [`phase-h6-p/closure.md`](phase-h6-p/closure.md) — closure campaign: package lifecycle, native CLI/commit lifecycle, single-segment End.DT6, rate limiting, operational status, transactional changes, upgrade/rollback and restoration **PASS**; separate verdicts |
| H6-P3 | [`phase-h6-p3/`](phase-h6-p3/) — targeted native-product closure: direct multi-segment, bidirectional TCP, decoy non-delivery, service-table isolation, aggregate limiter and status/withdrawal **PASS**; H6-P remains PARTIAL; reboot/security residuals |
| H7 | [`phase-h7/`](phase-h7/) — H7-P executed and published: receive matrix 22/22 physical, resource-aware lifecycle 44/44 physical, Option C 45/55 physical (allocation/advertisement/containment PASS; TCP/UDP forwarding and restart recovery FAIL), modern RFC 9252 43/43 off-device, legacy transport 49/49 off-device, shared-runtime ownership/lifecycle 26/26 off-device; see the [consolidated qualification report](phase-h7/qualification-report-h7p.md) |
| H8 | [`phase-h8/`](phase-h8/) — first off-device IPv6-only two-site SRv6 service fabric: core fabric 53/54, real Cilium BGP advertisement/import PASS, full Cilium data path NOT_TESTED, MTU/PMTUD PARTIAL (PTB not observed), ER-X selective participation evaluated with provenance |
| H8-II | [`phase-h8-ii/`](phase-h8-ii/) — real Cilium one-cluster datapath **31/31 PASS**; two-site Kubernetes fabric **88/88 PASS** (independent Cilium BGP, real services/backends, bidirectional workload/external TCP/UDP, red/blue domain separation, decoy non-delivery, no global-table fallback); lifecycle/convergence **17/17 PASS** with measured intervals; application MTU **10/10 PASS**; PMTUD A/B **FAIL** (missing ICMPv6 PTB at the sender; drop at the SRv6 headend egress); PMTUD root cause still **NOT_TESTED** |
| H8-III | [`phase-h8-iii/`](phase-h8-iii/) — SRv6 PMTUD defect isolation **EXECUTED OFF-DEVICE**: root cause **ESTABLISHED** by tracing (the LWT seg6 encapsulation reports the MTU failure against the outer header and nothing relays it to the inner sender), condition B **FAIL independent**, the April 2026 `dst_cache` series **REJECTED** as causal here (merged `c3812651b522`/`32dfd742f06a`, backport present, upstream selftest passes), **no configuration-only correction**, standalone regression test fails on the affected path and passes on the tunnel control; PMTUD remains **FAIL** |
| H8-IV | [`phase-h8-iv/`](phase-h8-iv/) — independent net-next 7.4.0-rc5 workspace, Conditions A/B reproduced, two candidate seg6 corrections and an upstream selftest; standalone namespace VM PASS, submission gate reached; PMTUD remains **FAIL** |
| H8-V | [`phase-h8-v/`](phase-h8-v/) — upstream candidate qualification: target-tree reproduction, independent review, full/reduced/no-SRH/VRF/two-VRF/fragmentation/negative coverage, KASAN/lockdep, historical attribution, owner review package; **stopped at the owner submission-review gate** |

## Release preparation

| Document | Purpose |
|---|---|
| [`release/0.2.0-experimental/`](release/0.2.0-experimental/) | Experimental 0.2.0 readiness assessment, native-vs-FRR capability matrix, installation, configuration, limitations, withdrawal and recovery; candidate packaged and validated, not tagged or released |

## Architecture

| Document | Purpose |
|---|---|
| [`architecture/ADR-0001-srv6-implementation-strategy.md`](architecture/ADR-0001-srv6-implementation-strategy.md) | Strategy A/B/C evaluation |
| [`architecture/ADR-0002-runtime-strategy-decision.md`](architecture/ADR-0002-runtime-strategy-decision.md) | SR-II gate and continue-A decision |
| [`architecture/ADR-0003-security-and-runtime-qualification.md`](architecture/ADR-0003-security-and-runtime-qualification.md) | SR-III security/runtime qualification |
| [`architecture/ADR-0004-sr-iii-b-execution-decision.md`](architecture/ADR-0004-sr-iii-b-execution-decision.md) | SR-III-B execution decision |
| [`architecture/ADR-0005-sr-iii-c-decision.md`](architecture/ADR-0005-sr-iii-c-decision.md) | SR-III-C gate and H2 disposition |
| [`architecture/ADR-0006-single-device-deployment-strategy.md`](architecture/ADR-0006-single-device-deployment-strategy.md) | Single-device H0-H6 deployment strategy |

## Specifications

| Phase | Requirements | Design | Tasks |
|---|---|---|---|
| SR-I | [`../spec/sr-i/requirements.md`](../spec/sr-i/requirements.md) | [`../spec/sr-i/design.md`](../spec/sr-i/design.md) | [`../spec/sr-i/tasks.md`](../spec/sr-i/tasks.md) |
| SR-II | [`../spec/sr-ii/requirements.md`](../spec/sr-ii/requirements.md) | [`../spec/sr-ii/design.md`](../spec/sr-ii/design.md) | [`../spec/sr-ii/tasks.md`](../spec/sr-ii/tasks.md) |
| SR-III | [`../spec/sr-iii/requirements.md`](../spec/sr-iii/requirements.md) | [`../spec/sr-iii/design.md`](../spec/sr-iii/design.md) | [`../spec/sr-iii/tasks.md`](../spec/sr-iii/tasks.md) |
| SR-III-B | — | — | [`../spec/sr-iii-b/tasks.md`](../spec/sr-iii-b/tasks.md) |
| SR-III-C | — | — | [`../spec/sr-iii-c/tasks.md`](../spec/sr-iii-c/tasks.md) |
| SR-IV | [`../spec/sr-iv/requirements.md`](../spec/sr-iv/requirements.md) | [`../spec/sr-iv/design.md`](../spec/sr-iv/design.md) | [`../spec/sr-iv/tasks.md`](../spec/sr-iv/tasks.md) |
| H3 | [`../spec/h3/requirements.md`](../spec/h3/requirements.md) | [`../spec/h3/design.md`](../spec/h3/design.md) | [`../spec/h3/tasks.md`](../spec/h3/tasks.md) |
| H4 | [`../spec/h4/requirements.md`](../spec/h4/requirements.md) | [`../spec/h4/design.md`](../spec/h4/design.md) | [`../spec/h4/tasks.md`](../spec/h4/tasks.md) |
| H5 | [`../spec/h5/requirements.md`](../spec/h5/requirements.md) | [`../spec/h5/design.md`](../spec/h5/design.md) | [`../spec/h5/tasks.md`](../spec/h5/tasks.md) |
| H6 | [`../spec/h6/requirements.md`](../spec/h6/requirements.md) | [`../spec/h6/design.md`](../spec/h6/design.md) | [`../spec/h6/tasks.md`](../spec/h6/tasks.md) |
| H6-P3 | — | — | [`../spec/h6-p3/tasks.md`](../spec/h6-p3/tasks.md) |
| H7 | [`../spec/h7/requirements.md`](../spec/h7/requirements.md) | [`../spec/h7/design.md`](../spec/h7/design.md) | [`../spec/h7/tasks.md`](../spec/h7/tasks.md) |
| H7-P | — | — | [`../spec/h7-p/tasks.md`](../spec/h7-p/tasks.md) |
| H8 | [`../spec/h8/requirements.md`](../spec/h8/requirements.md) | [`../spec/h8/design.md`](../spec/h8/design.md) | [`../spec/h8/tasks.md`](../spec/h8/tasks.md) |
| H8-II | — | — | [`../spec/h8-ii/tasks.md`](../spec/h8-ii/tasks.md) |

## Manifests

| File | Purpose |
|---|---|
| [`../manifests/target.json`](../manifests/target.json) | Target identity and effective SRv6 state |
| [`../manifests/artifacts.json`](../manifests/artifacts.json) | Artifact hashes and build identity |
| [`../manifests/kernel-config.csv`](../manifests/kernel-config.csv) | Config matrix |
| [`../manifests/symbol-dependencies.csv`](../manifests/symbol-dependencies.csv) | Probe imports and providers |
| [`../manifests/srv6-fix-inventory.csv`](../manifests/srv6-fix-inventory.csv) | Post-4.14.54 fix inventory |
| [`../manifests/frr-interop.csv`](../manifests/frr-interop.csv) | FRR behaviour / kernel encoding matrix |
| `../manifests/sr-ii` … `sr-iv` | Per-phase gates, artifacts, traceability and evidence |
| [`../manifests/h3`](../manifests/h3) | H3 candidate, gates, physical results and publication-safe evidence |
| [`../manifests/h4`](../manifests/h4) | H4 candidate, gates, physical results, two clean rehearsal runs and publication-safe evidence |
| [`../manifests/h6`](../manifests/h6) | H6 package manifest, source commit and package/module hashes |
| [`../manifests/h7`](../manifests/h7) | H7 kernel/FRR capability matrix and H7-A evidence |

## Repository policy

- [`../LICENSE`](../LICENSE), [`../LICENSES/`](../LICENSES/) — mixed licensing, per-file SPDX.
- [`phase-sr-iv/publication-audit.md`](phase-sr-iv/publication-audit.md) — publication audit.
- [`phase-sr-iv/provenance.md`](phase-sr-iv/provenance.md) — source and license provenance.
