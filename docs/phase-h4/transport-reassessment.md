# H4-R1 transport reassessment (read-only)

Status: **read-only reassessment; no VXLAN, SADR, FRR, interface or Unraid change was
made.** The selected transport was used in the bounded physical H4 run; see
[`results.md`](results.md). The attachment was superseded by the H4-R2 namespace-confined
macvlan design
(`spec/h4-r2/design.md` §2); the transport itself is unchanged.

The selected H4 transport is the existing isolated lab VXLAN between the ER-X and Jayne.
This reassessment was performed on Jayne with read-only commands; the private underlay
addresses, VNI peers and link-local identities are deliberately not committed.

## 1. What was verified

| Item | Observation |
|---|---|
| Interface | `vxlan900c`, state UP/LOWER_UP, MTU 1430 |
| VXLAN identity | VNI 900, one configured remote underlay endpoint (private, redacted), destination port 4789 |
| Local addressing | one lab ULA `/64` on the VXLAN interface, `nodad`; no default route |
| Routes | only the kernel link prefix and `fe80::/64` on the interface; no production route depends on it |
| Firewall | no `ip6tables` rule references `vxlan900c`; the interface has no interface firewall hook |
| Membership | a single remote FDB entry (the configured peer); the interface is not a bridge port |
| Existing consumers | the lab overlay only; the separate Route64 transit VXLAN is out of scope and untouched |
| Underlay | IPv6 reachable in both directions at the expected MTU (recorded in the earlier discovery; not re-probed with traffic in this reassessment) |

## 2. Containment

The off-device rehearsal does **not** use the physical VXLAN. All off-device experimental
state lives inside the disposable `h4lab`/`h4j0`/`h4j1`/`h4j2`/`h4decoy` namespaces and
the QEMU guest; the host initial namespace receives no experimental route, firewall rule,
interface or forwarding sysctl. The rehearsal therefore cannot leak into the physical
overlay.

The physical H4 run would use the existing VXLAN **unmodified**: no VNI, remote, local
address, port, MTU or interface is changed. Jayne attaches a temporary macvlan (`h4j0u`,
mode `private`) to `vxlan900c` from inside the `h4j0` namespace; the attach has its own MAC
and raises the parent promiscuity to 1 only while it exists. There is **no**
initial-namespace forwarding, `accept_ra`, default-route or `H4_HOSTFWD` change on Jayne.
The ER-X initial namespace is the experimental domain (the module and the selected VXLAN
are there), so the physical run still needs the owner-authorized temporary ER-X boundary
rules. These are authorization prerequisites, not transport changes.

If the owner cannot confirm the overlay is a single-peer trusted segment, the minimum
alternative is a temporary new VXLAN (new VNI and netdevs over the same private underlay,
removed at teardown). That alternative changes no existing VXLAN, SADR, FRR, Unraid or
switch state. No new physical VXLAN was created and no additional hardware is required.

## 3. Conclusion

Containment is established for the off-device rehearsal. The physical transport remains
the existing isolated lab VXLAN, used unmodified, subject to the owner's single-peer
confirmation, the temporary ER-X firewall authorization and the transient macvlan attach on
Jayne. No production route,
firewall, interface, forwarding sysctl, VXLAN/SADR, FRR, Kubernetes or Unraid state was
changed by this reassessment.
