# Phase SR-IV design

## 1. Baseline and repository model

The local repository is the evidence of record. SR-IV does not rewrite SR-I through SR-III-C
history. The official remote is empty, so the first publication can be a non-destructive
fast-forward of the audited local branches.

- Public branch layout: `main` carries the accepted research baseline through SR-III-C;
  phase branches preserve the original development history and are published as-is unless
  the audit finds material on the canonical sensitive-data list.
- A publication audit runs over every reachable object, not only `HEAD`. If it finds
  unsuitable material, the default is to keep the local research repository intact and
  publish a separately documented publication-safe history; rewriting is a last resort and
  must be recorded together with the published-to-research commit mapping.
- Production data and recovery artifacts live outside Git, under
  `~/edgeos-srv6-private/sr-iv/` on Jayne, with mode `0700` directories and `0600` files.

### Canonical sensitive-data list

Must not be published: credentials, tokens, private keys, device passwords, configuration
backups, recovery images, production addresses and topology, BGP/VXLAN state, serial
numbers, hardware MAC addresses, customer data and third-party personal information.

Explicitly accepted and documented, not treated as a publication defect:

- the project owner's Git author identity (`Vadim Petrov <vadim@vadimpetrov.com>`), which is
  the copyright holder publishing their own history;
- the non-unique local build-host label `jayne` and the build user token `vadim@jayne` in
  kernel/compiler evidence logs, which carry no access path or production information and
  whose removal would alter byte-for-byte evidence.

The audit records this decision. It does not silently rewrite evidence.

## 2. Licensing and provenance

The existing tree is mixed-licensed by per-file SPDX identifier: 44 files carry
`GPL-2.0` (kernel-derived sources, most tests and phase scripts) and 12 carry `MIT`
(primarily `scripts/research/*` and two manifest checkers). No relicensing is performed.

- Linux-kernel-derived sources (`src/sr6/*`, `research/probes/sr6-module/*`) remain
  `GPL-2.0`; upstream copyright and provenance are preserved.
- Files carrying an `MIT` identifier remain `MIT`; files carrying `GPL-2.0` remain
  `GPL-2.0`. Per-file identifiers win over any repository-level summary.
- `LICENSES/GPL-2.0.txt` and `LICENSES/MIT.txt` record both full texts. The README explains
  the split. New files must declare an SPDX identifier.
- Vendor GPL source and firmware are not redistributed; the fetch scripts retrieve them
  from Ubiquiti and verify hashes. FRR 10.7.1 is an external runtime artifact, not
  vendored.
- `docs/phase-sr-iv/provenance.md` records every upstream source, patch and generated
  artifact, including the FRR relationship and the upstream Linux files copied into
  `src/sr6/`.

## 3. Evidence and private boundary

- Public evidence is limited to manifests, hashes, sanitized summaries and logs that contain
  no production addressing, credentials, hostnames, serial numbers or personal data.
- The read-only production baseline is captured into the private directory. A public
  summary records only categories and pass/fail state.
- The recovery package (configuration backup, firmware image, module identity, instructions)
  is private. The public repository may contain the procedure template with placeholders.

## 4. Qualification layers

| Layer | What it proves | What it does not prove |
|---|---|---|
| Vendor ABI build | exact source/compiler/vermagic/import compatibility | loading or execution |
| Generic x86-64 4.14.54 | legacy-stack module behaviour and lifecycle | MIPS or MT7621 behaviour |
| Malta MIPS32r2 4.14.54 | MIPS execution, endianness, forwarding, anchor behaviour | MT7621 hardware, vendor kernel config |
| Vendor-config MIPS build | exact vendor configuration buildability | physical execution |
| Physical MT7621 | not performed in SR-IV | nothing beyond a future H2 authorization |

## 5. CI design

Two workflows:

1. `ci.yml` (pull request / push): manifest validation, Python/shell syntax, secret scan,
   address/PII policy check, license/provenance check, documentation link check, and an
   optional Docker cross-build when the runner has the pinned image.
2. `qualification.yml` (manual dispatch / scheduled): MIPS cross-build, module ABI checks,
   QEMU functional and lifecycle runs. Never represented as MT7621 qualification.

Actions are pinned by full commit SHA. Workflow permissions default to `contents: read`.
No deployment, release, package publication or privileged runner.

## 6. Recovery and H2 gate

Recovery readiness is a prerequisite for H2, not for repository publication. The design
keeps publication readiness as an independent axis and evaluates H2 on three relevant axes:

- exact-candidate reproducibility,
- temporary insertion safety (shared-kernel, lifecycle, security scope),
- recovery readiness.

H2 eligibility requires those three axes to pass, plus separate H2 authorization. FRR
integration and active SRv6 forwarding are separate gates and must not gate the isolated
insertion experiment.

## 7. FRR and SID anchor work

- First repair the management runtime (`mgmtd`, northbound, datastore commit) and prove an
  ordinary static route through the full path.
- Then test SID route anchors on the exact 4.14.54 stack. A dummy device is only usable if
  the vendor configuration provides it; otherwise record the incompatibility.
- FRR SID programming is evaluated only against a working management runtime and a proven
  anchor. A local compatibility patch is considered only after the complete failure path is
  captured, and is never submitted upstream.

## 8. Firewall qualification

The restricted model is locator-prefix plus ingress-interface enforcement. SRH-presence
matching is not required if the destination-locator policy enforces the property. Every
assertion must be counter-backed or packet-observed; pre-hook drops are reported separately
from policy drops.
