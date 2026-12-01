# H4-R2 requirements — physical deployment safety correction

Status: **OFF-DEVICE CORRECTION PHASE. NO PHYSICAL H4 EXECUTION AUTHORIZED.**

Baseline: `6544781f7854ae051cfef82108aa3a517b3de21a`, branch
`sr-iv-b/h2-readiness`. H2/H3 and the accepted H4 off-device functional evidence remain
valid within their recorded scopes. The exact candidate remains the H2/H3-qualified vendor
artifact `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes,
vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`. No SRv6 implementation change is
authorized unless a newly demonstrated defect requires one.

## R2.1 — Implementation freeze

Retain the qualified artifact and the H3 Malta reference for emulation. Preserve all prior
evidence. Do not load the exact artifact on Malta by force or substitute the candidate.

## R2.2 — Teardown ordering

Correct the harness, runbook, security documentation and abort paths. The required order is:

1. Stop experimental traffic and userspace processes.
2. Remove or disable all externally reachable experimental service and SID routes.
3. Verify experimental SIDs are no longer invocable.
4. Remove remaining experimental forwarding state.
5. Restore SRv6/forwarding settings while protective boundaries remain in place.
6. Remove experimental interfaces and namespaces where applicable.
7. Verify no experimental forwarding exposure remains.
8. Remove experiment-owned boundary jumps and chains.
9. Verify module references have drained.
10. Perform normal module removal.
11. Compare production invariants and complete cleanup.

Never remove a security boundary while the corresponding protected forwarding state remains
reachable. Use exact route ownership, not a blanket protocol flush. If route removal or
restoration fails, retain the protective boundary and stop. Exercise failure injection at
multiple teardown checkpoints and verify normal completion, partial setup, assertion
failure, timeout and preserve-mode abort.

## R2.3 — Eliminate Jayne initial-namespace forwarding changes

Prefer namespace-confined SRv6 forwarding on Jayne. Investigate direct isolated Layer 2
attachment to the existing VNI 900 transport using existing bridge connectivity, macvlan,
IPvlan L2 or another narrowly scoped reversible mechanism. Do not move, repurpose or
reconfigure an existing production interface or VXLAN; do not modify Unraid. The desired
properties are: no initial-namespace IPv6 forwarding change, no `accept_ra` change, no
production default-route change, no initial-namespace locator routes, no initial-namespace
`H4_HOSTFWD` chain, no persistent change, and all SRv6 route/service processing confined to
the experimental namespace. Qualify ND, multicast, FDB, MTU, bidirectional transport,
multi-segment forwarding and teardown in disposable environments. If confinement is
impossible, report the precise blocker and the minimum alternative host mutations; do not
automatically select the old host-forwarding plan.

## R2.4 — Minimize ER-X global settings

Audit the exact vendor source and standalone module dependencies on
`net.ipv6.conf.all.seg6_enabled`, `default.seg6_enabled`, interface `seg6_enabled`, global
and interface forwarding, `tunsrc`, and existing production interface settings. The stock
v4.14 `ipv6_srh_rcv()` checks global and ingress-interface `seg6_enabled`; the separate
`seg6_local.c` LWT implementation does not reference `seg6_enabled`. Establish the actual
behavior of the qualified implementation with an off-device matrix covering global/ingress
combinations and encapsulation, End, End.X, End.DT6, multi-segment and SRH-less paths.
Determine whether H4 can operate without globally enabling stock-core SRH reception, and
which forwarding/tunnel-source changes are genuinely necessary. Do not change defaults for
future production interfaces. For any necessary global mutation document the exact setting,
existing value, required value, reason, scope, exposure, containment and restoration. The
stock-core security residual remains unwaived.

## R2.5 — Firewall integration review

Treat the executable harness as the proposed source of truth, subject to independent
review. Correct the illustrative `security-boundary.md` snippet and prefer documentation or
rule manifests generated from the authoritative implementation. Review every rule for
interface scope, exact prefixes, chain ordering, interaction with existing production
rules, control-plane traffic, fragment handling, ownership and deterministic deletion.
Determine for each ACCEPT whether terminating traversal is intentional; use RETURN where
traffic must resume the parent chain, and prove packet behavior with representative
pre-existing production-policy sentinel rules. Eliminate unnecessarily broad
documentation-prefix filtering; reconcile `/48` and `/64` locator scopes; restrict
permissions/drops to exact prefixes and interfaces. Determine whether the overlay-wide
FORWARD catch-all affects legitimate existing traffic. Document that VXLAN remote/source
matching is not cryptographic authentication and keep the single-peer laboratory trust
model. Avoid positional deletion, blanket flushing and replacing the complete production
firewall; verify effective policy before activating SIDs.

## R2.6 — Physical-plan equivalence

Resolve the discrepancy between the namespace-confined rehearsal and the host-level
physical plan. Create a machine-readable mutation manifest describing every intended
physical action: target system, namespace, object identity, before state, intended state,
ownership, cleanup action, required authorization and rehearsal evidence. Include all
routes, interfaces, sysctls, tunnel-source settings, firewall chains and module operations.
The final rehearsal must execute the same logical mutation sequence and teardown ordering as
the proposed physical run. Document unavoidable Malta/physical-ER-X differences and do not
describe a materially different reference topology as complete physical-plan qualification.

## R2.7 — Final qualification

Execute the corrected full H4 rehearsal twice from clean environments; require all
mandatory H4-A..H4-G assertions; retain the hardened negative receiver. Execute normal
teardown, abort-mode drill, preserve-mode drill, partial-setup failure, route-removal failure
with boundary retention, production-policy preservation assertions, and host
forwarding/default-route invariant checks. Preserve the four classified observations
separately; do not promote them to security PASS results. Independently review the final
mutation manifest, executable harness, firewall rules, teardown ordering and evidence, and
resolve all blocking findings.

## R2.8 — Owner authorization package

After successful qualification, provide one concise package containing the exact candidate
and execution commit; selected transport/topology; every proposed physical mutation; exact
firewall rules and insertion points; required ER-X global settings, if any; confirmation
that Jayne initial-namespace forwarding/default routes remain unchanged, or a precise
separately authorizable exception; exact cleanup sequence; remaining security limitations;
and required owner confirmations. Do not perform physical H4.

## Hard constraints

No physical module loading/removal; no production-router mutation; no production host
forwarding or default-route changes; no modification of existing VXLAN/SADR/EVPN/FRR
configuration; no Unraid/Kubernetes changes; no firmware/bootloader changes; no forced
module loading or ABI bypass; no security waiver; no additional hardware acquisition; no H5
execution. Stop at the corrected H4 authorization gate.
