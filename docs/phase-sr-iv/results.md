# SR-IV results and decision gate

Status: **SR-IV gate record complete; independent-review findings corrected and the final report is delivered with the gate commit. H2 remains BLOCKED. Production readiness is false.**
No H2, physical module loading, production mutation, firmware/bootloader change, reboot,
forced load/unload, ABI bypass or security waiver occurred.

## 1. What was completed

| Area | Status | Record |
|---|---|---|
| Repository publication audit | PASS | [`publication-audit.md`](publication-audit.md) |
| Repository structure and ADR-0006 | PASS | [`../../README.md`](../../README.md), [`../architecture/ADR-0006-single-device-deployment-strategy.md`](../architecture/ADR-0006-single-device-deployment-strategy.md) |
| Official remote publication | PASS | [`repository-status.md`](repository-status.md) |
| CI separation | PASS | [`../../.github/workflows/ci.yml`](../../.github/workflows/ci.yml) |
| Read-only production baseline | PASS | [`baseline.md`](baseline.md) |
| Private recovery package | PASS (readiness PARTIAL) | [`recovery-readiness.md`](recovery-readiness.md) |
| Exact H2 candidate | PASS | [`candidate.md`](candidate.md) |
| Fresh lifecycle rerun | PASS (18/18 KASAN, 18/18 debug) | `manifests/sr-iv/evidence/` |
| Allocation-failure injection | **NOT TESTED** | [`candidate.md`](candidate.md) |
| Insertion-only security scope | PASS | [`h2-security-scope.md`](h2-security-scope.md) |
| H2 runbook | PREPARED, not authorized | [`h2-runbook.md`](h2-runbook.md) |
| FRR management runtime | **BLOCKED** | [`frr-runtime.md`](frr-runtime.md) |
| SID anchor matrix | **PARTIAL** | [`sid-anchor.md`](sid-anchor.md) |
| FRR SID programming | **BLOCKED** | [`frr-sid-programming.md`](frr-sid-programming.md) |
| Restricted-firewall gaps | **NOT EXECUTED** | [`firewall-gaps.md`](firewall-gaps.md) |
| Strategy B disposition | PASS (not selected) | [`strategy-b-disposition.md`](strategy-b-disposition.md) |

## 2. Decision gate

| Gate item | Evaluation |
|---|---|
| Repository publication readiness | **PASS** — audited, published, no force push, no tags/releases |
| Exact-candidate reproducibility | **PASS** — `25488f45...` rebuilt byte-identically |
| Generic MIPS qualification | **PASS** — Malta MIPS32r2 evidence; not MT7621 |
| Temporary module-insertion safety | **PARTIAL** — lifecycle PASS; insertion-only scope PASS; allocation-failure injection NOT TESTED; stock-core residual unwaived |
| Recovery readiness | **PARTIAL** — backup/image/module/TFTP capability present; live official docs BLOCKED; independent local recovery NOT VERIFIED; no rehearsal |
| H2 eligibility | **BLOCKED** — see remaining blockers |
| Active SRv6 forwarding eligibility | **NOT ELIGIBLE** — security residual, firewall gaps, FRR blocked, no hardware execution |
| FRR integration | **BLOCKED** — management runtime not established; SID path not exercised |
| Production security readiness | **FALSE** — no waiver, no production claim |

## 3. Remaining blockers

1. **Allocation-failure injection is NOT TESTED.** FAILSLAB is present in the debug kernel,
   but module-load and route-state injections did not trigger; the development harness was
   not committed because it left route state.
2. **Recovery readiness is PARTIAL.** The live Ubiquiti help pages could not be retrieved
   from this host (Cloudflare 403; no browser engine or archive snapshot). Bootloader TFTP
   capability is observed from U-Boot 1.1.3 `e50_002_4c817`, but the live TFTP host/file
   convention and an independent local recovery path are not verified. No destructive
   rehearsal was performed.
3. **FRR management runtime is BLOCKED.** `mgmtd` is shipped but was not started by the
   SR-III-C probe; no functional zebra + mgmtd + staticd runtime, northbound transaction,
   datastore commit or ordinary static route was established.
4. **The dummy SID anchor is unqualified.** `dummy.ko` is available, but unicast retention,
   End.DT6 forwarding, state change, deletion, namespace teardown and recovery were not
   tested. Loopback is incompatible; Ethernet works but changes the deployment model.
5. **FRR SID programming is BLOCKED** on items 3 and 4.
6. **Restricted-firewall gap tests were NOT EXECUTED.** SRH-less locator DROP, fragments,
   untrusted-SID invocation, inner traffic, extension headers, counter-backed verification
   and EdgeOS expressibility/persistence remain open.
7. **Dataplane/interop/netfilter refresh against the frozen candidate was NOT EXECUTED.**
   The lifecycle suites were refreshed; the older SR-III-C dataplane evidence is not
   re-claimed.
8. **Physical MT7621 execution was NOT PERFORMED.** No H2 authorization exists.

## 4. H2 procedure

The exact bounded procedure, preconditions, thresholds, observation intervals, abort
conditions and cleanup verification are in [`h2-runbook.md`](h2-runbook.md). It was not
authorized and not executed. A documented recovery procedure is not a rehearsed
restoration.

## 5. SR-IV commits

- A1 publication audit: `4ce799c`
- A2 repository structure: `d45e00b`
- A4 CI: `16dcc1b`
- A3 remote status record: `0c7d100`
- B1/B2 baseline and recovery: `5f7a51e`
- B3 candidate and lifecycle: `5a2ee7a`
- B4/B5 security scope and runbook: `ec458b9`
- C2 anchor matrix: `1fa0f23`
- C1/C3 FRR root cause and blocked path: `66ed70e`
- C4/C5 firewall gaps and Strategy B: `509d586`
- Gate manifest/results/checker: final SR-IV commit

## 6. Non-claims

- Generic MIPS execution is not MT7621 hardware qualification.
- A built artifact is not a loaded artifact.
- A documented recovery procedure is not a rehearsed restoration.
- FRR configuration validation is not kernel dataplane compatibility.
- No production readiness, security waiver or binary distribution is created.
