# SR-III-C restricted boundary model (G8)

## Method

`test/sr-iii/netfilter-raw.sh` uses a raw Ethernet/IPv6 injector
(`test/sr-iii/tools/sr6inject.c`) to send packets that iproute2 cannot
construct: SRH-less IPv6-in-IPv6, Hop-by-Hop/Destination-Options chains, and
an untrusted ingress. Real `ip6tables` counters, packet delivery and the
receiver's `/proc/net/snmp6` decide each case.

## Measured results

`SRIII_netfilter_raw_RESULT pass=15 fail=4 skip=1`. Two of the recorded PASSes
cannot fail as written (the `rt` case uses `expect=either`, and the HBH
locator-DROP case is vacuous because the packet is dropped upstream), so the
effective behavioral pass count is 13.

| Case | Outcome |
|---|---|
| SRH-bearing outer packet to SID | delivered; PREROUTING counter 1 |
| SRH-less IPv6-in-IPv6 to SID | delivered by End.DT6; no SRH required |
| `rt ! --rt-type 4` on SRH-less traffic | **not matched** (counter 0); not expressible |
| SRH-bearing survives the `rt` rule | delivered |
| Destination Options before SRH | delivered |
| Destination Options without SRH | delivered |
| Hop-by-Hop before SRH/inner | dropped before r2 |
| Hop-by-Hop + DO before SRH/inner | dropped before r2 (inferred) |
| Untrusted-interface SID | dropped; rule counter 1 |
| Trusted-interface SID with the same rule | delivered |
| Permitted inner destination | delivered; inner FORWARD counter 1 |
| Prohibited inner destination (table-100 unreachable) | not delivered |
| Outer INPUT/FORWARD visibility | 0; PREROUTING is the measured boundary |

The Hop-by-Hop case is dropped by the **first forwarding router** (`left`):
`left` reports `Ip6InHdrErrors=1`, r2's PREROUTING counter is 0, and the r2
ingress sniffer sees nothing. The r2l sniffer was run for the HBH form; the
HBH+DO form is inferred from the same upstream header-error and zero
PREROUTING counter. The SID is never reached; this is a native 4.14
forwarding-stack behavior, not a firewall bypass.

## Boundary assessment

The stock EdgeOS/ip6tables architecture can express the required boundary
without changing the core IPv6 module:

- **Locator-prefix allow** is measured for the SRH-bearing and raw paths; the
  SRH-bearing DROP is measured in SR-III-B. The raw HBH DROP is vacuous and
  **SRH-less/DO DROP was not separately measured**
  (`srh_less_locator_drop: NOT TESTED`).
- **Ingress-interface policy in PREROUTING** works and is counted.
- **Inner-destination policy in FORWARD** works for decapsulated traffic.
- **Outer INPUT/FORWARD rules do not see the SRv6 packet**; they are not a
  boundary and are not claimed as one.
- **SRH-presence negation is not expressible** with the stock `rt` matcher on
  this kernel. The model must not rely exclusively on SRH detection.
- **SRH-less End.DT6 is accepted** by the module; the restricted model permits
  it only inside the authorized locator/interface boundary.
- Hop-by-Hop-before-SRH packets never reach the SID on this forwarding path;
  the module's handling of that form is therefore NOT TESTED.
- Fragment/non-first-fragment coverage was not added; that remains a gap for
  the firewall model.

HMAC was not used. The stock-core security residual remains **unwaived**; the
new extension's demonstrated exposure is limited to the measured
locator/interface/inner properties above.
