# H7 control-plane ownership

## Domains

| Domain | Owns | Never touches |
|---|---|---|
| EdgeOS native configuration | the `service srv6` subtree and its committed/working view | FRR runtime files, BGP peer state, vendor routing tables |
| edgeos-srv6 reconciler | owned `proto 99` routes, `EDGEOS-SRV6-*` chains/jumps, `/var/lib/edgeos-srv6` state, `seg6_enabled` ownership | FRR `proto 196` routes, staticd SIDs, BGP routes, unrelated vendor routes |
| FRR zebra | RIB/netlink management and the routes it installs (`proto 196`) | native `proto 99` state, vendor routing processes |
| FRR staticd | static routes and static SIDs in the FRR domain | native `service srv6`, vendor BGP |
| BGP | learned routes/attributes in the FRR domain | native static state, vendor BGP processes |
| Vendor routing | existing production routing and its tables | no blanket flush by the reconciler or FRR integration |
| VXLAN/EVPN/SADR | existing VXLAN/EVPN/SADR state | no ownership claim by the H6 reconciler or H7 integration |

## Rules

1. **Protocol/table/ownership marks.** Native state uses `proto 99` and the
   `edgeos-srv6-owned` marker; FRR zebra state uses `proto 196`. No controller
   deletes a route by protocol number or flushes a table it does not own.
2. **Recorded state only.** The reconciler withdraws only its recorded owned
   set and refuses foreign state in its owned chains. FRR withdrawal removes
   only FRR-owned state.
3. **Static native remains usable without FRR.** The H6 native static path must
   not depend on FRR. FRR-managed state must not be removed by ordinary native
   reconciliation.
4. **Protection before reachability.** The boundary/limiter is installed
   before a service SID becomes reachable. Reachability is withdrawn before the
   corresponding protection is removed.
5. **No competing controller.** Native and FRR must not install, replace or
   delete the same route/SID. A conflict is detected and reported; it is not
   resolved by silent last-writer-wins.
6. **BGP service signaling.** A BGP service SID may be claimed only when the
   actual FRR path and kernel dataplane install and forward it. The current
   kernel lacks VRF/End.DT46, so RFC 9252 service signaling is blocked; no fake
   VRF or manual-route substitution is permitted.
7. **Failure behavior.** FRR restart/session failure must not expose an
   unprotected SID; stale control-plane state is withdrawn before reachability
   is restored.

The H7-B execution (native CLI + FRR coexistence) remains a physical/native-CLI
gate; this document is the ownership design, not an executed coexistence
claim.
