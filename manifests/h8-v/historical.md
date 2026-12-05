# H8-V historical attribution

> The Fixes attribution applies to the A-only submission candidate.  The
> experimental Condition B series also carries it but is not submitted.

## Introducing commit

```
6c8702c60b88651072460f3f4026c7dfe2521d12
ipv6: sr: add support for SRH encapsulation and injection with lwtunnels
David Lebrun <david.lebrun@uclouvain.be>
Committed 2016-11-10 by David S. Miller
```

The commit is contained in v4.10 (released 2017-02-19) and introduces both
the LWT encapsulation path and the absence of an LWT error handler.

## v4.10 source evidence

v4.10 `net/ipv6/seg6_iptunnel.c`:

- `seg6_input()` calls `seg6_do_srh()`, drops the inner dst, calls
  `ip6_route_input()` and `dst_input()`.  There is no outer MTU check and
  no PTB addressed to the original sender.
- `seg6_output()` encapsulates first and then looks up the outer route;
  there is no pre-encapsulation MTU check.
- `net/ipv6/icmp.c` dispatches IPv6-in-IPv6 errors only through the
  `ip6ip6_err()` handler; an LWT SRv6 state has no error handler.

These are the same two defects that are demonstrated on 7.4.0-rc5.

## v6.1 source and execution

v6.1 `seg6_input_core()`/`seg6_output_core()` still encapsulate before the
outer MTU is checked and still have no LWT error handler.  A v6.1 kernel
built from the v6.1 snapshot and run in the disposable VM reproduces both
conditions (log: `evidence/historical-v6.1.log`).

## v4.10 execution attempt

The v4.10 kernel built with the current toolchain (gcc 13.3.0) stopped
after the decompressor printed `Booting the kernel` and did not reach the
serial console.  The attempt is recorded in
`evidence/historical-v4.10-boot.log`.  No v4.10 execution result is
claimed.

## Historical differences

- v4.10 has one shared `dst_cache`; 7.4.0-rc5 has separate input/output
  caches and an explicit `seg6_input_route()`/`seg6_output_dst_lookup()`.
- v4.10 has no `seg6_table_lookup()` or per-route `SEG6_IPTUNNEL_TABLE`
  support.  The final association helper uses the route's FIB table, which
  is a 7.4-era capability; this does not change the defect or the Fixes
  attribution.
- The v6.1 `dst_cache`/fragmentation handling differs from 7.4, but the
  observed failure is the same.  The April 2026 merged `dst_cache` series
  was already rejected as causal in H8-III and that negative result is
  preserved.

## Claim

The claim is: the defects were introduced with the feature in v4.10,
were still present in v6.1 (executed), and are present in 7.4.0-rc5
(executed).  It is not a claim that every intermediate release or
configuration was executed, nor that the exact failure was observed for
ten years.
