# SR-III-C connected legacy/modern interoperability (G5)

## Topology

```
host netns hsrc --- br-aa/tap0 --- Malta eth0
host netns hright -- br-13/tap1 --- Malta eth1
```

The Malta guest runs the hardened standalone module on 4.14.54 (legacy
dataplane). The host runs 6.8.0 with native SRv6 (modern reference). The links
are private tap/bridge Ethernet segments; no production interface or route is
touched.

## Results

`SRIIIC_MALTA_FORWARDING_RESULT pass=11 fail=0` covers:

| Path | Result |
|---|---|
| modern 6.8 encap -> legacy End.DT6 -> modern receive (UDP) | PASS |
| modern 6.8 encap -> legacy End.DT6 -> modern receive (TCP) | PASS |
| legacy module encap -> modern End.DT6 -> modern receive (UDP) | PASS |
| legacy module encap -> modern End.DT6 -> modern receive (TCP) | PASS |
| modern encap with SRH [End.X, End.DT6] across legacy and modern | PASS |
| table-100 route withdrawal and recovery under traffic | PASS |
| table isolation (main-table route ignored) | PASS |
| ICMPv6 destination unreachable from the legacy SID | PASS |
| ICMPv6 packet-too-big after MTU reduction to 1280 | PASS |

The outer capture on the modern ingress shows the SRH
(`dst=2001:db8:ffff::10`, `SRH ... nseg=1 seg=2001:db8:ffff::10`) and the inner
IPv6/UDP packet. The inner capture on the modern egress side shows the
decapsulated packet (`OUTER_IPV6 src=2001:db8:aa::1 dst=2001:db8:100::1`,
`INNER_UDP`). The End.X path was additionally captured on both Malta eth0 and
eth1: SL 1 -> 0, DA advanced from SID11 to SID12, and the packet was delivered
by the modern right-hand End.DT6.

## Classification

G5 is **PASS for the connected legacy/modern reference topology**. This is not
MT7621 physical qualification and does not claim vendor-image interoperability;
it is the required independent cross-environment evidence using the existing
legacy and modern artifacts.
