# Documentation index

Phase SR-I — source-level feasibility and kernel ABI qualification for SRv6 on
EdgeOS 3.0.1 / MT7621.

## Research

| Document | Purpose |
|---|---|
| [`research/stock-capability-report.md`](research/stock-capability-report.md) | What the stock firmware can and cannot do; observed capability matrix |
| [`research/vendor-source-provenance.md`](research/vendor-source-provenance.md) | Firmware/GPL/upstream artifact chain and object-level correspondence |
| [`research/kernel-config-matrix.md`](research/kernel-config-matrix.md) | Effective configuration, confidence and evidence |
| [`research/symbol-dependency-matrix.md`](research/symbol-dependency-matrix.md) | Export/import inventory and the two-shim link result |
| [`research/srv6-security-and-standards-gap.md`](research/srv6-security-and-standards-gap.md) | Post-4.14.54 fixes, RFC 8754/8986 gaps, FRR interoperability |
| [`research/evidence/`](research/evidence/) | Compact command/hash evidence records |

## Phase SR-II

SR-II implementation and qualification records are under [`phase-sr-ii/`](phase-sr-ii/).

## Architecture

| Document | Purpose |
|---|---|
| [`architecture/ADR-0001-srv6-implementation-strategy.md`](architecture/ADR-0001-srv6-implementation-strategy.md) | Strategy A/B/C evaluation and the conditional decision |
| [`architecture/ADR-0002-runtime-strategy-decision.md`](architecture/ADR-0002-runtime-strategy-decision.md) | SR-II gate results and the continue-A research decision |

## Spec

| Document | Purpose |
|---|---|
| [`../spec/sr-i/requirements.md`](../spec/sr-i/requirements.md) | Phase requirements and acceptance criteria |
| [`../spec/sr-i/design.md`](../spec/sr-i/design.md) | Evidence method and decision framework |
| [`../spec/sr-i/tasks.md`](../spec/sr-i/tasks.md) | Task ledger and next-phase gates |

## Manifests

| File | Purpose |
|---|---|
| [`../manifests/target.json`](../manifests/target.json) | Target identity and effective SRv6 state |
| [`../manifests/artifacts.json`](../manifests/artifacts.json) | Artifact hashes, build identity and comparison results |
| [`../manifests/kernel-config.csv`](../manifests/kernel-config.csv) | Config matrix in machine-readable form |
| [`../manifests/symbol-dependencies.csv`](../manifests/symbol-dependencies.csv) | Probe imports and providers |
| [`../manifests/srv6-fix-inventory.csv`](../manifests/srv6-fix-inventory.csv) | Post-4.14.54 fix inventory and strategy applicability |
| [`../manifests/frr-interop.csv`](../manifests/frr-interop.csv) | FRR behaviour / kernel encoding matrix |
