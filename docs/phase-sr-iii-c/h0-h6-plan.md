# SR-III-C single-device physical qualification plan (H0-H6)

The production ER-X is the eventual physical target. No hardware level is
authorized by SR-III-C; each requires separate authorization. This replaces
the former assumption that a spare ER-X is an architectural prerequisite.

## Progressive levels

### H0 — Read-only baseline
Record existing firmware, kernel ABI/vermagic, production routes, policy
rules, firewall, BGP/VXLAN state, module inventory, memory/storage, offload
state and management reachability. No mutation.

### H1 — Off-device prerequisite qualification
Exact vendor artifact build and hash, generic MIPS forwarding, module
lifecycle, applicable security analysis and rollback planning. This phase's
G6/G7/G10/G8/G9 evidence supplies most of the kernel/dataplane part; H1 still
needs the exact vendor artifact, the recovery package and the security
decision.

### H2 — Temporary module insertion
No persistence. No production routes. No changes to existing interface SRv6
settings. No FRR activation. No kernel image or vendor IPv6 module
replacement. The only intended mutation is temporary loading of the qualified
standalone module. Requires H1 completion and a separately authorized
maintenance window.

### H3 — Namespace-local forwarding
Disposable namespaces, virtual Ethernet, synthetic SID prefixes and
independent routing tables. Namespace-local sysctls only. No production
interface attachment.

### H4 — Dedicated external interoperability
Isolated connectivity to Jayne. No production routing advertisements and no
changes to established BGP sessions.

### H5 — Performance and acceleration
Bounded throughput testing; CPU, memory, softirq and HWNAT observations;
explicit measurement of coexistence with ordinary production forwarding.

### H6 — Production lifecycle
Persistent configuration, native EdgeOS integration, FRR integration,
security enforcement, recovery and upgrade behavior.

## Recovery requirements before H2

- Verified backup and restoration procedure for the exact running firmware and
  configuration.
- Independent means of local recovery if network management fails.
- Documented maintenance window.
- Exact candidate artifact hash and build provenance.
- Available memory/storage thresholds and pre-flight checks.
- Immediate abort conditions.
- Pre-change and post-change production baselines.
- Expected module reference ownership (routes/lwtunnel states pin the module).
- Safe cleanup procedure and verification that the module cannot autoload
  after reboot.
- Reboot recovery behavior.
- Explicit acknowledgement that namespaces do not isolate shared-kernel
  faults, and that no automated rollback script can recover every kernel panic
  or deadlock.
- No second ER-X is required as an architectural prerequisite. If independent
  local recovery cannot be established, that is a genuine hardware
  authorization blocker.

## H2 eligibility (not production readiness)

- Dataplane on the generic MIPS reference: **PASS** (G6/G10).
- Lifecycle/unload/refcount/RCU: **PASS** (G7; allocation-failure injection
  NOT TESTED because the builds lack fault injection).
- Restricted firewall model: **PASS for the locator/interface/inner-FORWARD
  properties**, with SRH-presence negation NOT EXPRESSIBLE and Hop-by-Hop
  forms dropped by the native stack (G8).
- FRR control plane: **BLOCKED** at the northbound/staticd path (G9); not a
  prerequisite for an isolated module-load experiment.
- Strategy B: **NOT SELECTED**; the stock-core residual is unwaived.
- Kernel-safety risks relevant to H2: no KASAN/lockdep/kmemleak finding on the
  tested lifecycle and dataplane paths.

H2 is **BLOCKED** by the unwaived stock-core security residual, the absence of
a verified backup/independent-recovery package, and the missing exact vendor
artifact/deployment authorization and vendor-image recovery package. The remaining minimum prerequisites are H1
completion, the recovery package, the security decision and the separate
maintenance authorization. H2 is not production readiness; hardware
eligibility is evaluated separately from the H6 production gate.
