# SR-III independent review record

## 1. Scope and reviewer

The candidate was reviewed by the `review` subagent in an isolated pass over the staged
SR-III diff. The reviewer read the test scripts, C tools, security documents, manifests,
ADR and relevant vendor kernel code. The reviewer did not modify implementation or
acceptance criteria.

## 2. Verdict

The first pass was **blocking** for a candidate that claimed unconditional PASS evidence.
The blocking findings were consistent with this phase’s own gate state: the forwarding
fixture needed discriminating End.X/End.T cases, the missing-next-hop case did not reach
the End.X action, the isolation script had namespace/path errors, and one debug evidence
record had `SRIII_TEST_RC=1` from an informational boot banner.

## 3. Findings and resolution

| Finding | Resolution |
|---|---|
| End.X/End.T cases were non-discriminating (same nexthop/table as plain End) | Main-table `SID_DT6` route is removed for the End.X/End.T cases, so only the action-specific nh6/table path can deliver; the route is restored afterward. |
| Missing-next-hop case lacked the r1 route to `SID_MISS` | Added the r1 route so the packet reaches r2’s End.X action before the intentionally missing nh6. |
| Isolation suite sent from root namespace and used an unrouted destination | G6 is **NOT TESTED** and no PASS is claimed; the suite remains a next-phase item. |
| Debug evidence `qemu-debug-functional-7.log` ended `SRIII_TEST_RC=1` | Replaced with `qemu-debug-functional-8.log`, produced by the shipped init/filter; `SRIII_TEST_RC=0`, kmemleak clean. |
| `review.md` was referenced but missing | This record added; traceability K1 updated to PASS. |
| `check_not_contains` could pass without a capture | It now requires `SNIFF_RESULT matched=1`. |
| Negative tests ignored sender return codes | Sender return codes are asserted for hop-limit, missing-table and missing-next-hop cases. |
| TCP server could block after accept | Accepted socket and client have send/receive timeouts. |
| Fixed capture-start sleeps | Captures are asserted to have matched; residual timing risk is documented. |
| `run-qemu.sh` ignored guest test failure | It now fails when the log does not contain `SRIII_TEST_RC=0`. |
| Functional profile printed unrun suites as RC=0 | It now prints RC=2 (not run) for isolation/netfilter/regression. |
| Default initramfs profile referenced missing `netfilter.sh` | Default profile is functional; a non-claiming netfilter suite file is present. |
| Checker failed on clean clone because `.work` is gitignored | `.work` artifacts are checked when present and treated as build outputs when absent; committed configs/evidence remain checked. |
| Netfilter config was only in `.work` | Committed as `manifests/sr-iii/kernel-config-nf.txt`. |
| Backport ledger claimed malformed-SRH regression coverage | Changed to source inspection; no malformed-SRH runtime test exists. |
| Functional matrix overclaimed negatives | Matrix now distinguishes route/nh/installation-only cases and marks empty-table suite not run. |
| `tmp`/`sed`/`sleep` races and minor shell issues | Remaining timing/tooling nits recorded as residual; not converted into PASS evidence. |

## 4. Residual review findings

- The isolation and stock-networking suites have not been executed; G6/G11 remain NOT
  TESTED.
- PMTUD/fragmentation/headroom and flow-label inheritance remain NOT TESTED.
- Inline terminal delivery remains unqualified.
- The netfilter/MIPS/FRR/interop gates remain BLOCKED.
- Builds are repeatable procedures, not bit-identical; timestamps are embedded in the
  kernel/initramfs images.

These residuals are why ADR-0003 selects Strategy A for continued research only, not a
hardware-lab or production phase.
