# Phase SR-IV-B tasks

Baseline `8717a03e42adb8b2ab55136bcc99fe8264aa67ab`; branch `sr-iv-b/h2-readiness`.
Status is updated as work lands.

## Setup

| # | Task | Status | Evidence |
|---|---|---|---|
| S1 | Create `sr-iv-b/h2-readiness` and draft PR against main | PASS — branch published; draft PR #1 | branch; PR URL |
| S2 | Publish the phase specification and task ledger | PASS — `spec/sr-iv-b/` published | `spec/sr-iv-b/` |

## Track A — H2-critical prerequisites

| # | Task | Status | Evidence |
|---|---|---|---|
| A1 | Verify official e50 TFTP/bootloader documentation against the target | PASS | `docs/phase-sr-iv-b/recovery.md` |
| A1b | Obtain and hash the authentic e50 recovery images | PASS | private recovery manifest; hashes in `recovery.md` |
| A1c | Prepare the complete seven-scenario recovery sequence | PASS | private runbook; `recovery.md` |
| A1d | Prepare the portable offline recovery package | PASS — payload verified; TFTP transfer tested | private portable package |
| A1e | Identify owner physical actions | AWAITING OWNER ACTION | `recovery.md` |
| A2 | Investigate why FAILSLAB did not trigger; prove a positive control | PASS — `ignore-gfp-wait=N`; socketpair positive control | `docs/phase-sr-iv-b/allocation-fault.md` |
| A2b | Exercise module-load allocation failures and partial-init rollback | PASS — injected `-ENOMEM`; cleanup/retry PASS; registration rollback separately covered | `manifests/sr-iv-b/evidence/allocation-fault.log` |
| A2c | Exercise route-state construction, cleanup and retry | PASS — `seg6_local_build_state` faults; no route left; retry PASS | `manifests/sr-iv-b/evidence/allocation-fault.log` |
| A2d | Restore injector state and record normal teardown | PASS — refcount zero; module unloads | `manifests/sr-iv-b/evidence/allocation-fault.log` |
| A3 | Rebuild the exact vendor candidate and confirm `25488f45...` | PASS — byte-identical rebuild | `manifests/sr-iv-b/candidate.json` |
| A3b | Execute functional, isolation, interop, MIPS and lifecycle suites | PASS — functional 70/0/2, isolation 12/12, Malta 11/11, lifecycle 18/18; netfilter raw known HBH subgates | `manifests/sr-iv-b/candidate.json`; evidence logs |
| A4 | Scope insertion-only H2 security precisely | PASS — lifecycle 21/21 with no routes/sysctls/RPDB/interfaces//etc changes | `docs/phase-sr-iv-b/h2-security-scope.md` |
| A5 | Harden the H2 runbook | PREPARED — one insertion, observer, invariant/dynamic baseline, error actions, private logs | `docs/phase-sr-iv-b/h2-runbook.md` |

## Track B — FRR and active forwarding

| # | Task | Status | Evidence |
|---|---|---|---|
| B1 | Establish zebra+mgmtd+staticd+vtysh and an ordinary static route | PASS — clients 1/2; vtysh route in running config, `show ip route` and kernel RIB | `docs/phase-sr-iv-b/frr-runtime.md` |
| B2 | Qualify the dummy SID anchor and refresh the anchor matrix | PASS — dummy/veth/eth0 unicast + End.DT6 forwarding; admin/removal/namespace transitions clean; lo unreachable | `docs/phase-sr-iv-b/sid-anchor.md` |
| B3 | FRR SID programming and active-forwarding evidence | PASS — explicit SID function 16; kernel `action End.DT6 table main dev sr0`; 128-byte forwarding and withdrawal PASS; no kernel VRF | `docs/phase-sr-iv-b/frr-sid.md` |
| B4 | Execute the active-forwarding firewall gap tests | PASS — 29/0/1; SRH-less locator DROP, sender-fragmented two-packet allow/drop and unauthorized-SID/ingress controls counter-verified; EdgeOS PREROUTING not native | `docs/phase-sr-iv-b/firewall-gaps.md` |

## Gate and closeout

| # | Task | Status | Evidence |
|---|---|---|---|
| G1 | Update gate manifest, traceability and results | PASS — `manifests/sr-iv-b/gates.json` and `docs/phase-sr-iv-b/results.md` | `manifests/sr-iv-b/` |
| G2 | Independent review of the SR-IV-B diff | PASS — no hard-constraint violation; five should-fix items addressed; gate classification supported | `docs/phase-sr-iv-b/results.md` |
| G3 | Final report: HEAD, remote, PR URL, executed results, prerequisites and owner actions | PASS — final report delivered | final message |

Hard constraints: no H2, no physical module insertion/removal, no production configuration
mutation, no reboot/reset/recovery-mode entry, no firmware/bootloader change, no forced
loading/unloading or ABI bypass, no security waiver, no other-repository modification.
