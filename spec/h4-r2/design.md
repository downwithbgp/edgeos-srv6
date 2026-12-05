# H4-R2 design — namespace-confined physical deployment correction

Status: **DRAFT FOR INDEPENDENT REVIEW. OFF-DEVICE ONLY. PHYSICAL H4 REMAINS
UNAUTHORIZED.** Baseline `6544781f7854ae051cfef82108aa3a517b3de21a`.

## 1. Evidence and discovery basis

Read-only Jayne discovery found the existing transport `vxlan900c`: VNI 900, MTU 1430,
destination port 4789, one configured remote, IPv6 underlay on `enp1s0`, a lab ULA address
and link-local address only, no default route, no `ip6tables` reference, and **no bridge
membership**. A separate Route64 transit VXLAN is out of scope. The underlay and ULA values
are private and remain outside Git.

A disposable lab VXLAN (documentation addresses) was used to compare direct attachment
mechanisms. Results:

| Mechanism | Parent `promiscuity` | Bidirectional ND/ping | UDP/TCP | MTU | Notes |
|---|---|---|---|---|---|
| IPvlan L2 (`nodad`) | 0 | 3/3 both directions | to be covered by full H4 | 1430 path carries 1382-byte ping; 1400 is fragmented when DF is unset | shares the parent MAC; no VXLAN flag change |
| macvlan `private`/`bridge` (`nodad`) | 1 while present | 2-3/3 after warm-up | both directions | same | distinct MAC; temporary parent promiscuity |

The source audit found no `seg6_enabled` reference in the standalone `seg6_local.c` or
`seg6_iptunnel.c`; the stock `ipv6_srh_rcv()` checks the minimum of global
`all.seg6_enabled` and ingress-interface `seg6_enabled`. The empirical matrix below is
therefore mandatory.

## 2. Selected architecture

### 2.1 Selected — macvlan `private` on the existing VXLAN (re-selected on runtime evidence)

The original selection was IPvlan L2. Runtime qualification **rejected IPvlan for this
transport**: `ipvlan_handle_mode_l2()` dispatches unicast ingress with
`ipvlan_addr_lookup(port, lyr3h, addr_type, true)` on the *destination* L3 address, so a
frame whose destination is a SID (a `seg6local` route, never a slave address) matches no
slave and is passed to the parent stack, where it is dropped. Creating the IPvlan
succeeds; it simply cannot carry the transport. Measured with scoped counters: IPvlan L2
SID-addressed transit delivery `transit=0`, macvlan `bridge`/`private` `transit=3`
(`manifests/h4/evidence/r2-transport-selection.log`, driver
`scripts/h4/run-transport-selection.py`).

- Create a temporary macvlan `private` interface on `vxlan900c` in the initial namespace,
  MTU 1430, and move it into the experimental `h4j0` namespace as `h4j0u`.
  `private` is preferred: it blocks communication between the experimental attach and the
  parent's own address, the strictest confinement available.
- Assign a new experimental address in the existing lab ULA `/64` with `nodad`; do not
  reuse or move the existing `vxlan900c` address. The private value is supplied outside Git.
  Suppress the automatic link-local: set `addr_gen_mode=1` in the target namespace before
  `up` and `addrgenmode none` after the move (the setting does not survive the move alone).
- Do not add initial-namespace locator routes, a host forwarding sysctl change, an
  `accept_ra` change, a default-route change, or an `H4_HOSTFWD` chain.
- Keep all SRv6 routes, tables, SIDs, boundary/inner chains and service namespaces in
  `h4j0`/the service namespaces. The initial-namespace mutations are the temporary macvlan
  creation and its move, plus the transient parent `promiscuity 1`; the VXLAN
  VNI/remote/local/MTU/port/addresses and its permanent FDB entry are unchanged.
- The macvlan has a distinct MAC, so the shared-MAC egress residual of the IPvlan plan
  does not apply. The experimental namespace can still inject arbitrary frames into the lab
  segment with that MAC, and the macvlan path runs below the parent netfilter, so the host
  firewall does not see it. Bounded by the single-peer lab trust, the experimental
  namespace and the H4 boundary; stated in the owner package.
- The parent `promiscuity` is 1 while the macvlan exists and returns to 0 when it is
  deleted; the rehearsal asserts both.

### 2.2 Rejected — IPvlan L2 (fallback is not automatic)

IPvlan is rejected for this transport on the evidence above, not for a configuration
error. It remains the preferred mechanism only for an endpoint-addressed use, where the
traffic's L3 destination is the attached address itself. Do not re-select it without a
new measurement showing SID-addressed transit delivery.

### 2.3 Rehearsal transport

