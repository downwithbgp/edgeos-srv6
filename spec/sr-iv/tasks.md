# Phase SR-IV tasks

Baseline `9ed597c780fdd3c58e13b0e260b1ec0f99fc4bb5`; branch
`sr-iii-c/root-cause-and-qualification`. Status is updated as work lands.

## Track A — Repository establishment

| # | Task | Status | Evidence |
|---|---|---|---|
| A1 | Full-history publication audit (detailed findings private; public report sanitized) | PASS | `docs/phase-sr-iv/publication-audit.md` |
| A1b | Secret/PII/address scan of all reachable objects, failing without echoing matches | PASS | `scripts/ci/check-publication.py` (0 high findings) |
| A1c | License and provenance inventory | PASS | `docs/phase-sr-iv/provenance.md`, `LICENSES/`, `LICENSE` |
| A2 | Repository structure: README content checklist (qualification distinctions, unsupported behaviour, FRR status, no install instructions), SECURITY, CONTRIBUTING, CHANGELOG, docs | PASS | `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `docs/README.md` |
| A2b | ADR-0006 single-device deployment strategy | PASS | `docs/architecture/ADR-0006-single-device-deployment-strategy.md` |
| A2c | SR-IV manifest checker wired into `make check` and CI | PASS | `scripts/ci/check-sr-iv-manifests.py` |
| A3 | Inspect remote, add official remote, publish audited branches only after A1/A4 pass; record published-to-research commit mapping | PASS | `docs/phase-sr-iv/repository-status.md` |
| A4 | PR CI workflow | PASS | `.github/workflows/ci.yml` |
| A4b | Heavy qualification workflow | PASS | `.github/workflows/qualification.yml` |

## Track B — Recovery and H2 preparation

| # | Task | Status | Evidence |
|---|---|---|---|
| B1 | Read-only production baseline (private `0700`/`0600`) | PASS | `docs/phase-sr-iv/baseline.md`; private baseline |
| B2 | Private recovery package (`0700`/`0600`) and readiness checklist | PASS (package) | private recovery set; `docs/phase-sr-iv/recovery-readiness.md` |
| B2b | Ubiquiti recovery-mechanism verification (incl. TFTP) | PARTIAL — TFTP observed; live docs blocked | `docs/phase-sr-iv/recovery-mechanisms.md` |
| B3 | Exact candidate build and manifest | PASS | `manifests/sr-iv/candidate.json` (byte-identical `25488f45...`) |
| B3b | Lifecycle rerun after assertion hardening | PASS | KASAN 18/18, debug 18/18; `manifests/sr-iv/evidence/` |
| B3c | Allocation-failure injection | NOT TESTED — FAILSLAB present but no injection triggered; harness not committed | `manifests/sr-iv/evidence/fault-injection-debug.log` |
| B3d | Rerun applicable dataplane/interop/netfilter suites against the frozen candidate hash | NOT EXECUTED — lifecycle refreshed; SR-III-C dataplane/interop/netfilter evidence predates this freeze and is not re-claimed | `docs/phase-sr-iv/candidate.md` |
| B4 | H2 insertion security scope | PASS | `docs/phase-sr-iv/h2-security-scope.md` |
| B5 | H2 gate-readiness package and runbook (no gate execution or authorization) | PREPARED | `docs/phase-sr-iv/h2-runbook.md` |

## Track C — FRR and remaining qualification

| # | Task | Status | Evidence |
|---|---|---|---|
| C1 | Root-cause missing `mgmtd`; functional zebra+mgmtd+staticd runtime | BLOCKED — root cause found (mgmtd shipped; probe omitted it); runtime not established | `docs/phase-sr-iv/frr-runtime.md` |
| C1b | Ordinary static route through northbound and dataplane | NOT EXECUTED | `docs/phase-sr-iv/frr-runtime.md` |
| C2 | SID anchor compatibility matrix and forwarding tests | PARTIAL — loopback/eth0/veth evidence; dummy available but untested | `docs/phase-sr-iv/sid-anchor.md` |
| C2b | Vendor-config dummy-device availability | PASS — `CONFIG_DUMMY=m`, `dummy.ko` present, not loaded | `docs/phase-sr-iv/sid-anchor.md` |
| C3 | FRR SID programming path and dataplane evidence | BLOCKED — depends on C1 runtime and a qualified anchor | `docs/phase-sr-iv/frr-sid-programming.md` |
| C3b | End.DT6 vs terminal uDT6 and local-patch decision | NOT EXECUTED | `docs/phase-sr-iv/frr-sid-programming.md` |
| C4 | Restricted-firewall gap tests | NOT EXECUTED — no SRH-less locator DROP, fragment, untrusted-SID or counter-backed test was run | `docs/phase-sr-iv/firewall-gaps.md` |
| C4b | Stock EdgeOS expressibility/persistence evaluation | NOT EXECUTED | `docs/phase-sr-iv/firewall-gaps.md` |
| C5 | Strategy B disposition | PASS — not selected, unqualified, no repeat study | `docs/phase-sr-iv/strategy-b-disposition.md` |

## Gate and closeout

| # | Task | Status | Evidence |
|---|---|---|---|
| G1 | Update gate manifest and traceability | PASS | `manifests/sr-iv/` |
| G2 | Independent review of the full branch diff | PASS — blocking status contradictions and should-fix consistency issues corrected | review record in this commit |
| G3 | Final report: HEAD, remote state, audit, tests, recovery prerequisites, risks, H2 procedure | PASS — delivered with the gate commit | final message |

Hard constraints observed throughout: no H2, no physical module load/unload, no
production-router mutation, no firmware/bootloader/boot change, no reboot or destructive
recovery, no forced load/unload, no ABI bypass, no waiver, no modifications to other
repositories, no production-data disclosure, no releases/packages. H2 eligibility must not
depend on unrelated higher-layer functionality such as FRR service deployment.
