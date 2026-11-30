# SR-III-C restricted boundary model (G8)

## Method

`test/sr-iii/netfilter-raw.sh` uses a raw Ethernet/IPv6 injector
(`test/sr-iii/tools/sr6inject.c`) to send packets that iproute2 cannot
construct: SRH-less IPv6-in-IPv6, Hop-by-Hop/Destination-Options chains, and
an untrusted ingress. Real `ip6tables` counters, packet delivery and the
receiver's `/proc/net/snmp6` decide each case.

## Measured results

`SRIII_netfilter_raw_RESULT pass=15 fail=4 skip=1`

| Case | Outcome |
|---|---|
| SRH-bearing outer packet to SID | delivered; PREROUTING counter 1 |
| SRH-less IPv6-in-IPv6 to SID | delivered by End.DT6; no SRH required |
| `rt ! --rt-type 4` on SRH-less traffic | **not matched** (counter 0); not expressible |
| SRH-bearing survives the `rt` rule | delivered |
| Destination Options before SRH | delivered |
| Destination Options without SRH | delivered |
| Hop-by-Hop before SRH/inner | dropped before r2 |
| Hop-by-Hop + DO before SRH/inner | dropped before r2 |
| Untrusted-interface SID | dropped; rule counter 1 |
| Trusted-interface SID with the same rule | delivered |
| Permitted inner destination | delivered; inner FORWARD counter 1 |
| Prohibited inner destination (table-100 unreachable) | not delivered |
| Outer INPUT/FORWARD visibility | 0; PREROUTING is the measured boundary |

The Hop-by-Hop cases are dropped by the **first forwarding router** (`left`),
not by the module: `left` reports `Ip6InHdrErrors=1`, r2's PREROUTING counter is
0, and the r2 ingress sniffer sees nothing. This is a native 4.14 forwarding
stack behavior for these packet forms; the SID is never reached.

## Boundary assessment

The stock EdgeOS/ip6tables architecture can express the required boundary
without changing the core IPv6 module:

- **Locator-prefix allow/drop in mangle PREROUTING** works for SRH-bearing,
  SRH-less and Destination-Options forms.
- **Ingress-interface policy in PREROUTING** works and is counted.
- **Inner-destination policy in FORWARD** works for decapsulated traffic.
- **Outer INPUT/FORWARD rules do not see the SRv6 packet**; they are not a
  boundary and are not claimed as one.
- **SRH-presence negation is not expressible** with the stock `rt` matcher on
  this kernel. The model must not rely exclusively on SRH detection; the
  locator-prefix and ingress-interface rules are the enforceable properties.
- **SRH-less End.DT6 is accepted** by the module. This is normal End.DT6
  behavior; the restricted model permits it only inside the authorized
  locator/interface boundary.
- Hop-by-Hop-before-SRH packets never reach the SID on this forwarding path;
  the module's handling of that form is therefore NOT TESTED. This is not a
  firewall bypass.

HMAC was not used. The stock-core security residual (the core IPv6 module's
SRv6 path and the netfilter integration gap) remains **unwaived**; the new
extension's demonstrated exposure is limited to the locator/interface/inner
properties above.