The corrected full rehearsal runs in a disposable namespace stand-in of the physical
transport:

- `h4lab` holds `br-h4`, the QEMU tap, an underlay veth and a VXLAN `vx900e` (VNI 900, MTU
  1430) attached to `br-h4`.
- `h4host` holds the other underlay veth and a VXLAN `vx900j` (VNI 900, MTU 1430) with a
  documentation-prefix lab address; the macvlan `private` `h4j0u` is created on `vx900j` in
  `h4host` and moved to `h4j0` with a documentation-prefix underlay address, `nodad` and
  the link-local suppressed (`addr_gen_mode=1` in the target namespace before `up`,
  `addrgenmode none` after the move). The parent `promiscuity` is 1 while present and the
  rehearsal asserts it returns to 0.
- `h4host` simulates the production initial namespace: `all.forwarding=0`, no host locator
  routes, no `H4_HOSTFWD`, and a `FORWARD` policy DROP with a sentinel rule. The rehearsal
  asserts that the H4 traffic never increments the host sentinel.
- The ER-X guest, service namespaces, SIDs, tables, boundary chains and checkpoints remain
  the reviewed H4 harness. The guest underlay peer and source allowlist are the macvlan
  underlay address; the transfer route is disabled.

The lab VXLAN and macvlan are disposable and use documentation prefixes; the physical
`vxlan900c` is not touched by the rehearsal.

### 2.4 Malta/physical differences

Malta uses the H3 reference kernel/module and an emulated Ethernet underlay; the physical
ER-X uses the exact vendor artifact, the existing `vxlan900c`, and the macvlan. The lab
VXLAN is a disposable stand-in with the same VNI/MTU/VXLAN semantics. The final rehearsal
executes the same logical mutation and teardown sequence; the underlay driver difference is
recorded, not hidden.

## 3. Teardown correction

The harness and all documents use this order for each endpoint:

1. Stop experimental senders/receivers/injectors and remove their temporary files.
2. Remove the experiment-owned service and SID `proto 99` routes (exact prefixes).
3. Verify the SID/service routes are absent and no SID is locally invocable.
4. Remove remaining experiment-owned forwarding state (tables, decoy, transfer, outer).
5. Restore the recorded `seg6_enabled`/forwarding/`tunsrc` values while the boundary chains
   remain installed.
6. Remove experiment-owned interfaces, veths, the SID anchor and namespaces after their
   forwarding state is gone.
7. Verify no experimental forwarding exposure remains.
8. Remove the experiment-owned boundary jumps and chains using the saved exact rule set;
   verify the chain matches the saved set before deletion; retain and stop on mismatch.
9. Verify the module reference count has drained; do not remove while referenced.
10. Perform one normal `rmmod`.
11. Compare production invariants and report.

The boundary is never removed before the protected routes. Exact route deletion and a
saved rule set replace positional deletion or blanket production-table flushes. The Jayne
macvlan is removed after the `h4j0` forwarding state and the parent promiscuity is
verified restored to 0; the VXLAN remains. If route removal or
sysctl restoration fails, the protective boundary is retained and cleanup stops; the
harness reports `TEARDOWN_RETAINED` and does not `rmmod`.

Failure injection covers: normal completion, assertion failure, timeout, partial setup,
route-removal failure with boundary retention, and preserve-mode abort. Preserve mode
retains evidence and the lab state for inspection instead of silently deleting it.

## 4. ER-X global-setting matrix

The matrix uses the macvlan ER-X guest with the qualified Malta module and runs H4-B..H4-D
for the seg6 combinations and H4-B..H4-C for forwarding/tunsrc; the guest records and
restores the baseline; the matrix wrapper captures the guest `seg6_enabled`/forwarding
values.

| Combination | `all.seg6_enabled` | ingress `seg6_enabled` |
|---|---:|---:|
| S0 | 0 | 0 |
| S1 | 1 | 0 |
| S2 | 0 | 1 |
| S3 | 1 | 1 |

A second focused matrix covers `all.forwarding`/ingress forwarding (0/1 combinations) and
`tunsrc` set/unset. The result table records which paths (encapsulation, End, End.X,
End.DT6, multi-segment, SRH-less) require each setting. The production
`default.seg6_enabled`/`default.forwarding` are recorded and never changed; new production
interfaces inherit their existing defaults.

### 4.1 Measured result — the minimum is smaller than the plan assumed

Executed on the macvlan transport with the H3 Malta reference build; every case records the
values actually in effect, read back from the guest rather than trusting the command issued
(`manifests/h4/evidence/r2-sysctl-matrix.log`).

