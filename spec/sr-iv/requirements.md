# Phase SR-IV requirements

Status: repository establishment, deployment preparation and control-plane qualification.
Baseline `9ed597c780fdd3c58e13b0e260b1ec0f99fc4bb5`, branch
`sr-iii-c/root-cause-and-qualification`. The phase is authorized by the SR-IV phase text.

## 1. Scope and authorization

SR-IV authorizes repository integration, off-device development and strictly read-only
production-router discovery for recovery preparation. It does **not** authorize H2,
physical module loading, production configuration changes, firmware changes, a reboot or a
security waiver.

### Hard constraints

- No H2 execution and no physical module loading or unloading.
- No production-router mutation. Read-only discovery only.
- No firmware, bootloader or boot-configuration change; no reboot; no destructive recovery.
- No forced loading or unloading; no ABI bypass or private symbol hacks.
- No security waiver.
- No modification of `edgeos-vxlan`, `edgeos-ipv6-sadr` or other project repositories.
- No unauthorized disclosure of production data.
- No binary releases, release tags or production installation packages.
- H2 eligibility must not depend on unrelated higher-layer functionality.

## 2. Requirements

| ID | Requirement | Verification |
|---|---|---|
| R1 | Audit the complete local history and every historical object for credentials, private addresses, production topology, machine identifiers, personal information, oversized artifacts and licensing/provenance defects before publication. Detailed findings stay in private storage; the public report records categories, counts and dispositions only. | `docs/phase-sr-iv/publication-audit.md` (sanitized); reproducible audit script that fails without echoing matches |
| R2 | Establish a professional repository structure: README, license structure, SECURITY, CONTRIBUTING, CHANGELOG, .gitignore, source, build scripts, harnesses, documentation/ADRs, qualification manifests, upstream-patch provenance. Extend `make check` with the SR-IV manifest checker. | Repository tree; `make check` |
| R3 | The README distinguishes generic MIPS qualification, exact vendor ABI build qualification, unperformed physical MT7621 qualification, restricted firewall enforcement, unsupported behaviour, FRR status and production-readiness limits; describes an experimental implementation with no installation instructions or packages. | `README.md` |
| R4 | Inspect the official GitHub repository non-destructively, configure the official remote and, only after the audit passes, publish the audited baseline and development branches with no force push. Preserve and document the published-commit-to-research-history mapping. | `docs/phase-sr-iv/repository-status.md`; remote refs |
| R5 | Establish CI separating inexpensive pull-request validation from expensive QEMU/instrumented qualification; validate source/manifests, license/provenance, reproducible builds, MIPS cross-compilation, module ABI, test harnesses, applicable isolated functional tests, documentation consistency, secret scanning and artifact integrity. Minimal permissions, pinned actions, no privileged deployment. | `.github/workflows/`; local `act`/command review |
| R6 | Record a read-only production baseline: hardware, firmware/bootloader identity, kernel/compiler, images, stock IPv6 module hash, modules, CPU/memory/storage, IPv4/IPv6 routing, RPDB/protected tables, BGP, VXLAN, IPv6 firewall/forwarding, offload, management reachability. Keep production material outside the public repository. | Private `~/edgeos-srv6-private/sr-iv/baseline/`; public-safe summary |
| R7 | Prepare a private recovery package on Jayne: verified configuration backup, exact firmware identity and matching image where available, stock module identity, recovery instructions, provenance/integrity verification, custom-extension restoration requirements, dependency/restoration order and expected post-recovery configuration. Verify recovery mechanisms against official Ubiquiti documentation; determine TFTP support. No bootloader update, reset, recovery-mode entry or reboot. | Private package; public-safe readiness checklist |
| R8 | Freeze the exact H2 module artifact: source commit, full SHA-256, kernel source identity, compiler version, vermagic, imports, build configuration, MIPS ELF characteristics, dependencies, init/exit behavior. Refresh runtime tests against that exact candidate; rerun lifecycle tests after the SR-III-C assertion hardening; exercise allocation-failure injection on the debug kernel, prioritising init, registration rollback, route-state allocation and cleanup. | `manifests/sr-iv/candidate.json`; fresh KASAN/debug evidence |
| R9 | Distinguish temporary-insertion security requirements from active-service requirements; determine whether insertion alone changes packet paths, creates routes, changes sysctls, registers userspace interfaces, exposes unreachable code, introduces autoload/persistence, or changes stock IPv6 without configured routes. Assess the stock-core validator residual for this limited experiment. No waiver. | `docs/phase-sr-iv/h2-security-scope.md` |
| R10 | Produce an exact, bounded H2 runbook implementing the ten specified steps, with no routes, SRv6 traffic, interface modification, BGP changes, FRR activation, persistence or forced operations; measurable preconditions, resource thresholds, observation intervals, abort conditions and cleanup verification; shared-kernel crash/deadlock recovery limitations. Stop at the H2 authorization gate. | `docs/phase-sr-iv/h2-runbook.md` |
| R11 | Complete the FRR 10.7.1 runtime: investigate missing `mgmtd` before modifying FRR source; establish zebra+mgmtd+staticd with correct directories/permissions, integrated `frr.conf`, startup order, ZAPI/management sockets; verify daemon registration, management connections and northbound transactions; prove the configuration is committed to the running datastore; demonstrate an ordinary static route through management and dataplane before SRv6. | `docs/phase-sr-iv/frr-runtime.md`; evidence logs |
| R12 | Establish a compatible SID route anchor: compare loopback, dummy (`sr0`), Ethernet, veth and other logical types on Linux 4.14.54; determine unicast retention and actual packet forwarding; test interface state change, deletion, namespace teardown and route recovery; verify dummy availability in the exact vendor configuration. Do not infer forwarding from route installation. | `docs/phase-sr-iv/sid-anchor.md`; Malta evidence |
| R13 | After R11/R12, qualify FRR SID programming: locator, SID allocation, northbound trace, ZAPI, Zebra RIB/dataplane queues, captured rtnetlink request/ack, installed action/table/device, actual forwarding, withdrawal, replacement, daemon restart and stale-state reconciliation. Distinguish configuration validation from kernel compatibility; investigate End.DT6 vs terminal uDT6; consider a local FRR patch only after the complete failure path is established, and only in a private scratch tree. Never apply it to another project repository or submit it upstream. | `docs/phase-sr-iv/frr-sid-programming.md`; evidence |
| R14 | Execute the restricted-firewall gap tests: SRH-less locator-prefix DROP, first/non-first fragments, fragmented encapsulated traffic, unauthorized SID invocation from untrusted interfaces, permitted/prohibited inner traffic, unexpected extension-header combinations and counter-backed enforcement. Eliminate vacuous assertions; distinguish pre-hook drops from policy drops; evaluate stock EdgeOS expression and persistence of locator-prefix and ingress-interface PREROUTING rules. HMAC is out of scope for the constrained trusted-domain model; that is a scope limit, not a waiver, and the stock-core residual remains unwaived. No general production-security claim. | `docs/phase-sr-iv/firewall-gaps.md`; fresh evidence |
| R15 | Record Strategy B disposition without repeating the feasibility study; keep it explicitly unqualified; no physical IPv6-module replacement. | `docs/phase-sr-iv/strategy-b-disposition.md` |
| R16 | Produce the phase deliverables, updated gate manifest, traceability ledger, `docs/architecture/ADR-0006-single-device-deployment-strategy.md`, independent review, logically separated commits and the final gate report. Evaluate each decision-gate item independently. | `manifests/sr-iv/`; ADR-0006 |
| R17 | Keep production information and recovery artifacts out of Git under `0700` directories and `0600` files; prove the repository contains no secrets, private addresses, production topology or personal data. | Secret/address scan; private-directory permissions |

## 3. Decision gate

Evaluate independently: repository publication readiness, exact-candidate reproducibility,
generic MIPS qualification, temporary module-insertion safety, recovery readiness, H2
eligibility, active SRv6 forwarding eligibility, FRR integration and production security
readiness. H2 eligibility depends only on relevant shared-kernel safety, recovery and
security prerequisites. Report every remaining blocker precisely.

## 4. Non-claims

- Generic MIPS execution is not MT7621 hardware qualification.
- A built artifact is not a loaded artifact.
- A documented recovery procedure is not a rehearsed restoration.
- FRR configuration validation is not kernel dataplane compatibility.
- No production readiness, security waiver or binary distribution is created by this phase.
