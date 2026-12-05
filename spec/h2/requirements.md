# H2 requirements

## Authorization

H2 was authorized exclusively for one temporary insertion and one normal removal of the
qualified standalone SRv6 module, conditional upon confirmed owner recovery readiness and a
maintenance window. Before execution the owner confirmed: physical presence; independent
wired recovery access; local power access; the verified offline recovery package; acceptance
of the possibility of a shared-kernel panic, deadlock and temporary Internet outage; and
review of the insertion-only security assessment. The stock-core validator residual was not
waived for active SRv6 forwarding or production deployment.

## Exact candidate

SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes,
vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`. The exact artifact and running
firmware identity were verified immediately before execution.

## Execution

Follow the committed H2 runbook: fresh read-only baseline; recovery/resource preconditions;
staging the exact module in RAM-backed temporary storage; one normal insertion; verification
of registration, ownership, refcount and the absence of unexpected configuration or
dataplane changes; 300 seconds of observation with an independent connectivity observer;
one normal removal if safe; post-removal invariant and connectivity verification; private
evidence preservation on Jayne; removal of temporary files and verification of no
persistence.

No additional insertion attempt was permitted after a failure. No forced removal, no ABI
bypass and no blind continuation after management-connectivity loss were permitted.

## Hard constraints

No SRv6 routes or SIDs; no experimental SRv6 packet transmission; no sysctl changes; no
network namespace or interface creation; no FRR activation; no production BGP changes; no
firewall or RPDB changes; no changes to existing VXLAN or SADR state; no persistent
installation; no autoload configuration; no forced module loading or removal; no ABI bypass;
no firmware or bootloader changes; no unattended reboot or recovery operation; no concurrent
experiments; no public disclosure of production topology or private recovery data.

## Evidence

The exact tested artifact identity; the pre-insertion baseline; the insertion return status;
the module reference count; the kernel diagnostic delta; CPU and memory observations; the
independent connectivity observations; the route, RPDB, sysctl and firewall invariants; BGP
and VXLAN coexistence; the removal return status; the post-removal baseline; and the cleanup
verification. Publication-safe evidence is committed; private full logs remain on Jayne.

## Classification

PASS, FAIL, BLOCKED or ABORTED. A successful insertion is not sufficient for PASS; normal
removal and post-experiment verification are mandatory.
