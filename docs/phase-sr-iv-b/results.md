# SR-IV-B decision gate

Status: **TECHNICALLY ELIGIBLE — AWAITING OWNER CONFIRMATION AND EXPLICIT AUTHORIZATION.**
H2 was **not** performed. Recovery was **not** rehearsed. No production configuration,
firmware, bootloader, module or router state was changed. No security waiver is granted.

Draft PR: <https://github.com/downwithbgp/edgeos-srv6/pull/1>

## Decision gate

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Exact candidate build qualification | **PASS** — candidate SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`; byte-identical rebuild; functional 70/0/2, isolation 12/12, Malta interop 11/11, lifecycle 18/18; netfilter-raw known HBH subgates | [`manifests/sr-iv-b/candidate.json`](../../manifests/sr-iv-b/candidate.json) |
| 2 | Allocation-failure qualification | **PASS** — `ignore-gfp-wait=N` positive control; fail-nth module-load and route-state injection; cleanup, rollback, retry and teardown | [`allocation-fault.md`](allocation-fault.md) |
| 3 | Module insertion-only security assessment | **PASS** — only SEG6/SEG6LOCAL lwtunnel operations; no routes, interfaces, RPDB, configuration or sysctl changes; stock-core residual unwaived | [`h2-security-scope.md`](h2-security-scope.md) |
| 4 | Recovery package completeness | **PASS for the package** — exact images and hashes, self-contained offline package, TFTP transfer tested; recovery not rehearsed | [`recovery.md`](recovery.md) |
| 5 | Outstanding owner-dependent recovery actions | **AWAITING OWNER ACTION** — independent wired access, local power access, optional UART console preparation; confirm target, bootloader and recovery image; recovery rehearsal | [`recovery.md`](recovery.md) |
| 6 | H2 runbook readiness | **PREPARED** — one insertion, one normal removal, no routes/traffic/FRR/persistent state/autoload; observer; invariant/dynamic baseline; abort and cleanup; not authorized | [`h2-runbook.md`](h2-runbook.md) |
| 7 | FRR management and SID programming | **PASS** — mgmtd/zebra/staticd/vtysh; ordinary static route; explicit SID function 16; kernel `End.DT6 table main dev sr0`; real forwarding and withdrawal; no kernel VRF | [`frr-runtime.md`](frr-runtime.md), [`frr-sid.md`](frr-sid.md) |
| 8 | Active-forwarding security | **PASS for the tested restricted model** — 29/0/1; SRH-less locator DROP, sender-fragmented two-packet allow/drop and unauthorized-SID/ingress controls counter-verified; outer non-first-fragment limitation; EdgeOS PREROUTING not native; SRH-presence limitation | [`firewall-gaps.md`](firewall-gaps.md) |

## Classification

All technical H2 prerequisites pass. The experiment is **technically eligible but awaiting
owner confirmation and explicit authorization**. This record is not an authorization and
does not claim that recovery is rehearsed. H2 was not performed.

## Remaining prerequisites and owner actions

1. Confirm the exact target, bootloader and recovery image, and the offline recovery
   package.
2. Provide independent wired access, local power access and optional UART console
   preparation; confirm the seven-scenario recovery sequence.
3. Give explicit H2 authorization with an independent observer of production connectivity
   and private log preservation on Jayne before temporary router files are cleaned.
4. The recovery rehearsal remains outstanding; it is not claimed anywhere in this record.
5. If active forwarding is pursued, decide between the interface-scoped EdgeOS
   `ipv6-name` model and a custom PREROUTING hook or package. The global PREROUTING policy
   is not natively expressible or persistent, and the stock `rt` matcher does not express
   SRH presence.
6. The stock-core validator residual remains unwaived. No production security waiver is
   granted.

## Constraints respected

No physical module insertion or removal; no production configuration mutation, reboot,
reset or recovery-mode entry; no firmware or bootloader change; no forced loading,
unloading or ABI bypass; no production security waiver; no other project repository
modification. H2 was not performed.

## Independent review

The SR-IV-B diff was reviewed independently in an isolated subagent. Verdict: no hard
constraint was violated and the gate classification is supported. Five should-fix items
were raised and addressed:

1. The A2 failure-site table was corrected: the single module-specific failure is N=4 in
   `seg6_local_build_state`; the other construction failures are generic netlink, IPv6 route
   allocation and FIB paths; `fib6_new_table` was removed.
2. The fragment claim was corrected: the test fragments before the SRv6 encap at 1280
   bytes, so both outer packets carry the SRH. A true outer non-first-fragment variant was
   attempted and did not deliver; it is preserved as a limitation in
   [`firewall-gaps-outer-frag.log`](../../manifests/sr-iv-b/evidence/firewall-gaps-outer-frag.log).
3. The lifecycle flake is disclosed in both refreshed guests, and the unsupported
   timeout-widening causal claim was removed.
4. The silent-skip paths now exit non-zero.
5. SR-IV-B CI coverage was added: `bash -n` for the new scripts, a machine-readable
   manifest checker, and a reproducible B1 FRR runtime builder/runner.

The review nits (fail-nth `--route 0` label, publication-checker `<` scope, S1/S2 statuses,
sid-anchor/FRR-SID claim softening, the B3 workdir guard, and the script mode) were also
addressed. Reviewer limits: the sandbox could not execute `python3`/`sha256sum` and could
not verify the private recovery package or the byte-identical rebuild from the repository
alone; those remain private and owner-dependent.

## Repository state

Branch `sr-iv-b/h2-readiness`; draft PR #1 against `main`. The final report records the
exact gate HEAD, remote state, executed results, remaining prerequisites and the precise
owner actions.
