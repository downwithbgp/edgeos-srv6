# H5 baseline root cause — off-device reproduction

Status: **ANALYSIS ONLY — NO PHYSICAL MUTATION.** This document records why the retired
`2001:db8:4000::/64`-based baseline failed and what the corrected baseline must do. The
three negative physical attempts are preserved unchanged in [`results.md`](results.md) and
[`../../manifests/h5/campaign.json`](../../manifests/h5/campaign.json).

## 1. Method

A disposable Linux namespace model reproduced the physical path:

- ER-X main namespace and an ER-X service namespace (`h4e1`-equivalent);
- Jayne `h4j0` underlay forwarder and an `h4j1`-equivalent service namespace;
- a veth pair standing in for the VXLAN underlay (L3 policy and route semantics are the
  same for this diagnosis);
- the exact relevant H4 `H4_BOUNDARY`/`H4_INNER` rule ordering and the H5 rules that the
  retired controller installed;
- an ICMPv6 Echo Request bound to the probe source used by the campaign,
  `2001:db8:4000::21`, destined for `2001:db8:5000::11`.

The only stand-in is the physical VXLAN encapsulation; the firewall and routing decisions
are the target's own kernel semantics. No kernel module is needed for this path.

## 2. Observed packet path

| Point | Observation |
|---|---|
| Jayne client | Echo Requests leave with `src 2001:db8:4000::21`, `dst 2001:db8:5000::11` |
| Jayne `h4j0` mangle `H5_BOUNDARY` | Request accepted (`-d 2001:db8:5000::11/128`) |
| ER-X underlay | Both Echo Requests arrive (`2001:db8:4000::21 > 2001:db8:5000::11`) |
| ER-X mangle `H5_BOUNDARY` | **0 packets** match the allow rule; all return to the H4 chain |
| ER-X mangle `H4_BOUNDARY` | `-d 2001:db8::/32 -j DROP` matches **2 packets / 208 bytes** |
| ER-X filter `H4_INNER` | **0 packets**; PREROUTING dropped first |

**First drop point:** ER-X mangle `PREROUTING`, `H4_BOUNDARY` final documentation catch-all
`-d 2001:db8::/32 -j DROP`.

## 3. Why the allow rule did not match

The retired H5 rule was:

```text
-A H5_BOUNDARY -i <underlay> -s <Jayne underlay address> -d 2001:db8:5000::11/128 -j ACCEPT
```

The packet's source inside the VXLAN is the **inner** probe source,
`2001:db8:4000::21`; the Jayne underlay address only appears in the outer VXLAN header,
which is not the address seen by this mangle rule after decapsulation. The rule therefore
never matched. The packet fell through to the H4 documentation drop.

## 4. Two further independent defects

1. **Inner policy.** ER-X filter `H4_INNER` ends with `-i <underlay> -j DROP`. Its accept
   rules cover only `2001:db8:4000::/64` to the H4 service veths. Even after correcting the
   mangle source, the baseline destination `2001:db8:5000::11` would be dropped at the
   `FORWARD` hook.
2. **Reverse path.** The ER-X main table carries the H4 route
   `2001:db8:4000::21/128 encap seg6 mode encap ...`. A reply to the old baseline source is
   therefore SRv6-encapsulated, not native. Reusing `2001:db8:4000::21` as the baseline
   source cannot produce a native bidirectional baseline, and replacing the /128 route
   would break the H4 SRv6 case.

## 5. The "preferred source" observation was a red herring

`ip -6 route get 2001:db8:5000::11` printed `src 2001:db8:4000::11`, the address added to
`h4j1` for the optional ER-X-encapsulation server case. The probe was nevertheless sent
with the explicitly bound source `2001:db8:4000::21`, as the wire capture shows. The old
diagnostic did not use `from` and could not prove which source the probe used. The harness
now uses `ip -6 route get <dst> from <src>` and, more importantly, real delivery checks.

## 6. Address readiness

A freshly created namespace's link-local and `/64` addresses remain `tentative` until DAD
completes. During that interval neighbor solicitation is unanswered and the Echo Request
never leaves the client. The retired precheck's fixed 2-second sleep is not a
synchronization mechanism.

The corrected baseline therefore:

- adds every experiment-owned address with `nodad`;
- disables DAD on the new veths before link-up;
- polls until no experiment address is `tentative` or `dadfailed` and the next hop resolves;
- sends real ICMPv6, UDP and TCP traffic before any measurement.

## 7. Corrected design

The baseline is independent of the H4 service state:

- ER-X receiver namespace `h5e1`, `2001:db8:5000::11/128`;
- Jayne client namespace `h5j1`, `2001:db8:5001::21/128`;
- native ER-X reverse route for `2001:db8:5001::21/128`;
- narrow `H5_BOUNDARY` (mangle `PREROUTING`) and `H5_INNER` (filter `FORWARD`) chains
  pinned to the exact inner source/destination pair, inserted before the H4 chains and
  returning everything else;
- H4 chains, H4 service prefix and H4 routes untouched.

The full baseline is specified in [`../../spec/h5/design.md`](../../spec/h5/design.md) §2.
