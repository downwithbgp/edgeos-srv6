# ADR-0006: Single-device deployment strategy for the production ER-X

Status: **accepted for SR-IV planning.** This ADR does not authorize H2, physical module
loading, a maintenance window or any production-router mutation.

## Context

- The sole physical qualification target is the existing production ER-X (ER-e50,
  EdgeOS 3.0.1 build 5862409, Linux `4.14.54-UBNT`). A spare-hardware acquisition is not
  an architectural prerequisite.
- Strategy A — a standalone module built against the exact vendor tree, leaving the stock
  kernel and `ipv6.ko` in place — is the reference architecture (ADR-0001, ADR-0002).
- SR-III-C established generic x86-64 and Malta MIPS runtime evidence, an exact vendor ABI
  build, a restricted firewall model and a blocked FRR path. The stock-core security
  residual is unwaived. H2 was blocked (ADR-0005).
- A documented recovery procedure is not a rehearsed restoration. The single production
  router must not be subjected to a destructive recovery rehearsal as a routine
  prerequisite.

## Decision

1. **Single-device progressive model.** Qualification proceeds through H0 read-only
   baseline, H1 off-device prerequisites, H2 temporary module insertion, H3
   namespace-local forwarding, H4 dedicated external interoperability, H5 performance and
   H6 production lifecycle. Each level requires separate authorization.
2. **H2 is bounded and non-persistent.** The only intended mutation is temporary loading
   of the qualified standalone module. No routes, SRv6 traffic, interface modification,
   production BGP change, FRR activation, persistent installation, automatic loading after
   reboot, or forced loading/removal. The module is unloaded normally and temporary files
   are removed.
3. **H2 eligibility uses three relevant axes:** exact-candidate reproducibility,
   temporary-insertion safety (shared-kernel, lifecycle and insertion-only security
   scope), and recovery readiness. Publication, FRR integration and active SRv6 service
   are **not** H2 prerequisites and must not gate the isolated experiment.
4. **Recovery readiness is a hard prerequisite.** Before H2: a verified configuration
   backup, exact firmware identity and a matching image where available, stock module
   identity, an independent local recovery path, documented restoration order and expected
   post-recovery state. If an independent local recovery path cannot be established, H2 is
   blocked. The residual recovery risk is reported explicitly, not waived.
5. **No firmware, bootloader or boot-configuration change; no reboot; no destructive
   recovery testing.** No ABI bypass, private symbol hack, or security waiver.
6. **Strategy B remains unqualified and is not selected.** It is elevated only if a
   demonstrated security or correctness requirement cannot be met by Strategy A. No
   physical `ipv6.ko` replacement is authorized.
7. **Production readiness remains false.** H2 eligibility is not production readiness, and
   a successful H2 would not authorize active SRv6 service or H6 deployment.

## Consequences

- H2 still requires a maintenance window, a verified recovery package, measurable abort
  criteria and an explicit security decision on the stock-core residual.
- A shared-kernel panic or deadlock may be unrecoverable through the network. H2 requires
  physical local access and an independent wired management path; that is a genuine
  hardware authorization prerequisite, not a paperwork item.
- FRR and SID-anchor work proceed independently. A missing vendor feature (for example, a
  dummy device) may block FRR SID programming without blocking the kernel insertion
  experiment.
- If the candidate artifact cannot be reproduced exactly, or the recovery package cannot be
  verified, H2 remains blocked even if earlier runtime gates pass.
- The decision must be revisited if new evidence shows that insertion alone changes stock
  IPv6 behaviour, creates routes or sysctls, exposes userspace interfaces, or introduces
  autoload/persistence.

## References

- `docs/architecture/ADR-0001-srv6-implementation-strategy.md`
- `docs/architecture/ADR-0002-runtime-strategy-decision.md`
- `docs/architecture/ADR-0005-sr-iii-c-decision.md`
- `docs/phase-sr-iii-c/h0-h6-plan.md`
- `docs/phase-sr-iv/h2-security-scope.md` (when produced)
- `docs/phase-sr-iv/h2-runbook.md` (when produced)
