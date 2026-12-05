# H3 requirements

## Baseline and authorization boundary

Baseline HEAD: `15265b753da5640598399553c8d653f26339f63f`. H2 is accepted as PASS.
H3 establishes actual SRv6 packet-forwarding correctness on physical MT7621 hardware using a
completely isolated, temporary network topology.

Off-device preparation is authorized by this brief. Physical execution requires separate
explicit owner authorization, renewed recovery-readiness confirmation and an appropriate
maintenance window. H3 authorization is not inferred from H2. The stock-core validator
residual remains unwaived for production deployment.

## Exact candidate

SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes,
vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`. If the implementation changes, stop
and reassess the applicable H1/H2 qualification requirements.

## Off-device rehearsal

Adapt the existing qualified Malta forwarding harness into a resource-bounded
physical-router test harness. Avoid unnecessary new infrastructure. Use four disposable
network namespaces:

1. source and SRv6 ingress;
2. intermediate segment endpoint;
3. terminal service endpoint;
4. destination workload.

Connect them exclusively through dedicated veth pairs. Use documentation-only IPv6 prefixes
and namespace-local routing tables. Rehearse the exact proposed command sequence on Malta,
including setup, forwarding assertions, failure handling and teardown. Verify compatibility
with the actual EdgeOS iproute2 version and available utilities. Identify additional
kernel-module dependencies, including veth or dummy. Do not silently introduce additional
physical module loading into the experiment. Use a previously qualified non-loopback SID
route anchor.

## Physical preconditions

Before mutation, confirm and record:

- exact firmware, kernel and candidate identity;
- successful H2 baseline;
- independent wired recovery access and local power access;
- owner presence;
- offline recovery package availability;
- no concurrent VXLAN, SADR, FRR or other qualification experiments;
- production connectivity observer;
- sufficient memory, storage and CPU headroom;
- no unexpected existing SRv6 routes or conflicting namespace names.

Capture production invariants. Establish continuous kernel-log collection to Jayne before
inserting the module. Record kernel taint independently from the module inventory. Stop if
any prerequisite fails.

### Insertion gates

P0 is the pre-insertion gate: exact target and candidate identity, module absent, no
seg6/seg6local routes, module inventory/refcount/taint baseline, production invariants
hashed, recovery package verified, owner/observer/window confirmed and no conflicting
`h3*` state. P1 is the post-insertion gate: one normal insertion returned 0, module identity
and refcount 0, taint recorded, no routes or sysctl changes, and all production invariants
unchanged. The harness starts only after P1 passes.

## Isolation requirements

All experimental interfaces must remain inside the dedicated test namespaces. Never attach
them to production bridges, `switch0`, physical Ethernet interfaces, VLANs, VXLAN devices or
existing namespaces. Do not configure production routes, RPDB rules, firewall rules, BGP
sessions or existing interfaces. Apply IPv6 forwarding, SRv6 enablement and tunnel-source
configuration only within experimental namespaces. Verify the namespace context of every
mutating command. Do not enable SRv6 globally in the initial network namespace. Ensure no
experimental SID or workload prefix is reachable from the production network. No FRR
activation. No persistence.

## Incremental functional qualification

Use one qualified module insertion and one normal removal. Proceed through the following
checkpoints only after the preceding checkpoint passes. A failed checkpoint aborts the
experiment at that checkpoint.

### H3-A — Baseline namespace forwarding

Create the isolated topology. Verify ordinary IPv6 connectivity, neighbor discovery and
routing. Verify production connectivity and unchanged production routing state.

### H3-B — Single-segment forwarding

Exercise SRv6 encapsulation, End.DT6 service termination, actual UDP delivery, exact inner
source and destination preservation and successful forwarding through the intended service
routing table. Capture the outer IPv6 packet, SRH and decapsulated packet. Verify actual
application delivery rather than relying on route-installation success.

### H3-C — Multi-segment forwarding

Exercise End, End.X, at least one intermediate SID, terminal End.DT6 and TCP and UDP
delivery. Verify destination-address and Segments Left transitions through packet capture.
Do not exercise unsupported compressed-SID behaviors.

### H3-D — Service isolation and recovery

Exercise independent routing tables with overlapping prefixes, an empty service table, an
unreachable destination, absence of unintended main-table fallback, route withdrawal and
expected delivery failure, and route reinstallation and delivery recovery. Explicitly verify
the selected SID and source address for every discriminating test. Reuse the corrected
SR-III-C isolation assertions.

### H3-E — MTU and error handling

Perform a small bounded set of tests for encapsulation overhead, IPv6 Packet Too Big,
unreachable destinations and expected forwarding failures. No throughput or packet-rate
benchmarking.

## Runtime monitoring and abort policy

Continuously observe the kernel diagnostic stream, CPU utilization and system load,
available memory, module reference count, production BGP adjacency, production management
reachability, independent production connectivity and existing VXLAN state. Use the
qualified H2 resource thresholds as a conservative starting point. Define maximum experiment
duration, packet counts and per-command timeouts before execution.

Abort on unexpected kernel WARNING, BUG, Oops or refcount diagnostics; unexpected production
route, RPDB, firewall or configuration changes; production connectivity degradation;
unexpected module references; resource exhaustion; any failed forwarding checkpoint; or any
violation of the namespace isolation boundary. Do not automatically retry a failed physical
experiment. Preserve evidence and stop at the failing checkpoint.

## Teardown

Terminate experimental userspace processes. Remove experimental routes and SID state. Remove
experimental interfaces and namespaces. Allow normal deferred kernel references to drain.
Verify module ownership and reference count before normal removal. Perform one normal
removal. Never force module removal. If unexpected references remain, stop and coordinate
recovery with the owner.

Verify experimental namespaces, interfaces, routes and SIDs are absent; the module is
absent; production invariants are preserved; no unexpected additional modules are present;
no persistent files or autoload configuration remain; and independent production
connectivity is restored to baseline. Preserve private logs on Jayne before cleaning
temporary staging files. Document expected persistent kernel taint separately.

## Evidence and repository workflow

Produce a rehearsed physical qualification harness, exact execution runbook, candidate
identity manifest, per-checkpoint results, publication-safe packet captures or decoded packet
evidence, kernel diagnostic evidence, resource observations, production-invariant comparison
and teardown and cleanup evidence. Suggested locations: `docs/phase-h3/` and
`manifests/h3/`.

Record PASS, FAIL, BLOCKED, ABORTED or NOT TESTED independently for every checkpoint. Publish
only audited, publication-safe evidence to the existing development branch. Update draft
PR #1. No merge, release, tag or binary publication.

## Decision gate

H3 PASS requires actual physical packet forwarding, successful discriminating isolation
tests, normal teardown and preservation of production invariants. A successful module
insertion or route installation alone is insufficient. Physical qualification does not
establish production security readiness, hardware acceleration or general SRv6 standards
compliance. Stop at the H3 decision gate. Do not proceed to H4, external interoperability,
performance testing or production deployment.
