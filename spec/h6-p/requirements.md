# H6-P — native EdgeOS product qualification requirements

Status: **PREPARATION COMPLETE — PHYSICAL CAMPAIGN NOT STARTED.**
Baseline HEAD: `763d1c3` (H6 off-device qualified; physical product
qualification outstanding).

H2–H4 remain PASS. H5 remains PARTIAL — MEASURED AND SAFETY-LIMITED.
The exact kernel candidate is frozen at SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`,
size 19,452 bytes. Configuration, reconciler, template and package changes
are allowed; kernel implementation changes are not.

## R1 — Authority and gates

- A bounded physical campaign is authorized subject to one consolidated
  confirmation of recovery readiness, maintenance window and independent
  monitoring.
- No reboot, no `save`, no production startup configuration, no external SID
  exposure, no firmware/kernel change, no security waiver, no H7, merge, tag
  or release.
- Stop on unexplained kernel faults, production disruption, unsafe cleanup or
  the approved window ending.
- Autonomous retries are allowed only after an understood integration defect,
  a successful off-device correction and independently verified restoration.
- No concurrent EVPN, VXLAN, SADR, FRR or other physical qualification
  activity.

## R2 — Actual EdgeOS userspace

Verify against the vendor configuration engine and executable environment:

- template grammar, flag nodes and `disabled` semantics;
- working and active configuration access with the actual API family names;
- `end:` / `commit:expression` execution and error propagation;
- operational command registration and argument evaluation;
- commit, rollback and commit-confirm behavior;
- boot and post-configuration hook registration;
- package installation, dependency handling and removal.

A Python/fixture pass or package extraction is not proof of native EdgeOS
behavior. Behavior that cannot be reproduced off-device is named and verified
physically.

## R3 — Package lifecycle

Before installation: verify firmware/kernel identity, package hashes,
supported-platform checks, storage/resources, package-manager idleness,
recovery ownership, production configuration/package inventory and
operational invariants.

Install exactly the two experiment packages. Installation alone must not:
load `srv6_core`, activate routes/SIDs, change forwarding settings, expose a
SID locator, install firewall state or modify unrelated configuration.

Verify native configuration-tree and operational-command availability,
installation idempotence and dependency handling. Do not upgrade or remove
unrelated packages.

## R4 — Native CLI configuration

Use the actual EdgeOS CLI/wrapper for primary qualification, not direct
reconciler calls. Exercise underlay, underlay-local, local/remote locators,
tunnel-source, segment lists, encapsulation routes, End, End.X, End.DT6,
service routing tables, trusted interfaces/sources, rate-limit and disabled
state. Verify commits, kernel routes/SIDs, module, firewall and operational
output. Exercise incremental commits, repeated commits and invalid rejection.
A failed commit must not leave partially activated forwarding state.

Do not save experimental configuration into the production startup
configuration.

## R5 — Functional forwarding

Reuse the established H4 macvlan/VXLAN laboratory topology. Demonstrate
bidirectional traffic through state created by the native CLI:

- IPv6 underlay connectivity;
- single-segment encapsulation/termination;
- End.X and multi-segment forwarding;
- End.DT6 service-table selection;
- TCP and UDP delivery;
- service isolation;
- route withdrawal/restoration;
- correct operational status.

The native package must own and manage the experimental forwarding state; no
silent fallback to the H4 harness for forwarding state.

## R6 — Security boundary

Audit and test the installed firewall policy: protection before SID
activation, preservation during withdrawal, trusted ingress/source matching,
locator containment, unauthorized SID invocation, pre-encapsulation and
post-decapsulation policy, necessary IPv6 control traffic, ACCEPT/RETURN
interactions, LOCAL/filter-INPUT behavior, SRH-less packets, fragments
including non-first fragments, and HBH limitations.

Do not classify SRH-less traffic automatically as malformed; distinguish
valid SRv6 behavior from unauthorized SID invocation. Determine whether a
LOCAL/INPUT policy is required. Use discriminating positive/negative
controls. Do not inject malformed or security-research traffic into
production interfaces. Preserve the stock-core validator residual as
unwaived. No public SID exposure.

## R7 — Rate limit

Qualify the `rate-limit pps|burst` controls at deliberately low offered rates:
enforcement, burst behavior, counter attribution, scope, no unintended
limitation of ordinary production traffic, idempotent updates and safe
removal. Determine whether the rule acts early enough to reduce SRv6
processing load. Do not claim protection against every CPU-exhaustion path
and do not run saturation benchmarks.

## R8 — Transactional lifecycle

Exercise initial activation, identical repeats, segment-list/route/SID/
service-table/trust/rate-limit changes, disable/re-enable, deletion, partial
application failure and reconciliation after missing experiment-owned state.
Security protection must remain installed while reachable forwarding state
remains. Never flush unrelated routes/rules; never force module removal;
retain recovery tooling on failed cleanup. Use off-device failure injection
where physical injection would endanger the router.

## R9 — Boot, upgrade and restoration

Verify boot/post-configuration hooks as faithfully as possible off-device;
determine `/var/lib` persistence. Prepare a separate reboot-qualification
runbook and record physical reboot as **NOT_TESTED** until separately
approved and executed. Qualify package upgrade/rollback without a different
kernel candidate.

At the end: disable/delete the experimental native configuration, commit,
verify all experiment routes/SIDs/firewall state absent, module references
drained and normal removal performed; remove both packages and experiment
templates/hooks; verify production configuration and VXLAN/SADR/BGP/firewall
invariants unchanged; preserve private evidence.

## R10 — Resource and safety policy

- Starting MemAvailable ≥ 80 MiB.
- Pre-insertion MemAvailable ≥ 72 MiB.
- Runtime warning at 64 MiB; hard abort at 48 MiB.
- Retain storage, kernel-diagnostic and connectivity requirements.
- Use the established watchdog and recovery methodology.
- Stop within the approved maintenance window.

## R11 — Deliverables

Physical package lifecycle evidence, native configuration/operational
transcripts, packet-forwarding evidence, security-boundary results,
rate-limit results, transaction results, removal/restoration evidence,
updated compatibility/limitation documentation, exact package and execution
identities and separate reboot requirements. Preserve H2–H6 records. Run
`make check`, package validation, publication audit and applicable CI; commit
and push without force to draft PR #1.

## Decision gate

Distinguish native product implementation, physical package/CLI
qualification, functional forwarding, security limitations, reboot/
persistence and production readiness. Do not claim full physical
qualification if reboot or another mandatory requirement is untested. Stop
before production reboot, permanent installation, production activation or
H7 physical integration.
