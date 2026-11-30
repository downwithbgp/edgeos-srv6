# SR-III-B independent review and resolution

## Scope

The final SR-III-B candidate was reviewed with the `review` subagent over the staged
diff: the exact-candidate builds, isolation/netfilter/MIPS/FRR runtime harness changes,
results/ADR, manifests and evidence. The reviewer did not modify implementation or
acceptance criteria.

## Verdict

The reviewer classified the code as sound and the findings as evidence/status accuracy
issues, not new C/shell safety defects. The substantive findings were corrected before
commit; residuals are recorded below.

## Findings and resolution

| Finding | Resolution |
|---|---|
| Debug module imports were recorded as 53; raw build log says 49 | Corrected in `baseline.md`; KASAN remains 53 |
| Claim that all x86 hashes differed was false; legacy and netfilter are identical to prior artifacts | Corrected: legacy/netfilter identical; KASAN/debug differ by build/debug path |
| Gate JSON said G11 PASS while ADR/results said PARTIAL; status vocabulary conflict | ADR/results now use **PASS for the tested subset** with VXLAN/full-firewall subgates NOT TESTED; G10 is BLOCKED with G10d FAIL; G8 is PASS for the restricted PREROUTING model |
| G9 was called BLOCKED without a committed FRR config, and zebra northbound errors were over-attributed | Exact `frr-config/` used is committed; result now states staticd starts but the SID table stays empty and the blocker is FRR daemon/northbound configuration, not package availability |
| `review.md` was referenced but missing | This record added |
| Nonmatching-source isolation failure could be a test artifact because source was not pinned | Results now state the test did not pin `UDP6_SRC`; it is recorded as unresolved, not as proven module behavior. G6 remains FAIL due the route re-add failure |
| `FORWARD -d ffff::/48` counter is vacuous because the prefix is local | Results no longer claim outer FORWARD visibility; only PREROUTING outer visibility and inner FORWARD are claimed |
| Malta artifact hashes were not backed by a committed artifact-hash file | Added `evidence/malta-artifacts.txt` |
| Evidence directory had unreferenced iteration logs | `evidence/README.md` labels them superseded; primary logs are identified |
| Traceability IDs collided with gate names; G12 evidence was circular | IDs renamed (`SEC-01`, `SEC-02`, `IOP-01`, `STRATB-01`, `LIFE-01`); G12 points to the threat model |

## Residual review findings

- The netfilter suite retains two equivalent PREROUTING DROP assertions, so 9 PASS is
  9 assertions but not 9 independent behaviors.
- The isolation source-dependent assertion needs an explicit nonmatching `UDP6_SRC`
  rerun before it can be used as a code-defect finding.
- Malta End.DT6 route installation and forwarding remain unresolved.
- FRR F1/F2 remains blocked at the staticd/northbound path.
- Interop, Strategy B and expanded lifecycle/concurrency were not executed; they are
  NOT TESTED, not PASS.

## Decision support

These residuals are consistent with ADR-0004 option C: neither Strategy A nor Strategy B
is currently defensible for a hardware-lab phase. Sample code/build safety is not the
blocker; unexecuted or failed runtime gates and the stock-core/netfilter security
residual are.
