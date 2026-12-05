# Phase SR-IV-B requirements

Status: final H2 prerequisites and independent FRR execution. Baseline
`8717a03e42adb8b2ab55136bcc99fe8264aa67ab`, branch `sr-iv-b/h2-readiness`.
The phase authorization is the SR-IV-B text. H2 is **not** authorized.

## Scope

SR-IV-B completes the technical prerequisites for a future temporary module-insertion
experiment on the single production ER-X, and separately qualifies the isolated FRR and
active-forwarding path. Off-device development and narrowly scoped read-only router
discovery are authorized. No H2 execution, physical module insertion/removal, production
configuration mutation, reboot/reset/recovery-mode entry, firmware/bootloader change,
forced loading/removal, ABI bypass, security waiver or other-repository modification.

## Requirements

| ID | Requirement | Verification |
|---|---|---|
| R1 | Verify the e50 manual TFTP recovery and bootloader documentation against the exact target and installed bootloader; obtain the authentic e50 recovery image separately from the 3.0.1 upgrade archive; record URLs, sizes, hashes and authenticity evidence. | `docs/phase-sr-iv-b/recovery.md`; private recovery manifest |
| R2 | Prepare the complete recovery sequence for: normal power-cycle after a nonpersistent kernel fault; normal boot but failed network management; bootloader/TFTP recovery after failed boot; restoration to EdgeOS 3.0.1; configuration restoration; custom package restoration; production routing/firewall/connectivity verification. Do not execute. | private runbook; public sanitized procedure |
| R3 | Prepare a portable offline recovery package independent of Internet, Jayne and a working router. Keep sensitive materials outside Git. Identify the minimal owner physical actions as awaiting owner action. | private portable package; public checklist |
| R4 | Investigate and qualify allocation-failure injection with a positive control, task-specific `fail-nth`, targeted module-load and route-state paths, cleanup/rollback, retry and normal teardown. Separate generic loader evidence from SRv6 implementation evidence. No physical-hardware injection. | `docs/phase-sr-iv-b/allocation-fault.md`; fresh QEMU evidence |
| R5 | Refresh frozen-candidate qualification: rebuild `25488f45...`; execute existing functional, isolation, connected-interoperability, MIPS and lifecycle suites; record exact source/artifact identities. New candidate only if implementation changes are required. | `manifests/sr-iv-b/candidate.json`; evidence |
| R6 | Scope insertion-only H2 security precisely: global LWT handler registration, privileged rtnetlink route construction, netns/scoped capabilities, existing IPv6 paths, automatic loading, previously unreachable callbacks. Confirm experimentally no routes/interfaces/rules/persistent config/sysctl changes. Distinguish the vendor residual from new exposure. Recommend for temporary insertion only; no waiver. | `docs/phase-sr-iv-b/h2-security-scope.md` |
| R7 | Harden the H2 runbook without expanding scope: one candidate, one insertion, one normal removal, no routes/SRv6/FRR/persistence/autoload; independent observer; invariant vs dynamic baseline; explicit error actions; preserve logs privately before router cleanup; account for concurrent VXLAN/SADR/FRR work; SSH rollback is not independent recovery. | `docs/phase-sr-iv-b/h2-runbook.md` |
| R8 | Establish an isolated FRR 10.7.1 runtime with zebra, mgmtd, staticd and vtysh using the integrated configuration model and intended startup sequence; prove an ordinary static route through northbound and kernel programming before SRv6. Capture exact failure state if it fails. | `docs/phase-sr-iv-b/frr-runtime.md`; evidence |
| R9 | Qualify a dummy SID anchor in the legacy reference environment; compare dummy/Ethernet/veth/loopback for route type, End.DT6 forwarding, admin transitions, interface removal, route recovery and namespace teardown. No dummy on hardware. | `docs/phase-sr-iv-b/sid-anchor.md`; evidence |
| R10 | After R8, program SRv6 through the correct management interface; trace SID allocation, ZAPI, Zebra, netlink acknowledgment, installed attributes and forwarding; determine classic table-based End.DT6 without kernel VRF; no silent VRF emulation; local patch only for a proven incompatibility. | `docs/phase-sr-iv-b/frr-sid.md`; evidence |
| R11 | Execute the omitted active-forwarding firewall tests: SRH-less locator DROP, fragment handling, unauthorized SID invocation; discriminating positive controls and counter-backed assertions; investigate EdgeOS expressibility/persistence without production changes. Keep active-forwarding eligibility separate from H2 insertion eligibility. | `docs/phase-sr-iv-b/firewall-gaps.md`; evidence |
| R12 | Preserve provenance, publish audited changes, maintain the draft PR, run CI, and report the eight decision-gate items, remaining prerequisites and owner actions. | `manifests/sr-iv-b/gates.json`; draft PR |

## Decision gate

Report independently: exact-candidate qualification; allocation-failure qualification;
insertion-only security assessment; recovery package completeness; owner-dependent recovery
actions; H2 runbook readiness; FRR management/SID status; active-forwarding security.
If all technical H2 prerequisites pass, classify as technically eligible but awaiting owner
confirmation and explicit authorization. A documented recovery procedure is not a rehearsed
restoration. H2 is not performed.

## Hard constraints

No physical module insertion/removal; no production configuration mutation; no reboot, reset
or recovery-mode entry; no firmware/bootloader changes; no forced loading/unloading or ABI
bypass; no production security waiver; no other project repository modification.