| Case | seg6 all/ingress | forwarding all/ingress | tunsrc | Result |
|---|---|---|---|---:|
| S0 | 0 / 0 | 1 / 1 | set | 46 / 0 |
| S1 | 1 / 0 | 1 / 1 | set | 46 / 0 |
| S2 | 0 / 1 | 1 / 1 | set | 46 / 0 |
| S3 | 1 / 1 | 1 / 1 | set | 46 / 0 |
| F00-T1 | 1 / 1 | 0 / 0 | set | 33 / **8** |
| F11-T1 | 1 / 1 | 1 / 1 | set | 41 / 0 |
| F11-T0 | 1 / 1 | 1 / 1 | **unset (::)** | 41 / 0 |

1. **`seg6_enabled` is not required, globally or per interface.** S0 (`all=0`,
   `ingress=0`) passes encapsulation, End.DT6 and End.X + multi-segment exactly as S3 does.
   The standalone implementation installs its SIDs as `seg6local` LWT routes, so the packet
   is delivered through the `lwtunnel_input_redirect` and never traverses the stock
   `ipv6_srh_rcv()` gate that reads `seg6_enabled`. This is the route-driven implementation
   the requirements preferred: **no global SRH-reception exposure and no global
   `seg6_enabled` mutation is needed at all.**
2. **IPv6 forwarding is required.** F00-T1 fails 8 assertions: encapsulation/End.DT6 on
   Jayne and End.DT6 on the ER-X do not deliver. The decapsulated inner packet needs
   forwarding to reach the service veths.
3. **Tunnel-source state is not required.** F11-T0 leaves `tunsrc` unset (`::`) and passes
   every path; the encapsulation route selects the outgoing interface address as the outer
   source. No shared tunnel-source state has to be changed or restored.

The residual is that this is reference-build evidence; the physical ER-X runs the exact
vendor artifact and the preflight must confirm the same behaviour there. The owner package
carries that residual.

The source evidence is the stock `ipv6_srh_rcv()` check and the absence of
`seg6_enabled` references in the standalone LWT code, which the measurement now confirms.

## 5. Firewall integration

- Remove the broad `-d 2001:db8::/32 -j DROP` from the ER-X boundary. Unmatched traffic
  returns to the parent production chain; the exact experimental locator/service prefixes
  remain covered by specific rules.
- Scope every allow/drop to the exact overlay interface, source and destination prefix.
  Reconcile the locator prefix to the exact `/64` used by the SIDs; the old host `/48`
  rules disappear with the host chain.
- Classify each ACCEPT/RETURN:
  - authorized-SID ACCEPT: intentionally terminates the experimental chain so the exact
    experimental tuple is not blocked by the production parent; proven with a sentinel
    DROP inserted after the jump;
  - service-egress ACCEPT: intentionally terminates before the seg6 input redirect for the
    experiment-owned service veths; exact per-veth scope;
  - underlay/service RETURN: resumes the parent production policy;
  - locator/doc DROP: only exact experimental/test prefixes.
- Add a rehearsal sentinel in the lab parent `PREROUTING` after the H4 jump and verify:
  authorized experimental traffic bypasses it; unauthorized/non-experimental traffic still
  reaches it; the sentinel counter is unchanged for the experimental tuple. The host
  `H4_HOSTFWD` sentinel is absent; the `h4host` FORWARD-DROP sentinel must not increment.
- Save the installed experiment rule set and use it for exact teardown. The public rule
  manifest is generated from the rehearsal's live `ip6tables -S` output with private
  underlay values replaced by placeholders.
- Keep the VXLAN/source matching documented as non-cryptographic, single-peer laboratory
  trust; no WAN or production interface exposure.

## 6. Mutation manifest

`manifests/h4/mutations.json` is the machine-readable physical plan. Each entry records:
`target`, `namespace`, `object`, `identity`, `before`, `intended`, `ownership`,
`cleanup`, `authorization`, `rehearsal_evidence`. Objects include the ER-X module, sysctls,
`tunsrc`, namespaces/veths/anchor, service addresses, routes, SIDs, boundary/inner chains
and jumps; the Jayne macvlan, `h4j0`/service state, SIDs/routes/chains and the unchanged
VXLAN. The final rehearsal and the manifest are generated/checked together.

## 7. Qualification plan

1. Two clean full H4 rehearsals in the macvlan transport mode; H4-A..H4-G mandatory; four
   classified observations preserved.
2. The ER-X global-setting matrix and forwarding/tunsrc matrix.
3. Normal teardown, abort-mode drill, preserve-mode drill, partial-setup failure,
   route-removal failure with boundary retention.
4. Production-policy sentinel checks on the ER-X and the Jayne host; host
   forwarding/default-route invariant comparisons.
