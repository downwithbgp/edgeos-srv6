# H3 physical packet evidence

Selected `srv6sniff` decoded captures from the isolated H3 topology. They contain only
documentation prefixes (`2001:db8::/32`), link-local addresses and locally administered
veth MAC addresses. They are publication-safe; the raw router and production logs remain
private on Jayne.

| File | Decoded evidence |
|---|---|
| `b-src.cap` | H3-B ingress: outer SRH, DA=SID_DT6, SL=0, inner source/destination preserved |
| `b-mid.cap` | H3-B mid ingress: outer SRH and inner IPv6/UDP |
| `b-term1.cap` | H3-B service egress: decapsulated inner packet, no SRH |
| `b-dst.cap` | H3-B destination delivery: inner service UDP |
| `c-end-mid0.cap` | H3-C End ingress: DA=SID_END, SL=1, two segments |
| `c-end-mid1.cap` | H3-C End transit: DA=SID_DT6, SL=0 |
| `c-end-term1.cap` | H3-C End terminal: decapsulated service packet |
| `c-endx-mid0.cap` | H3-C End.X ingress: DA=SID_ENDX, SL=1 |
| `c-endx-mid1.cap` | H3-C End.X transit: DA=SID_DT6, SL=0 with the mid main route removed |
| `c-endx-term1.cap` | H3-C End.X terminal: decapsulated service packet |
| `c-tcp-term1.cap` | H3-C TCP terminal: decapsulated TCP flow |
| `d-401-term1.cap` | H3-D table 401: decapsulated service packet |
| `d-empty-mid1.cap` | H3-D empty table 400: terminal SID reached, SL=0 |
| `d-empty-term1.cap` | H3-D empty table 400: no service UDP on the egress |
| `d-src3-mid.cap` | H3-D source-dependent: inner source ::3 preserved |
| `d-src1-mid.cap` | H3-D source-dependent: inner source ::1 preserved |
| `e-overhead-mid.cap` | H3-E encapsulation overhead: one-segment outer plen=1372 |
| `e-ptb-src.cap` | H3-E PMTUD: ICMPv6 Packet Too Big |
| `e-unreach-src.cap` | H3-E unreachable: ICMPv6 destination unreachable |
