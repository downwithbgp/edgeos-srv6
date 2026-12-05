# H6-P limitations and non-claims

- The campaign is **partial**. Native package installation, native CLI
  configuration, single-segment End.DT6 and multi-segment End.X/End.DT6
  forwarding passed physically. Security negative controls, extended
  transactional lifecycle, package upgrade/rollback and reboot were not
  completed.
- The rate-limit policy is **not qualified**. The installed `ipv6-route`
  match is rejected as never matching; zero enforcement counters were
  observed.
- No physical reboot, startup-configuration save, production activation or
  external SID exposure was performed.
- No production security model, standards compliance or hardware
  performance claim is made. The stock-core validator residual remains
  unwaived.
- SRH presence is inexpressible; SRH-less traffic to an authorized SID,
  HBH subgates, fragment/non-first-fragment behavior and LOCAL/INPUT behavior
  were not physically qualified.
- The firewall health/out-of-sync report is not yet a reliable health signal;
  the measured policy was present and forwarding worked, but status
  normalization remains to be corrected.
- Package upgrade/rollback has no tested target artifact; reboot and
  `/var/lib` persistence are **NOT_TESTED**.
- The H4 topology/harness was used for interfaces and endpoints only; the
  native package owned the tested forwarding state.
