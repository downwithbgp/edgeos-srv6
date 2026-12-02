# H4-R1 root cause and harness closure

Status: **off-device root cause established; harness corrected; the physical run was
subsequently executed and is recorded in [`results.md`](results.md).**

The original rehearsal recorded 37 pass / 27 fail. This document records the minimal
reproduction, the single-packet disposition trace, the exact defect, the corrected harness
behaviour and the candidate-integrity position. It does not claim a physical PASS.

## 1. Minimal reproduction

`scripts/h4/run-minimal.py` builds one disposable lab namespace (`h4min`) containing the
QEMU taps, the private bridges and the lab ends of the veths; the modern endpoints are
separate disposable namespaces (`h4src`, `h4svc`). QEMU runs inside the lab namespace; the
host initial namespace receives no route, firewall, interface or forwarding change. The guest is the H3-qualified Malta 4.14.54 reference with the H3-qualified module;
the exact vendor artifact is still the unchanged candidate.

| Stage | Configuration | Result |
|---|---|---|
| T0 | SR-III-C connected interoperability: modern encap -> Malta End.DT6 -> modern receiver, plus the reverse | **PASS 5/0** |
| T1 | Minimal H4: one End.DT6 SID, one service table, one workload, private Ethernet, no boundary policy | **PASS 7/0** |

T1 shows the outer SRH at the modern egress and the legacy ingress, the decapsulated
inner packet at the service egress, the workload receive, and the PREROUTING/post-decap
counters; T0 records the modern-egress SRH and the reverse delivery (5 checks).

The full-harness sysctl probe also settled an earlier suspicion: on the Malta 4.14.54
kernel, `all.forwarding=1` also sets `default.forwarding=1`; a veth created afterwards
inherits `forwarding=1`. `seg6_enabled` is not inherited and the harness sets it per
device. Per-device forwarding was therefore not the defect. Evidence:
[`minimal-probe.log`](../../manifests/h4/evidence/minimal-probe.log).

## 2. Single-packet disposition (failing configuration)

A uniquely marked UDP datagram from `h4e1` to `2001:db8:4000::21` under the complete H4
policy:

1. Sender invocation succeeded (`SENT`, h4e1 namespace route via `h4e1s`).
2. Inner source was `2001:db8:4000::13`, inner destination `2001:db8:4000::21`.
3. The packet reached the legacy root namespace on `h4e1i` and was captured there
   (IPv6/UDP, 55 IP bytes).
4. The mangle `PREROUTING` `H4_BOUNDARY` `h4-service-return` counter incremented
   (1 packet / 55 bytes).
5. The input route lookup matched the main-table `2001:db8:4000::21/128 encap seg6`
   route.
6. `seg6_build_state()` marks **all** seg6 iptunnel modes with
   `LWTUNNEL_STATE_INPUT_REDIRECT`, including `ENCAP` (`net/ipv6/seg6_iptunnel.c`).
   `ip6_route_info_create()` therefore installs `dst.input = lwtunnel_input`
   (`net/ipv6/route.c:1995`), not `ip6_forward`.
7. `seg6_input()` encapsulated the forwarded packet in place and re-injected it, so the
   inner packet was no longer visible to `FORWARD`.
8. The filter `FORWARD` service-egress catch-all (`-i h4e1i -j DROP`) matched the now
   outer SRv6 packet. Its counter recorded **119 bytes = 55 inner + 40 outer + 24 SRH**.
9. The packet never reached `eth0`; the peer boundary allow counter stayed `0->0`; the
   outer SRH capture and the workload receive stayed empty.

The same mechanism dropped the modern-to-legacy service direction at the `h4j1i`
catch-all. Both were caused by a **harness policy-placement defect**, not an SRv6
implementation defect: the kernel deliberately performs the SRv6 input redirect before
`FORWARD`, and the harness had placed the service-egress policy in the wrong hook.
Evidence:
[`root-cause-trace.log`](../../manifests/h4/evidence/root-cause-trace.log).

## 3. Corrected policy

