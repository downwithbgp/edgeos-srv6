# H6-P limitations and non-claims

- The H6-P2 automated physical campaign passed on the 0.1.8 package:
  package lifecycle, native CLI/commit lifecycle, single-segment End.DT6
  delivery, two-segment route install, aggregate rate limiting, measured
  security controls, transactional changes, upgrade/rollback and
  restoration.
- Physical reboot, saved experimental startup configuration and `/var/lib`
  persistence across boot are **NOT_TESTED**; see the
  [`reboot-runbook.md`](reboot-runbook.md) and its separate authorization
  gate.
- A direct 0.1.8 multi-segment End.X + End.DT6 packet and TCP are
  **NOT_TESTED**. The two-segment route and segment order were verified; the
  earlier H6-P manual run on 0.1.0 delivered one multi-segment UDP datagram.
  That is prior evidence, not a 0.1.8 packet claim.
- Security residuals: LOCAL/INPUT, fragments/non-first-fragments, SRH-less
  security containment, HBH subgates, decoy non-delivery and external SID
  exposure. The limiter's HBH probe produced zero counters (observation, not
  a pass). SRH presence remains inexpressible.
- No production activation, firmware/kernel change, H5 saturation, H7,
  merge, tag, release or security waiver. The stock-core validator residual
  remains unwaived.
- No standards-compliance, hardware-performance or production-security
  claim. The H4 topology/harness was used for interfaces and endpoints only;
  the native package owned the tested forwarding and firewall state.
- Firewall health is normalized and tamper detection passed; the old
  out-of-sync residual is resolved.
- Rate limiting is aggregate/destination-based; it is not a per-SID
  guarantee.
