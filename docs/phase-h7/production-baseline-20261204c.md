# H7-P rolling production baseline 2026-12-04 (third legacyless delta)

Status: **ACCEPTED FOR THE H7-P CAMPAIGN — EXTERNAL CONFIGURATION
PRESERVED, NO REVERT.** This record supersedes
[`production-baseline-20261204b.md`](production-baseline-20261204b.md) as
the current baseline. The prior records and every historical verdict
remain valid for their own scope.

Machine-readable record:
[`../../manifests/h7/baseline-20261204c.json`](../../manifests/h7/baseline-20261204c.json).

## 1. What changed

The second accepted baseline was
`1076f39d99dcee4185a903ae684e845435a12794e743ad77715ed666f9f27a28`.
At 2026-12-04 13:05 UTC the router committed:

`d5dc3a0b6f2cfd3d4fe9eca62e7c07a6d9f1ae09a5f940df7ea32fc3908859f2`
(52,110 bytes).

The change is a third legacyless firewall iteration:

- the old public-IPv6 HTTP/HTTPS rule 30 in `ipv6-name WANv6_LOCAL` was
  removed;
- the dedicated-Gateway rule 31 was retained;
- the K8S public-Legacyless VIP prefix-list rule 35 was retained.

No `srv6`, `segment-routing`, `edgeos-frr`, underlay or routing stanza
changed. The external actor did not create a backup for this immediate
predecessor; the last available backup is the older
`/config/config.boot.pre-b2-20261204T122106Z` (`de58ca99…`). The
observed delta is reconstructed from the recorded baseline contents and
the current configuration.

## 2. Drift detection and handling

The change was detected by the Option C campaign's cleanup at 13:05 UTC,
during the physical run. Handling:

1. The campaign stopped; the cleanup withdrew all experiment-owned state
   (module, runtime, `sr0`, chains, SIDs, routes, receivers, peer).
2. The external configuration was preserved and **not reverted**.
3. The router was re-read; the delta is firewall/K8S-only and compatible.
4. The new baseline is recorded in a new manifest; the prior manifests
   and historical evidence are unchanged.
5. The Option C harness gains **per-phase drift checks** and a stability
   window so a later run stops at the first mismatch instead of
   continuing on a moving baseline.

The external actor does not honor the canonical lock, but no cooperating
campaign was active. The lock serializes cooperating actors; the drift
check is the backstop for non-cooperating external changes.

## 3. Compatibility verdict

**PASS — compatible with safe execution.**

| Check | Result |
|---|---|
| Firmware / kernel | `EdgeRouter.ER-e50.v3.0.1.5862409.250924.1407` / `4.14.54-UBNT`; unchanged |
| Boot id | `d21c8d75-6051-44a9-b1fa-8ec92f25c802`; no reboot |
| Experimental underlay | `vxlan900` up, `fd42:900::1/64`, peer `fd42:900::2` |
| Vendor BGP | vendor daemon on 179, untouched |
| SRv6 / FRR / `sr0` residual | none |
| `seg6local` / proto-99 routes | none |
| H7 chains | none |
| Memory | 110,092 kB available (gate 100,000 kB) |
| Load | 1.75 / 1.77 / 1.84 (gate 3.0) |
| Disk | 121,836 kB free on `/root.dev` |

## 4. Historical evidence scope

- Receive matrix 22/22 and physical lifecycle 44/44: **executed on the
  de58ca99 baseline**; the later firewall/K8S deltas do not touch the
  SRv6 receive path or the FRR lifecycle.
- Physical Option C 40/53 on the 1076f39d baseline: **invalidated
  mid-run by this external drift**; it is not a verdict. The campaign is
  rerun on the `d5dc3a0b` baseline.
- Old physical boundary 26/26 and Option A 46/46: historical for the
  `92aaf640` baseline.
