# H6-P3 targeted results

Campaign: `scripts/h6p3/campaign.py` on the exact 0.1.8 package.

## Measured markers

| Marker | Observation |
|---|---|
| `H6P3_STATUS_INITIAL` | health=ok, source=active, disabled=0, 3 SIDs, 5 routes |
| `H6P3_MULTISEGMENT` | sent=True, received=True |
| `H6P3_TCP` | client_reply=True, server_rx=True, failed=False |
| `H6P3_DECOY` | timeout=True |
| `H6P3_STATUS_TABLE101` | health=ok, source=active, disabled=0, 4 SIDs, 7 routes |
| `H6P3_TABLE101_FORWARD` | received=True |
| `H6P3_TABLE101_ISOLATION` | timeout=True |
| `H6P3_LIMIT_MS` | offered=60, elapsed=4.05 s, allow=44, drop=16, jump=60 |
| `H6P3_STATUS_AFTER_CHANGES` | health=ok, source=active, disabled=0, 4 SIDs, 7 routes |
| `H6P3_STATUS_DISABLED` | health=disabled, source=active, disabled=1, 0 SIDs, 0 routes |
| `H6P3_STATUS_REENABLED` | health=ok, source=active, disabled=0, 4 SIDs, 7 routes |
| `H6P3_WITHDRAWAL_OK` | no proto-99 routes, no EDGEOS-SRV6 chains |
| `H6P3_CONFIG_AFTER` | matches the pre-campaign production hash |
| `H6P3_CORE_PASS` | rc=0; teardown all experimental state removed |

## H4 test-topology note

The TCP service return path is not installed by the H4 topology's one-way
service routes. The campaign added, only in the test topology:

- a router route for the host service address via the H4 peer;
- an h4j0 route for the host service address on h4j1i;
- top-of-chain accepts in the H4 host `H4_BOUNDARY`/`H4_INNER` for the return.

These were removed by the campaign's `finally` and the H4 cleanup. The H6
native boundary and limiter remained the policy under test on the router. The
TCP result therefore validates native TCP delivery through the H6 service SID,
with an explicitly documented H4 return path.

## H4 host restoration

The earlier H4 `--restore` run reported production-invariant string mismatches
for `firewall6`, `vxlan`, `vxlan_addr` and `vxlan_promisc` while the
experimental-state teardown passed. The current H4 host `vxlan900c` link,
address and `promiscuity 0` match the original H4 production record. The
`firewall6` string differs from the December H4 baseline (host Docker/tailscale
service drift), and the H6-P3 test accepts/return routes were removed. No H4 or
EDGEOS experiment rules remain; the H6-P3 final teardown reported all
experimental state removed.

## Residuals

H6-P remains PARTIAL. Physical reboot, saved startup configuration,
`/var/lib` persistence, outer non-first fragments, HBH policy, external SID
exposure and the stock-core validator residual remain open. No production
readiness, standards, performance or security-waiver claim is made.
