# H4 requirements — physical ER-X to modern Linux SRv6 interoperability

## Baseline and authorization boundary

Baseline evidence HEAD: `e4dc4b879d65d1d597b7c1628fb4f3eb744c751a`. H3 execution HEAD:
`032f4899f96ccf628d3ca32b9dcf65f0c542219f`. H3 is accepted as PASS for the isolated
physical experiment. The H2/H3 candidate is frozen at SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`.

H4 demonstrates actual bidirectional SRv6 service interoperability between the physical
ER-X and a contemporary native-Linux endpoint (Jayne). Strategy A continues: the vendor
kernel and `ipv6.ko` are not replaced. No additional physical hardware is required.

This brief authorizes off-device preparation only: evidence preservation, read-only
discovery, topology and security design, harness adaptation, rehearsal, runbook and
manifest preparation. No physical mutation is authorized by this phase. Physical execution
requires renewed explicit owner authorization, a confirmed maintenance window, an
independent observer and separate approval of the active-SRv6 security scope. Preparation
must stop at the authorization gate; execution, if authorized, must stop at the H4 decision
gate. H5 is out of scope.

H4-R1/H4 preflight closure (2026-12-01): the off-device rehearsal passes two hardened runs
at 98 pass / 0 fail / 4 classified observations and 12 repeated H4-F checkpoints at
184 pass / 0 fail (180 H4-F records plus 4 teardown records), plus the abort/preserve drill and the 6/0 inheritance probe. The
original negative-receiver flake is preserved and reproduced with a deliberately delayed
receiver start; the readiness/output residual is resolved. The original 37/27 failure was a
harness policy-placement defect (the kernel's seg6 `ENCAP` input redirect runs before filter
`FORWARD`), not an SRv6 implementation defect. The candidate and its behavior are
unchanged; physical execution remains unauthorized and the owner gate is prepared —
awaiting owner.

## R1 — Evidence preservation

Preserve H2 and H3 evidence unchanged. Verify the H3 physical packet evidence, artifact
hashes, qualification manifests and the execution-to-evidence commit relationship. Account
for all 151 H3 checks. Record the kernel taint as a bitmask and distinguish pre-existing
taint from module-specific taint. Do not repeat H3 without cause.

## R2 — Read-only topology discovery

Inspect the existing ER-X, Jayne and relevant virtualization connectivity using only
authorized read-only operations. Determine whether an isolated path exists through an
unused physical Ethernet path, an existing dedicated laboratory network, an isolated
virtual network or a separately authorized dedicated VLAN. Prefer the least invasive
option that exercises genuine external packet ingress and egress on the ER-X.

Do not assume an interface is unused because it has no address: inspect switch membership,
VLAN membership, bridge membership, firewall relationships and management dependencies. Do
not repurpose a production interface or move one into a namespace without explicit
authorization. Do not modify Unraid, existing virtual networks, production trunks or
Kubernetes infrastructure during discovery. If no suitable transport exists, report the
minimum owner changes required.

## R3 — Reference topology

Construct two SRv6 provider-edge endpoints: the physical ER-X using the qualified
standalone module, and Jayne using contemporary native Linux SRv6. Provide at least two
independent IPv6 service networks at each endpoint where practical: independent service
namespaces with independent routing state, deliberately sharing one service destination
prefix so that H4-E can discriminate table selection. Use synthetic IPv6 prefixes,
dedicated SID locators and independent service routing tables.

The exercised behavior includes IPv6 underlay connectivity, SRv6 ingress encapsulation,
intermediate segment processing, End.DT6 service termination, bidirectional TCP and UDP
communication and discriminating service-table isolation. Ordinary production routing
stays completely separate. H4 uses static programming only; FRR is not a prerequisite.

## R4 — Off-device rehearsal

Reuse the successful SR-III-C connected interoperability harness and the H3 physical
harness, adapting only what the selected H4 topology requires. Rehearse setup, bidirectional
connectivity, SRv6 packet forwarding, boundary enforcement, route withdrawal and recovery,
normal cleanup and abort behavior.

Use the exact qualified vendor module artifact. No implementation change is permitted
unless a demonstrated defect requires one; a changed candidate requires renewed applicable
qualification. The rehearsal uses a separate H4 build tree and records the kernel
configuration identity, the new `vmlinux`/`ipv6.ko` hashes and the exact vermagic match. A
`-UBNT` localversion rebuild is used only so that the exact vendor artifact can be loaded
with one ordinary `insmod`; loading is never forced. If the exact artifact is rejected,
record the reason and use the previously qualified Malta reference build, exactly as H3
did; the physical run still uses the exact artifact.

## R5 — Security boundary

H4 introduces external packet ingress and therefore differs materially from H3. Establish
an isolated trusted experimental SRv6 domain. Before activating service SIDs:

- verify that experimental locator prefixes cannot be reached from production or WAN
  interfaces;
- establish ingress-interface and locator-prefix filtering on the experimental path;
- verify that unauthorized traffic cannot invoke experimental service SIDs;
- verify inner-packet forwarding policy;
- account for SRH-less encapsulated packets;
- account for fragmented traffic and relevant extension headers.

Do not rely exclusively on SRH-presence matching. Do not expose experimental service SIDs
to the public Internet or ordinary production networks. The previously qualified
PREROUTING-only enforcement model must not be confused with ordinary outer INPUT/FORWARD
filtering.

The VXLAN underlay is not authenticated. Treat the overlay as a single-peer trusted segment,
restrict the accepted outer source to the expected peer, and require owner confirmation that
no other host or experiment can inject the VNI. Verify that service namespaces cannot
forward to production destinations: no default route, service-prefix-only routes and a
service-veth ingress policy. Define which SRH-less variants are PASS and which are
recorded-only; SRH-presence negation is never a boundary PASS criterion. Explicitly
acknowledge that `all.seg6_enabled` is the global SRH gate, that the kernel takes the minimum
of the all and per-device values, that every ER-X interface's value is captured and all are
0 except the overlay, and that the value is restored at teardown. The H4 locator/source
boundary is the only scoping control.

Determine whether all required controls can be confined to experimental namespaces. If
effective containment requires modifying a production firewall, stop and request separate
authorization. The stock-core validator residual remains unwaived for production; assess
its relevance to the proposed isolated H4 exposure and require explicit approval before
execution.

## R6 — Physical execution authorization

Prepare the complete H4 runbook before requesting physical authorization. It must include
the selected connectivity architecture, exact intended physical and virtual interface
mutations, required kernel modules, firewall and routing changes, resource requirements,
maximum duration, packet limits, recovery arrangements, cleanup sequence and independent
production monitoring. Reuse the successful H3 recovery and monitoring methodology.

Require renewed owner authorization and maintenance-window confirmation before execution.
State explicitly that no physical mutation is authorized by the preparation phase.

## R7 — Checkpoints

After separate authorization, execute the following checkpoints sequentially. A failure
aborts at that checkpoint; no automatic physical retry is permitted.

### H4-A — Underlay

Establish isolated native IPv6 connectivity between the ER-X and Jayne. Verify
bidirectional packet delivery, neighbor discovery, MTU and routing. Verify production
invariants.

### H4-B — ER-X to Jayne

The ER-X performs SRv6 encapsulation. Jayne performs native SRv6 termination. Verify outer
and inner packet contents and actual TCP and UDP delivery.

### H4-C — Jayne to ER-X

Jayne performs native SRv6 encapsulation. The ER-X performs End.DT6 termination. Verify
actual service-table selection and delivery.

### H4-D — Multi-segment forwarding

Demonstrate at least one intermediate SID. Verify destination-address and Segments Left
transitions at the relevant observation points. Exercise End.X on the physical ER-X where
applicable.

### H4-E — Service separation

Use overlapping service destination prefixes in independent routing tables. Demonstrate
correct service selection in both directions. Verify the absence of unintended main-table
fallback and cross-service delivery. Include a main-table decoy and a table-less-SID
self-test so that a mis-selected or table-less SID, or a main-table encap error, is
observable; an empty service table must blackhole, not fall back.

### H4-F — Recovery and error handling

Exercise route withdrawal, expected delivery failure, route restoration, successful
delivery recovery, ICMPv6 unreachable, Packet Too Big and PMTUD. Use bounded functional
traffic only.

### H4-G — Experimental boundary enforcement

Verify that unauthorized SID invocation is rejected at the intended experimental boundary.
Include SRH-bearing and SRH-less cases. Use discriminating positive controls and
counter-backed negative assertions. Do not send test traffic into production networks.

## R8 — Monitoring

Continuously collect kernel diagnostics, available memory, CPU load, module references,
production BGP state, VXLAN state, production management reachability and independent
production-connectivity observations. Verify production invariants between checkpoints.
Verify that the temporary boundary chains, their jump position and their rule-set hash are
unchanged; abort on any firewall regeneration or reorder.
Abort on unexpected diagnostics, failed forwarding assertions, resource exhaustion,
connectivity loss or isolation violations. Do not perform automatic physical retries and
do not run saturation or sustained-throughput testing.

## R9 — Teardown

Remove all experimental routes, SIDs, interfaces, namespaces and userspace processes.
Restore any explicitly authorized temporary test-link configuration, including the
`all.seg6_enabled`/interface `seg6_enabled` values and the host forwarding sysctls. Verify
that deferred references drain. Unload the standalone module normally; never force
removal. Verify that
both ER-X and Jayne return to their intended pre-experiment state. Preserve private raw
logs before temporary-file cleanup. Verify no persistence, autoload, route leakage or
production change.

## R10 — Evidence

Produce the H4 topology diagram, selected transport architecture and rationale, exact
execution runbook, reference rehearsal results, candidate manifests, bidirectional packet
captures, decoded SRH and SID transitions, service isolation evidence, PMTUD and ICMPv6
evidence, security boundary evidence, production invariant comparisons, resource and
diagnostic observations and cleanup evidence. Publication-safe artifacts belong under
`docs/phase-h4/` and `manifests/h4/`. Do not publish production topology or sensitive
captures.

## R11 — Acceptance

H4 PASS requires actual external bidirectional packet forwarding between physical MT7621
hardware and contemporary native Linux SRv6. Independent tests on the two systems do not
qualify interoperability. Successful route installation alone does not qualify forwarding.
Require successful isolation, error handling, boundary enforcement and normal teardown
within the tested scope.

H4 does not establish hardware acceleration, production readiness, general standards
compliance, compressed-SID support or complete multi-tenant VRF isolation.

## Hard constraints

- No additional hardware acquisition requirement.
- No unauthorized physical mutations.
- No production route advertisements.
- No production BGP changes.
- No Kubernetes configuration changes.
- No FRR activation during physical H4.
- No changes to existing VXLAN or SADR state.
- No firmware or bootloader changes.
- No forced module loading or removal.
- No persistent installation.
- No security waiver.
- No performance saturation testing.
- No merge, release, tag or binary publication.

Commit and push publication-safe preparation work to the existing draft PR. Stop at the
H4 authorization gate. After separate execution authorization, stop at the H4 decision
gate. Do not proceed to H5.
