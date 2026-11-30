# SR-III-C G6 root cause and closure

## Verdict

The SR-III-B G6 failure was a **test-harness defect, not a module data-plane
defect**. Two independent harness errors produced the two failing assertions:

1. **Stale outer SID selection.** After the table-402 case, `isolation.sh` left the
   sender's outer SRv6 route pointing at `SID42` (End.DT6 table 402, unreachable).
   The following withdrawal test and the re-add test therefore never exercised
   table 401. The withdrawal assertion passed vacuously and the re-add assertion
   failed even though the table-401 route was installed correctly.
2. **Unpinned source address.** The source-dependent test added `2001:db8:10::3`
   to the sender interface without pinning the send source. The kernel's source
   selection chose `::3` as the default source, so the "nonmatching" send matched
   the `from ::3` route. Delivery did not prove a module defect.

## Instrumented reproduction

`test/sr-iii/g6-repro.sh` runs a three-node topology (`src -- r2 -- right`) and
separates the variables:

| Phase | Outer SID | Table 401 | Result |
|---|---|---|---|
| 1 baseline | SID41 | service route | delivered, SRH capture to SID41 |
| 2 withdraw | SID42 | deleted | timeout |
| 2 re-add | SID42 | restored | timeout (reproduces SR-III-B) |
| 3 same routes | SID41 | restored | **delivered** |
| 4 withdraw | SID41 | deleted | timeout |
| 4 re-add | SID41 | restored | **delivered** |
| 5 matching source | SID41 | `from ::3` + unreachable | delivered |
| 5 nonmatching source | SID41 | `from ::3` + unreachable | timeout |
| 6 neighbour flush | SID41 | default route | delivered after flush |

Phase 3 changes only the sender's outer route (SID42 -> SID41) while leaving the
re-added table-401 route untouched; delivery recovers. Phase 4 then performs the
same withdrawal/re-add with the correct outer SID and passes. This isolates the
failure to the test's outer-route selection.

Packet capture on `src0` proves the transmitted inner sources (`::3` and `::1`);
the receiver's `from` address is no longer inferred from the default source.

## Route/destination-cache and neighbour findings

- No stale destination or negative-cache retention was observed on the re-add
  path. The module performs a fresh `ip6_pol_route()` per decapsulated packet and
  does not hold a destination across packets.
- Withdrawing the service route stops delivery; re-adding it restores delivery
  immediately (phases 3-4).
- A manual neighbour flush is recovered by the next ND exchange (phase 6).
- One residual observation is native 4.14 route-subtree behavior: when a
  source-specific `from ::3` route and a default route coexist in table 401,
  `ip route replace` leaves both, and a nonmatching-source lookup after a
  neighbour flush did not select the default. Removing the source-specific route
  before the flush restores delivery. This behavior is in the kernel's
  `ip6_pol_route()`/source-subtree path called by `seg6local`; it is not a
  module-owned cache. It is recorded as a test-construction constraint, not as a
  G6 failure.

## Changes

- `test/sr-iii/isolation.sh`: reset the outer encap route to SID41 before the
  withdrawal/re-add phase; pin both source-dependent sends; assert the trans-
  mitted source with `srv6sniff`; assert the outer lookup selects SID41.
- `test/sr-iii/g6-repro.sh`: independent instrumented reproduction with route,
  neighbour, counter and packet-capture snapshots at each transition.
- `test/sr-iii/init`, `scripts/sr-iii/build-initramfs.sh`: `g6` profile support.

## Evidence

- `manifests/sr-iii-c/evidence/qemu-isolation-kasan.log`
  (`SRIII_isolation_RESULT pass=12 fail=0 skip=0`)
- `manifests/sr-iii-c/evidence/qemu-g6-repro.log`
  (`SRIII_g6_RESULT pass=13 fail=0 skip=0`)

Both runs used the KASAN 4.14.54 legacy kernel and the SR-III-B hardened module
built against that tree. No KASAN report, warning or refcount finding appeared.
