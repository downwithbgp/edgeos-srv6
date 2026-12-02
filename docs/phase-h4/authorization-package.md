# H4 owner authorization package

Status: **AUTHORIZED — EXECUTED.** The owner authorized the bounded physical run; the
package and `mutations.json` were authoritative. The H4 decision is **FAIL** at H4-A; see
[`results.md`](results.md). No H5, merge, tag, release or production deployment. The machine-readable form of the same mutations is
[`manifests/h4/mutations.json`](../../manifests/h4/mutations.json); the readable boundary
rules are in [`security-boundary.md`](security-boundary.md); the executable procedure is
[`runbook.md`](runbook.md).

## 1. Identity and evidence

| Item | Value |
|---|---|
| Candidate module | SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes, vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT` |
| Candidate changed | **No** — the H2/H3-qualified artifact, unchanged |
| Qualification execution HEAD | `da687a60bc491bc4ee2dc9fd1efdad1334650e6f` (branch `sr-iv-b/h2-readiness`) |
| Qualification result | Two clean R2 full rehearsals at **131 pass / 0 fail / 4 classified observations** each; ER-X matrix S0–S3 46/0, F00-T1 33/8 (as designed), F11-T1 and F11-T0 41/0; transport selection and the abort/preserve/partial/route/sysctl/boundary/drain drills all pass or fail closed |
| Exact-artifact Malta probe | **Rejected** by the loader (`relocation overflow`), not forced; the H3-qualified Malta reference build carries the off-device evidence |
| Stock-core residual | **Unwaived**; no security waiver is requested or implied |

The full evidence index is [`manifests/h4/README.md`](../../manifests/h4/README.md); the
per-run digests, drill bindings and matrix are enforced by
[`scripts/ci/check-h4-manifests.py`](../../scripts/ci/check-h4-manifests.py) in `make check`.

## 2. Selected transport and topology

- The existing isolated lab VXLAN `vxlan900c` (VNI 900, MTU 1430, one configured remote,
  IPv6 underlay) is **reused unmodified**. Its VNI, remote, local, port, MTU, addresses and
  permanent FDB entry are never changed.
- Jayne custody of the experiment is a **namespace-confined `macvlan private`** created on
  `vxlan900c` in the initial namespace and immediately moved into `h4j0` as `h4j0u`
  (distinct MAC, `addrgenmode none`, MTU 1430). While it exists the parent reports
  `promiscuity 1`; the flag returns to 0 when the attach is deleted.
- All SRv6 state on Jayne (SIDs, tables, boundary/inner chains, service namespaces) lives in
  `h4j0` and the service namespaces. The ER-X endpoint keeps the experiment in its initial
  namespace because moving its existing lab VXLAN would change existing state.
- The overlay is treated as a **single-peer trusted segment**. It is not authenticated; this
  is risk reduction, not peer authentication.

## 3. Proposed physical mutations

Every mutation, its before-state, ownership, cleanup and authorization need is enumerated in
[`mutations.json`](../../manifests/h4/mutations.json). Summary:

| ID | Target | Object | Proposed action |
|---|---|---|---|
| X1 | ER-X | kernel module | one ordinary `insmod` of the exact candidate after artifact/vermagic checks; one normal `rmmod`, never forced |
| X2 | ER-X | sysctl | record every interface; set `all.forwarding=1` and underlay `forwarding=1`; pin `seg6_enabled=0` for the run and restore the recorded value; never write `default.*` |
| X3 | ER-X | tunnel source | record; **leave unchanged** (pinned unset for the run) |
| X4 | ER-X | overlay MTU | verify 1430; set only if different, then restore |
| X5 | ER-X | namespaces/veths | create `h4e1`, `h4e2`, `h4decoy`, `h4u` and their veth pairs plus the `h4a0/1` anchor |
| X6 | ER-X | addresses | service `/128`s `2001:db8:4000::{11,12,13,21,22,99}`, link `/64`s, experimental underlay address |
| X7 | ER-X | routes/SIDs | `proto 99` SID `seg6local` routes (`End.DT6` ×2, `End.X`), service encap routes, locator/outer route, tables 100/101 |
| X8 | ER-X | firewall | temporary mangle `H4_BOUNDARY` + `PREROUTING` jump (exact rules in §4) |
| X9 | ER-X | firewall | temporary filter `H4_INNER` + `FORWARD` jump (exact rules in §4) |
| J1 | Jayne | interface | temporary `macvlan private` on `vxlan900c` moved into `h4j0` as `h4j0u`; parent promiscuity 1 while present, restored to 0 |
| J2 | Jayne | namespaces/links | create `h4j0` and service namespaces `h4j1`, `h4j2`, `h4decoy` with their veths |
| J3 | Jayne | sysctl | `h4j0` all/`h4j0u` forwarding and `seg6_enabled` inside the namespace only |
| J4 | Jayne | tunnel source | `ip sr tunsrc` inside `h4j0` only |
| J5 | Jayne | routes/SIDs | `proto 99` SIDs, service encap routes, tables 200/201, locator/outer routes inside `h4j0` |
| J6 | Jayne | firewall | mangle `H4_BOUNDARY` + `PREROUTING` jump inside `h4j0` (exact rules in §4) |
| J7 | Jayne | firewall | filter `H4_INNER` + `FORWARD` jump inside `h4j0` (exact rules in §4) |

The rehearsal-only `h4host`/`h4lab` stand-ins and the `h4-host-fwd-sentinel` in
`mutations.json` are **not** physical mutations; they model the production initial namespace
during the rehearsal.

## 4. Exact firewall rules and insertion points

Placeholders (`ERX_UNDERLAY`, `ERX_UL_LOCAL`, `ERX_UL_PEER`, `JAYNE_OVERLAY`, `SID`,
`SIDX`, `JSID`, `JSIDX`, `SERVICE`, `SELFTEST`) expand to the private lab values supplied
to the owner outside Git; the concrete rehearsal values are in the evidence logs.

**ER-X — mangle `PREROUTING` position 1: `-I PREROUTING 1 -j H4_BOUNDARY`**

```
-N H4_BOUNDARY
-A H4_BOUNDARY -i ERX_UNDERLAY -s ERX_UL_PEER -d SELFTEST/128 -m comment --comment h4-selftest-allow -j ACCEPT
-A H4_BOUNDARY -i ERX_UNDERLAY -s ERX_UL_PEER -d SID/128 -m comment --comment h4-allow-SID -j ACCEPT   (SID1,SID3,SIDX,SID4)
-A H4_BOUNDARY -i ERX_UNDERLAY -d 2001:db8:9001:100::/64 -m comment --comment h4-locator-drop -j DROP
-A H4_BOUNDARY ! -i ERX_UNDERLAY -d 2001:db8:9001:100::/64 -m comment --comment h4-untrusted-drop -j DROP
-A H4_BOUNDARY -d 2001:db8:9001:200::/64 -m comment --comment h4-remote-locator-drop -j DROP
-A H4_BOUNDARY -d ERX_UL_LOCAL/128 -m comment --comment h4-underlay-local -j RETURN
-A H4_BOUNDARY -d ERX_UL_PEER/128 -m comment --comment h4-underlay-peer -j RETURN
-A H4_BOUNDARY -i h4e1i -d 2001:db8:4000::/64 -m comment --comment h4-svc-out-h4e1i -j ACCEPT
-A H4_BOUNDARY -i h4e1i -d ff00::/8 -m comment --comment h4-svc-mcast-h4e1i -j ACCEPT
-A H4_BOUNDARY -i h4e1i -d fe80::/10 -m comment --comment h4-svc-ll-h4e1i -j ACCEPT
-A H4_BOUNDARY -i h4e1i -d 2001:db8:4e01::/64 -m comment --comment h4-svc-link-h4e1i -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d 2001:db8:4000::/64 -m comment --comment h4-svc-out-h4e2i -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d ff00::/8 -m comment --comment h4-svc-mcast-h4e2i -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d fe80::/10 -m comment --comment h4-svc-ll-h4e2i -j ACCEPT
-A H4_BOUNDARY -i h4e2i -d 2001:db8:4e02::/64 -m comment --comment h4-svc-link-h4e2i -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d 2001:db8:4000::/64 -m comment --comment h4-svc-out-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d ff00::/8 -m comment --comment h4-svc-mcast-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d fe80::/10 -m comment --comment h4-svc-ll-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d 2001:db8:4d00::/64 -m comment --comment h4-svc-link-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4e1i    -m comment --comment h4-svc-drop-h4e1i -j DROP
-A H4_BOUNDARY -i h4e2i    -m comment --comment h4-svc-drop-h4e2i -j DROP
-A H4_BOUNDARY -i h4decoyi -m comment --comment h4-svc-drop-h4decoyi -j DROP
-A H4_BOUNDARY -d 2001:db8:4000::/64 -m comment --comment h4-service-return -j RETURN
-A H4_BOUNDARY -i ERX_UNDERLAY -p ipv6-icmp --icmpv6-type 135 -m comment --comment h4-nd-solicit -j RETURN
-A H4_BOUNDARY -i ERX_UNDERLAY -s ERX_UL_PEER -m comment --comment h4-source-contain -j DROP
```

**ER-X — filter `FORWARD` position 1: `-I FORWARD 1 -j H4_INNER`**

```
-N H4_INNER
-A H4_INNER -i ERX_UNDERLAY -d 2001:db8:4000::/64 -o h4e1i -m comment --comment h4-inner-svc1 -j ACCEPT
-A H4_INNER -i ERX_UNDERLAY -d 2001:db8:4000::/64 -o h4e2i -m comment --comment h4-inner-svc2 -j ACCEPT
-A H4_INNER -i ERX_UNDERLAY -d 2001:db8:4000::/64 -o h4decoyi -m comment --comment h4-inner-decoy -j ACCEPT
-A H4_INNER -i ERX_UNDERLAY -d 2001:db8:9001:100::/64 -m comment --comment h4-inner-outer -j ACCEPT
-A H4_INNER -i ERX_UNDERLAY -d 2001:db8:9001:200::/64 -m comment --comment h4-inner-outer-remote -j ACCEPT
-A H4_INNER -i ERX_UNDERLAY -m comment --comment h4-inner-drop -j DROP
-A H4_INNER -i h4u0 -m comment --comment h4-untrusted-fwd -j DROP
```

**Jayne `h4j0` — mangle `PREROUTING` position 1: `-I PREROUTING 1 -j H4_BOUNDARY`**

```
-N H4_BOUNDARY
-A H4_BOUNDARY -i h4j0u -s ERX_UL_PEER -d JSID/128 -m comment --comment h4-allow-JSID -j ACCEPT  (JSID1,JSID3,JSIDX)
-A H4_BOUNDARY -i h4j0u -s JAYNE_OVERLAY -d SID/128 -m comment --comment h4-nextseg-SID -j ACCEPT  (SID1,SID3)
-A H4_BOUNDARY -i h4j0u -d 2001:db8:9001:200::/64 -m comment --comment h4-locator-drop -j DROP
-A H4_BOUNDARY ! -i h4j0u -d 2001:db8:9001:200::/64 -m comment --comment h4-untrusted-drop -j DROP
-A H4_BOUNDARY -d 2001:db8:9001:100::/64 -m comment --comment h4-remote-locator-drop -j DROP
-A H4_BOUNDARY -d JAYNE_OVERLAY/128 -m comment --comment h4-underlay-local -j RETURN
-A H4_BOUNDARY -d ERX_UL_PEER/128 -m comment --comment h4-underlay-peer -j RETURN
-A H4_BOUNDARY -i h4j1i -d 2001:db8:4000::/64 -m comment --comment h4-svc-out-h4j1i -j ACCEPT
-A H4_BOUNDARY -i h4j1i -d ff00::/8 -m comment --comment h4-svc-mcast-h4j1i -j ACCEPT
-A H4_BOUNDARY -i h4j1i -d fe80::/10 -m comment --comment h4-svc-ll-h4j1i -j ACCEPT
-A H4_BOUNDARY -i h4j2i -d 2001:db8:4000::/64 -m comment --comment h4-svc-out-h4j2i -j ACCEPT
-A H4_BOUNDARY -i h4j2i -d ff00::/8 -m comment --comment h4-svc-mcast-h4j2i -j ACCEPT
-A H4_BOUNDARY -i h4j2i -d fe80::/10 -m comment --comment h4-svc-ll-h4j2i -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d 2001:db8:4000::/64 -m comment --comment h4-svc-out-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d ff00::/8 -m comment --comment h4-svc-mcast-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d fe80::/10 -m comment --comment h4-svc-ll-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4j1i -d 2001:db8:4a01::/64 -m comment --comment h4-svc-link-h4j1i -j ACCEPT
-A H4_BOUNDARY -i h4j2i -d 2001:db8:4a02::/64 -m comment --comment h4-svc-link-h4j2i -j ACCEPT
-A H4_BOUNDARY -i h4decoyi -d 2001:db8:4d00::/64 -m comment --comment h4-svc-link-h4decoyi -j ACCEPT
-A H4_BOUNDARY -i h4j1i -m comment --comment h4-svc-drop-h4j1i -j DROP
-A H4_BOUNDARY -i h4j2i -m comment --comment h4-svc-drop-h4j2i -j DROP
-A H4_BOUNDARY -i h4decoyi -m comment --comment h4-svc-drop-h4decoyi -j DROP
-A H4_BOUNDARY -d 2001:db8:4000::/64 -m comment --comment h4-service-return -j RETURN
-A H4_BOUNDARY -i h4j0u -p ipv6-icmp --icmpv6-type 135 -m comment --comment h4-nd-solicit -j RETURN
-A H4_BOUNDARY -i h4j0u -s ERX_UL_PEER -m comment --comment h4-source-contain -j DROP
```

**Jayne `h4j0` — filter `FORWARD` position 1: `-I FORWARD 1 -j H4_INNER`**

```
-N H4_INNER
-A H4_INNER -i h4j0u -d 2001:db8:4000::/64 -o h4j1i -m comment --comment h4-inner-h4j1i -j ACCEPT
-A H4_INNER -i h4j0u -d 2001:db8:4000::/64 -o h4j2i -m comment --comment h4-inner-h4j2i -j ACCEPT
-A H4_INNER -i h4j0u -d 2001:db8:4000::/64 -o h4decoyi -m comment --comment h4-inner-h4decoyi -j ACCEPT
-A H4_INNER -i h4j0u -d 2001:db8:9001:200::/64 -m comment --comment h4-inner-outer -j ACCEPT
-A H4_INNER -i h4j0u -d 2001:db8:9001:100::/64 -m comment --comment h4-inner-outer-remote -j ACCEPT
-A H4_INNER -i h4j0u -m comment --comment h4-inner-drop -j DROP
```

Rule-set integrity: the installed set is saved before SID/service activation and compared
byte-for-byte before deletion; a mismatch retains the boundary and stops. Deletion is by the
saved exact rule text and in reverse order, never positional and never a blanket flush.

## 5. ER-X global settings

| Setting | Required change | Why | Restore |
|---|---|---|---|
| `net.ipv6.conf.all.forwarding` | 0 → **1** | forwarding the decapsulated service packet | recorded prior value |
| `net.ipv6.conf.<underlay>.forwarding` | 0 → **1** | same, interface scope | recorded prior value |
| `net.ipv6.conf.all.seg6_enabled` | pinned **0** for the run | matrix S0 (0/0) passes every path; stays disabled, no SRH-reception exposure | recorded prior value |
| `net.ipv6.conf.<underlay>.seg6_enabled` | pinned **0** for the run | matrix S0 passes | recorded prior value |
| `net.ipv6.conf.default.*` | **never written** | new production interfaces inherit the existing defaults | — |
| `ip sr tunsrc` | **unchanged** | the matrix shows unset passes every path; the run pins `H4_SKIP_TUNSRC=1` | — |
| underlay MTU | verify 1430 | already the lab value; set only if different | recorded prior MTU |

No global SRH-reception exposure is introduced, and no default value is changed.

## 6. Jayne initial-namespace unchanged status

**No** initial-namespace forwarding change, **no** `accept_ra` change, **no** default-route
change, **no** initial-namespace locator/SID route and **no** `H4_HOSTFWD` chain. The only
initial-namespace mutations are the temporary macvlan creation and its move into `h4j0`; the
rehearsal asserts the stand-in forwarding value and default routes unchanged, `H4_HOSTFWD`
absent and the counted `FORWARD`-DROP sentinel never incremented. The nine recorded
production invariants (`forwarding`, `accept_ra`, default route, `H4_HOSTFWD`,
`vxlan900c` flags/address, recorded promiscuity value) compare unchanged before and
after both clean runs.

## 7. Cleanup order (each step verified; failure retains the boundary)

1. Stop experimental senders/receivers/injectors and remove temporary files.
2. Remove the exact experiment-owned service and SID routes.
3. Verify those routes are absent and no SID is locally invocable.
4. Remove the remaining experiment-owned forwarding state (tables, decoy, transfer, outer).
5. Restore recorded `seg6`/forwarding/`tunsrc`/MTU values while the boundary remains.
6. Remove experiment-owned interfaces, veths, the anchor and namespaces.
7. Verify no experimental forwarding exposure remains.
8. Delete the saved exact boundary/inner rule sets (verify the set first; retain on mismatch).
9. Verify the module reference count has drained.
10. Perform one normal `rmmod`; never force.
11. Compare production invariants and complete cleanup.

Failure behaviour: route-removal, sysctl-restoration and boundary-set-mismatch failures
retain the boundary and stop (`TEARDOWN_RETAINED`); an undrained reference blocks removal;
preserve mode retains the lab and is not a cleanup PASS; an abort is a FAIL.

## 8. Remaining limitations

- The exact vendor artifact is **rejected by the Malta loader**; the off-device matrix and
  full runs are on the H3-qualified reference build. The physical preflight must confirm the
  exact artifact loads and behaves identically; H3 already loaded it once on this ER-X.
- The stock-core SRH validator residual remains **unwaived**. No security waiver is granted.
- The VXLAN is not authenticated; the single-peer assumption is the owner's to confirm.
- The macvlan path runs below the parent netfilter: the experimental namespace can inject
  frames with the attach MAC that the host firewall does not inspect. Bounded by the
  single-peer lab trust, the experimental namespace and the exact `h4j0` boundary.
- Importing IPvlan L2 was rejected: it dispatches ingress by destination L3 address and
  cannot deliver SID-addressed transit frames.
- Four observations are preserved and never counted as security PASS results: two
  raw-injection `UNSUPPORTED` tool limitations, one `NATIVE_REJECTION`, one `NOT_QUALIFIED`.
- The window is bounded (90 minutes, bounded functional traffic); recovery was not rehearsed.

## 9. Required owner confirmations

The owner must confirm every item in
[`runbook.md`](runbook.md#1-authorization-gate-blocking) in writing before execution:

- [ ] Maintenance window and owner presence.
- [ ] Independent production observer.
- [ ] SR-IV-B portable recovery package verified; independent wired recovery access.
- [ ] No concurrent VXLAN, SADR, FRR or other qualification work.
- [ ] Temporary use of the existing isolated lab VXLAN; no VXLAN/SADR configuration change.
- [ ] The overlay is a single-peer trusted segment; no other host can inject VNI 900.
- [ ] The exact temporary ER-X `H4_BOUNDARY`/`H4_INNER` rules in §4.
- [ ] `seg6_enabled` stays disabled: the run pins `H4_ALL_SEG6=0 H4_UL_SEG6=0`, writes 0 and restores the recorded value; IPv6 forwarding (`all` and underlay) is authorized.
- [ ] The temporary Jayne macvlan attach and its move into `h4j0`; parent `promiscuity` 1
      while present, restored to 0; no initial-namespace forwarding/`accept_ra`/default
      route/`H4_HOSTFWD` change.
- [ ] Active SRv6 service with the unwaived stock-core validator residual.
- [ ] Module load/remove on the production ER-X; maximum duration, packet limits and abort
      authority.

## 10. Explicit exclusions

No H5 execution, no merge, tag, release or binary publication, no persistence or autoload,
no Unraid, VLAN, switch, VXLAN/SADR, BGP, Kubernetes or firmware change, no forced module
load and no security waiver. If any confirmation above is refused, the run stops.

Do not execute any step of this package until the owner authorizes it separately.