- Service-egress policy is enforced in mangle `PREROUTING`, where the inner packet is
  still visible before the input redirect. It allows the service prefix and the
  link-local/multicast control traffic (ND/MLD) needed for neighbour resolution, then
  drops other global service-egress destinations.
- `FORWARD` keeps the post-decap inbound policy only. The decapsulated packet's actual
  ingress is the underlay (`eth0` on the legacy endpoint, `h4j0u` on the modern
  endpoint), not the dedicated End.DT6 anchor `h4a0`; the inner chain is anchored on the
  real ingress and the `h4-inner-svc1` counter now increments for a kernel-generated
  packet.
- The counter trace also exposed a second defect: the first version of the PREROUTING
  catch-all dropped the service namespaces' neighbour solicitations (56-byte multicast
  packets), so the UDP datagram was queued on an unresolved gateway. The corrected
  policy allows `ff00::/8` and `fe80::/10` from the service interfaces.

## 4. First failing transition

The controlled comparison is:

| Stage | Change | Status |
|---|---|---|
| T0 | SR-III-C known-good topology | PASS (5/0) |
| T1 | Minimal H4 topology, private Ethernet, no boundary policy | PASS (7/0) |
| T2 | H4 service tables and SID locators | exercised by T1 and H4-E |
| T3 | Authorized-source/ingress-interface policy | exercised by H4-C/G negatives |
| **T4** | **Inner forwarding policy in filter FORWARD** | **first failing change; root cause above** |
| T5 | VXLAN transport | physical transport reassessed read-only; the off-device harness models a private Ethernet |
| T6 | Complete H4 topology and security policy | full rehearsal after the correction |

T4 was the first change that caused delivery failure. The failure was demonstrated for
both directions and both was caused by the kernel's ENCAP input redirect.

## 5. Raw-injection limitation

The hand-built `sr6inject` SRH-bearing and SRH-less frames are accepted by the legacy
boundary (allow counter increments, the frame is captured) but are not decapsulated by the
legacy Malta 4.14.54 End.DT6. The modern-side raw injection was attempted but did not
reach the modern End.DT6 through the lab path (its boundary counters stayed zero), so no
modern-side raw-decap claim is made. The SRH-less boundary allow/capture was not measured
independently; the SR-III-C G8 restricted-model acceptance remains the boundary reference,
not an End.DT6-delivery claim. The kernel-generated H4-B/H4-C/H4-D paths deliver the same
authorized SID and are the positive controls. The raw-injection trusted cases are recorded
as **UNSUPPORTED** (tooling limitation) and never as security PASS; the raw-injection
untrusted, spoofed-source, locator and documentation-locator cases remain counter-backed
negatives.

## 6. Candidate integrity

The exact candidate is unchanged:
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` (19,452 bytes,
vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`). The Malta loader still rejects it
with `relocation overflow`; it is never forced. The H3-qualified Malta reference module is
used for the rehearsal. No SRv6 implementation change was made: the evidence establishes a
harness policy-placement defect, not an implementation defect.

## 7. Harness ownership and teardown

- All host-side experimental state lives in `h4lab`/`h4j0`/`h4j1`/`h4j2`/`h4decoy`
  namespaces; the host initial namespace has no experimental route, firewall rule,
  interface or forwarding sysctl.
- The blanket `proto 99` host flush and the positional `FORWARD`/`PREROUTING` deletes are
  gone. The guest deletes exact prefixes and exact jump/rule specifications; host-side
  state is removed with its namespace.
- Teardown records each resource class (guest state, module absence, host namespaces) and
  propagates failure into the final result. The guest restores and reads back the
  forwarding/seg6 sysctls and the tunsrc, and checks for residual namespaces, routes and
  links.
- Service isolation uses distinguishable markers, selected SID/table assertions, the
  empty-table case and the main-table decoy. Extension-header outcomes are classified as
  OBSERVED/NATIVE_REJECTION/NOT_QUALIFIED; they are never counted as security PASS.
- Injection tests verify tool presence and execution, require positive controls and
  counter-backed negatives; missing tooling is FAIL, never PASS.
