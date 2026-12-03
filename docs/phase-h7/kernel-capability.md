# H7 kernel and FRR capability matrix

The machine-readable matrix is
[`../../manifests/h7/kernel-capability.json`](../../manifests/h7/kernel-capability.json).
This page explains the classifications and their evidence.

## Status meanings

- **supported** — the exact qualified module installs the action/attribute and
  the dataplane behavior was observed.
- **unsupported** — the action/attribute is absent or rejected by the exact
  kernel.
- **supported-with-silent-ignore** — the netlink request is acknowledged but
  the kernel realizes only the classic behavior. The silent part is recorded,
  not advertised.
- **unqualified** — not yet executed in H7; no claim.
- **blocked** — the available FRR path requires a kernel capability that the
  frozen target does not have.

## Matrix summary

| Capability | Status | Evidence |
|---|---|---|
| SRv6 encapsulation | supported | H6-P2/H7-A |
| End | supported | H6-P2 |
| End.X | supported (OIF silently ignored) | FRR interop; H6-P2 |
| End.DT6 | supported, classic table | H6-P2/H7-A |
| Table-based termination | supported | H6-P2/H7-A |
| VRF-based termination | unsupported | no `NET_VRF` |
| End.DT4 | unsupported | 4.14.54 action table |
| End.DT46 | unsupported | requires VRF/newer kernel |
| Full-length SID | supported | H6-P2/H7-A |
| NEXT_CSID / uSID flavors | unsupported | no `SEG6_LOCAL_FLAVORS` |
| FRR uDT6 | supported with silent flavor ignore | H7-A: RIB uDT6, kernel classic End.DT6 |
| FRR uDT4/uDT46 | unsupported | FRR interop matrix |
| FRR uDX6/uDX4/uDX2/uB6ENCAPS | supported | FRR interop matrix |
| FRR uN/uA | supported | FRR interop matrix |
| BGP locator reachability | unqualified | FRR `bgpd` present; H7-C planned |
| BGP SRv6 service SID | blocked | FRR VRF-centric; no VRF/End.DT46 |

## Truth rules

- A successful rtnetlink acknowledgment is not proof of a realized behavior.
  H7-A's uDT6 path is the concrete example: the RIB reports uDT6 while the
  kernel installs classic End.DT6 because the flavor attribute is ignored.
- Check the kernel action, table, device and actual packet delivery.
- FRR explicit SID composition requires the SID value in the locator function
  field. Argument-bit SIDs are not reproduced by the current FRR path and are
  unqualified.
- Do not advertise a VRF, compressed-SID or dynamic service-SID capability
  that the dataplane cannot realize.
- The stock-core validator residual remains outside this capability matrix
  and unwaived.

## H7 continuation observations (executed)

- **Modern kernel, VRF End.DT46:** with `net.vrf.strict_mode=1`, a SID
  installed as `End.DT46 vrftable 300 dev vrf300` decapsulates and delivers
  to a VRF-bound receiver (`SO_BINDTODEVICE`). This is the working modern
  egress behavior.
- **Modern kernel, table End.DT6 without VRF:** the SID is accepted and the
  encapsulated packet arrives, but no decapsulation/delivery occurs. Do not
  claim table-based End.DT6 on the modern kernel without a VRF.
- **Legacy kernel, table End.DT6:** works (H6-P2/H6-P3/H7-A), including the
  FRR-installed classic End.DT6 SID.
- **uDT6 flavor:** accepted, silently installed as classic End.DT6; no
  uSID/compressed-SID support.
- **End.X OIF:** accepted, unused by the 4.14.54 implementation.
- **VRF-bound receiver:** requires a VRF execution context or
  `SO_BINDTODEVICE`; a plain wildcard bind in the root namespace does not
  receive VRF-delivered traffic.

Successful netlink acknowledgement remains insufficient proof: every row above
is an installed-behavior observation.
