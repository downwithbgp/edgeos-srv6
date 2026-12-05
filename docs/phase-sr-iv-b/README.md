# Phase SR-IV-B records

Phase SR-IV-B completes the final H2 prerequisites and independently qualifies the FRR and
active-forwarding path. H2 remains **unauthorized**; no physical module insertion/removal,
production mutation, reboot, recovery-mode entry, firmware/bootloader change or security
waiver is performed. Decision: **technically eligible, awaiting owner authorization**; H2
was not performed and recovery was not rehearsed.

Draft PR: <https://github.com/downwithbgp/edgeos-srv6/pull/1>

| Document | Status | Purpose |
|---|---|---|
| [`recovery.md`](recovery.md) | PREPARED — not executed | Verified official recovery procedure, image identities, offline package and owner actions |
| [`allocation-fault.md`](allocation-fault.md) | PASS | FAILSLAB root cause, positive control and fail-nth evidence |
| [`candidate.md`](candidate.md) | PASS | Frozen candidate and functional/isolation/netfilter/MIPS/lifecycle suite refresh |
| [`h2-security-scope.md`](h2-security-scope.md) | PASS | Insertion-only exposure and experimental no-side-effect confirmation |
| [`h2-runbook.md`](h2-runbook.md) | PREPARED, NOT AUTHORIZED | Hardened one-insertion H2 runbook |
| [`frr-runtime.md`](frr-runtime.md) | PASS — ordinary static route through vtysh/mgmtd/staticd/zebra | zebra + mgmtd + staticd + vtysh and ordinary static route |
| [`sid-anchor.md`](sid-anchor.md) | PASS — dummy/veth/eth0 unicast + End.DT6 forwarding; lo unreachable; transitions and teardown clean | dummy/Ethernet/veth/loopback anchor matrix |
| [`frr-sid.md`](frr-sid.md) | PASS — classic table-based End.DT6 through vtysh/mgmtd/zebra/staticd with `sr0`; forwarding and withdrawal verified | FRR SID programming and active-forwarding evidence |
| [`firewall-gaps.md`](firewall-gaps.md) | PASS — SRH-less locator DROP, sender-fragmented two-packet policy and unauthorized-SID controls with counters; EdgeOS PREROUTING non-native | SRH-less locator DROP, fragments and unauthorized SID |
| [`results.md`](results.md) | PASS — technically eligible, awaiting owner authorization; H2 not performed | Decision gate, remaining prerequisites and owner actions |

Specification: [`../../spec/sr-iv-b/requirements.md`](../../spec/sr-iv-b/requirements.md),
[`design.md`](../../spec/sr-iv-b/design.md), [`tasks.md`](../../spec/sr-iv-b/tasks.md).
