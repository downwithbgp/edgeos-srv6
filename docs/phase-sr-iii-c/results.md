# SR-III-C executed results

Branch `sr-iii-c/root-cause-and-qualification`, baseline
`5eb1367b28a3397251ed8604a3f1c625aaaa4627`. This report records executed
results; source inspection or test existence is never recorded as runtime PASS.

## 1. G6 route recovery — PASS

Root cause was two harness defects, not a module defect:

1. The isolation suite left the sender's outer route on SID42 (table 402,
   unreachable) after the table-402 case, so the withdrawal was vacuous and the
   re-add test never exercised table 401.
2. The nonmatching-source test did not pin the source; the kernel selected the
   newly added `::3` address, so the send matched the `from ::3` route.

The independent three-node reproduction (`g6-repro.sh`) reproduces the recorded
failure with the outer route on SID42 and recovers by changing only that route
to SID41. With pinned sources and packet capture, the corrected isolation suite
is `pass=12 fail=0` and the reproduction `pass=13 fail=0` under KASAN. No stale
destination, negative-cache or neighbour-retention defect was found.

## 2. G10 MIPS End.DT6 — PASS

`4294967168 = 0xffffff80 = -128 = -ENETUNREACH` on MIPS is the route's stored
`RTA_CACHEINFO.rta_error` (`dst.error`), not an `NLMSG_ERROR`. Raw
`RTM_NEWROUTE` probes show:

- MIPS 4.14 `dev lo`: ACK error 0, stored `RTN_UNREACHABLE`, error 4294967168.
- MIPS 4.14 `dev eth0`: ACK error 0, stored `RTN_UNICAST`, error 0.
- x86-64 4.14 `dev lo`: ACK 0, UNREACHABLE, error 4294967195 (-101 = x86
  `ENETUNREACH`).
- x86-64 6.8: `dev lo` is stored UNICAST; the loopback promotion is gone.

The 4.14 `ip6_route_info_create()` loopback promotion is architecture-
independent; the value difference is the architecture's errno numbering. The
Malta End.DT6 route must use the non-loopback ingress device.

With `dev eth0`, actual Malta forwarding and connected legacy/modern interop
pass 11/11: both directions, UDP/TCP, End.X multi-segment, withdrawal/recovery,
table isolation, ICMPv6 unreachable, PMTUD PTB, active-SID unload refusal and
clean teardown. No alignment exception, oops or warning was recorded.

## 3. G5 connected interoperability — PASS

Private tap/bridge Ethernet between legacy Malta (4.14.54 module) and modern
6.8 native SRv6. Both encapsulation/termination directions, UDP/TCP, End.X,
withdrawal/recovery, PMTUD and ICMPv6 errors pass; packet captures prove the
outer SRH and decapsulated inner packets. This is not MT7621 qualification.

## 4. G8 restricted boundary — PASS with constraints

Raw injection measured SRH-bearing and SRH-less End.DT6 delivery, Destination
Options, Hop-by-Hop, untrusted ingress and inner destinations. Result 15 PASS / 4 FAIL / 1 SKIP (two recorded PASSes are vacuous/ineffective; the effective behavioral pass count is 13):

- Locator-prefix, ingress-interface and inner-FORWARD policy are effective and
  counted. Outer INPUT/FORWARD do not see the outer packet; PREROUTING is the
  boundary.
- `rt ! --rt-type 4` does not match SRH-less traffic on this kernel;
  SRH-presence negation is NOT EXPRESSIBLE. The model must not rely on it.
- Destination-Options forms are delivered.
- Hop-by-Hop-before-SRH/inner forms are dropped by the first forwarding router
  (`Ip6InHdrErrors=1`, r2 PREROUTING counter 0, no r2 ingress capture); the SID
  never sees them. This is native legacy-stack behavior, not a firewall bypass.
- Untrusted ingress is dropped and counted; the trusted path is delivered.
- Permitted inner destinations are delivered; the table-100 unreachable
  destination is dropped.
- HMAC was not used; the stock-core residual is unwaived.

## 5. G7 lifecycle — PASS

Expanded suite: insertion side effects, traffic path, route replacement under
traffic, namespace teardown under traffic, device removal, deferred destruction
and exact refcount checks. `pass=18 fail=0` under KASAN and `pass=18 fail=0`
under lockdep/RCU-debug/kmemleak; kmemleak clean. Allocation-failure injection
is NOT TESTED; the debug build enables FAILSLAB but no allocation-failure test was exercised. No forced
removal was used.

## 6. G9 FRR — BLOCKED

zebra 10.7.1 rejects `static-sids` (`EC 100663304 No such command`); the model
is staticd-side. With the SID in `staticd.conf`, the SID table is still empty
and no SID route appears. staticd runs and announces as ZAPI client 17; zebra
logs a closed `BE-client` and `/frr-interface:.../state` operational errors,
and `mgmtd` is absent from the process list. The BE-client loop is zebra's
management client; a staticd-specific BE failure is not proven, and the empty
SID table is not fully root-caused. A: not demonstrated. B: connected/RA routes
are visible, but no zebra-installed SID netlink route was observed. C: not yet
justified until the management/northbound runtime is functional and the uDT6
default-VRF path is reached. No external FRR repository was modified.

## 7. Strategy B — NOT SELECTED

The modern 6.8 native integrated reference preserves the tested dataplane but
does not correct the PREROUTING-only/stock-core residual. No vendor `ipv6.ko`
rebuild, consumer-compatibility or deployment test was performed. Strategy A
remains preferable for the single-device model.

## 8. Single-device H0-H6 — H2 BLOCKED

The progressive plan and recovery requirements are in
`docs/phase-sr-iii-c/h0-h6-plan.md`. H2 is blocked by the unwaived stock-core
residual and the absence of a verified backup/independent-recovery package and
separate H2 authorization. No hardware level was authorized or executed.

## 9. Environment and limits

Jayne: 20 CPUs, 49.8 GB RAM, ~176 GB free. QEMU 8.2.2/KVM; Malta TCG. MIPS
builds used `lochnair/debian-crossenv:mipsel`. No production ER-X, physical
module load, firmware change, security waiver, tag or release was performed.
Generic Malta is not MT7621. Allocation-failure injection, full stock VXLAN/
firewall regression, FRR SID programming and vendor Strategy B compatibility
remain NOT TESTED.