5. Independent review of the mutation manifest, harness, firewall rules, teardown order and
   evidence; resolve blocking findings.
6. Only then produce the concise owner authorization package. Physical H4 is not performed.

## 8. Open risks / review items

- IPvlan shares the parent VXLAN MAC; the experimental namespace can see existing lab L2
  frames. The boundary must drop/return them and the owner package must state the residual.
- The physical VXLAN's existing lab ULA address must remain on `vxlan900c`; the macvlan uses
  a new address. The ER-X route to the Jayne locator changes to that new address
  (experiment-owned).
- The stock `seg6_enabled` behavior may require a global setting; the matrix decides. If it
  does, the owner package must explicitly scope and restore it.
- The broad documentation-prefix drop removal changes the H4-G negative expectations; the
  sentinel/parent-policy tests replace those expectations.
- The full macvlan-mode rehearsal must be executed before the owner gate; the lab attachment
  test alone is not complete physical-plan qualification.

## 11. Independent review resolution

The independent plan review found two blocking and twelve should-fix items. These
amendments are normative and supersede conflicting earlier text.

1. **Final containment (blocking).** Replace the broad destination doc-drop with a final
   source-scoped containment rule after the exact allows:
   `-i <overlay> -s <experimental-underlay>/128 ... -j DROP` (counted), and the `h4j0`
   equivalent for the ER-X underlay. Traffic from outside the experimental source returns
   to the parent production policy; traffic from the trusted experimental source that
   matches no exact allow is dropped and counted. No unprotected live-SID window remains.
2. **Setup ordering (blocking).** Sysctls → topology/interfaces → boundary/inner chains and
   jumps → rule-set verification/capture → SID/service routes. No SID/service route before
   the boundary is verified. Drill setup failure before and after the boundary install.
3. **Attach egress.** The IPvlan plan shared the parent MAC; the selected macvlan has a
   distinct MAC, but the experimental namespace can still
   inject arbitrary L2/L3 frames (spoofed source, broadcast, MLD/RA) into the lab segment,
   and the ipvlan path is below the parent netfilter, so the host firewall does not see it.
   The residual is bounded by the single-peer lab trust, the experimental namespace and the
   exact H4 boundary; the owner package states it.
4. **Link-local (superseded by the re-selection).** IPvlan would have shared the parent
   EUI-64 LL. The selected macvlan has its own MAC, so no shared-LL collision exists; the
   link-local is still suppressed on the attach for hygiene and the suppression is applied
   in the target namespace before `up`.
5. **ipvlan module (superseded).** The selected transport uses the `macvlan` driver; its
   prior state and the attach lifecycle are recorded in the mutation manifest instead.
6. **macvlan selection.** Selected on runtime evidence after IPvlan failed the transit
   test: macvlan delivers SID-addressed frames, IPvlan does not. The transient parent
   promiscuity and the distinct MAC are recorded as manifest mutations and residuals.
7. **Per-interface seg6.** If S1/S2 is required, document the production overlay
   `seg6_enabled=1` mutation, SRH-reception exposure and restoration in addition to the
   global case.
8. **Reference-build evidence.** The matrix runs the H3 Malta reference, not the exact
   vendor artifact; the physical preflight confirms the exact artifact/module state and the
   owner package carries the residual.
9. **Qualification drills.** Add sysctl-restoration-failure and boundary-set-mismatch
   drills to the route-removal drill; retain the hardened negative receiver; run both full
   rehearsals from clean lab environments (fresh QEMU/namespaces, one build image).
10. **ER-X MTU/invariants.** Record and restore the overlay link MTU; include the
    `vxlan900c` flags/promiscuity/MTU/addresses/routes/FDB and the ER-X production
    invariants as before/after assertions.
11. **Manifest.** Add an `assertions` (non-mutation) class for Jayne initial-ns
    forwarding/default routes, ER-X production invariants and VXLAN state; include the
    `ipvlan` module, overlay MTU and the ER-X End.X `nh6`/outer-route retarget to the IPvlan
    underlay. The old initial-ns address is a blackhole.
12. **Sentinels.** The lab parent sentinel may be a DROP in the disposable lab; the physical
    sentinel is a counter/RETURN rule in the experiment-owned chain, never a DROP in
    production PREROUTING.
13. **H4-G attribution.** The out-of-documentation case is replaced by the source-containment
    counter: a packet from the trusted experimental source is dropped by the exact source
    rule; counter + no delivery are the PASS evidence. "No route" alone is not sufficient.
14. **Host baseline.** Model the recorded Jayne initial-ns forwarding value and `FORWARD`
    policy; the invariant is the recorded value and absence of `H4_HOSTFWD`, not an assumed
    `all.forwarding=0`.
