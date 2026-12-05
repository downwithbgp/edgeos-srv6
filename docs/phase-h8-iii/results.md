# H8-III — SRv6 PMTUD defect isolation

Status: **EXECUTED OFF-DEVICE.** The H8-II functional baseline is
preserved unchanged (two-site fabric **88/0**, lifecycle **17/0**,
application MTU **10/0**). The PMTUD verdict remains **FAIL**, but the
root cause is now **ESTABLISHED** by execution tracing rather than
inferred from source. Condition B **FAILS** independently. The
April 2026 `dst_cache` series is merged and already backported here, so
it is **REJECTED** as the cause. There is **no configuration-only
correction**; the only available action is a deployment MTU constraint,
recorded as a mitigation and explicitly not a PMTUD repair.

## 1. Root cause

For an LWT seg6 encapsulation route the packet is expanded inside
`seg6_output_core()` **before** `dst_output()` runs. The egress MTU
check in `__ip6_finish_output()` / `ip6_fragment()` therefore operates
on the encapsulated skb, and the `fail_toobig` branch calls
`icmp6_send()` on that **outer** header.

Traced on the headend for one oversized DF probe
(`manifests/h8-iii/evidence/h8ii-pmtud-trace.log`):

| Observation | Value |
|---|---|
| error handed over | `icmp6_send type=2 code=0 skb_len=1512` |
| fragmentation | `Ip6FragFails+1`, `Ip6FragCreates+0` |
| error generated | `Icmp6OutPktTooBigs+1` |
| error received by the same namespace | `Icmp6InPktTooBigs+1` |
| decapsulating PE | all deltas zero |
| original sender | no PTB, no delivery |
| fitting 1200-byte control | delivered |

The PTB quotes the outer packet and is addressed to the outer source —
the tunnel ingress itself — where it is consumed locally. Nothing
relays it to the original inner sender. Compare `ip6ip6`:
`ip6_tnl_xmit()` tests the MTU before pushing the outer header and
`ip6_tnl_err()` relays a downstream PTB inwards, which is what RFC 2473
requires of a tunnel entry point.

An outer-addressed PTB is not by itself incorrect. The defect is the
missing relay to the party that can act on it.

## 2. Conditions

**Condition A — FAIL.** Headend egress constricted; the encapsulated
packet is never emitted and no PTB reaches the sender (the H8-II result
reproduced unchanged).

**Condition B — FAIL, independently.**
`H8III_CONDB_RESULT pass=7 fail=0`
(`manifests/h8-iii/evidence/h8iii-condb.log`). The headend egress is
left sufficient (1500) and only the downstream transit link is
constricted (1400). The 1200-byte control delivers. The 1300-byte probe
gives inner 1348 / outer 1412: the transit records `Ip6FragFails+1`
and `Icmp6OutPktTooBigs+1` (which also proves the encapsulated packet
reached the constricted link), the headend records
`Icmp6InPktTooBigs+1`, and the sender still receives nothing. Condition
B therefore fails on its own and is not confounded by condition A.

## 3. Upstream comparison

| Item | Value |
|---|---|
| Series | `[PATCH net v3 0/2] seg6: fix dst_cache sharing in seg6 lwtunnel` |
| Author / posted | Andrea Mayer, 2026-04-03 |
| Merged | yes — netdev/net.git main, by Jakub Kicinski, 2026-04-07 |
| Commits | `c3812651b522` (seg6_iptunnel), `32dfd742f06a` (selftest) |
| Fixes tag | `6c8702c60b88` |
| Stable | yes; already backported here |
| Evidence in this kernel | BTF `struct seg6_lwt` exposes `cache_input`/`cache_output`; the upstream selftest **passes** |

That defect is therefore **not causal** here. It was rejected on
evidence, not on source similarity.

## 4. Correction

A per-route MTU on the encapsulation route was tried and **rejected**:
the route shows `mtu 1436` and the sender still gets no PTB, because
IPv6 forwarding does not honour per-route MTU metrics.

The correction that works is a deployment constraint: constrain the
inner MTU to 1436 (underlay 1500 − 64-byte SRv6 overhead) at the
sender-facing link. `H8III_FIX_RESULT pass=5 fail=0`
(`manifests/h8-iii/evidence/h8iii-fix.log`): the oversized probe fails
visibly at the sender, the headend no longer silently drops it
(`Ip6FragFails+0`), and a probe below the inner MTU delivers again.

This is an operational mitigation, **not** a PMTUD repair. A real fix
requires a kernel change to relay the encapsulation-induced MTU failure
to the inner sender; it has not been developed or submitted.

## 5. Reproducer

`test/h8-iii/srv6_pmtu_notify.sh` — namespace-only, no Kubernetes or
FRR, deterministic setup with static neighbours, explicit MTUs, a
positive forwarding control, a discriminating PMTUD assertion and a
cleanup trap.

| Scenario | Exit | Meaning |
|---|---|---|
| `SELFTEST_SCENARIO=lwt` | 1 | defect reproduced; positive control still passes |
| `SELFTEST_SCENARIO=ip6ip6` | 0 | same assertion satisfied through a notifying tunnel |

Evidence: `manifests/h8-iii/evidence/h8iii-selftest.log`.

## 6. Verification

CI run `47412174333` on `6e18a41` concluded **failure**, in the
`Validate` step. Cause: the publication audit inside `make check`
reported `high=2` — two IPv4-formatted Cilium BGP router identifiers (a
32-bit protocol field derived from the disposable kind node's
management address) in `manifests/h8-ii/evidence/h8ii-twosite.log`.
Resolved with a narrow, documented allowance for exactly those two
values in that one file, matching the existing H7/H8 router-identifier
precedent. The interrupted aggregate from the previous increment was
never reported as a pass. After the fix the complete suite was run to
completion: **`make check` RC=0**.

## 7. Remaining work

The kernel correction itself — relaying an encapsulation-induced MTU
failure to the original inner sender, analogous to `ip6_tnl_err()` — is
the outstanding item. Until it exists and is verified, PMTUD stays
FAIL, no upstream submission is warranted, and the MTU constraint
remains the only mitigation.
