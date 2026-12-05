# SR-III connected legacy/modern interoperability

Status: **BLOCKED**. No connected legacy/modern topology was built in this phase.

## 1. What exists

- The legacy 4.14.54 guest and the SR-III functional topology.
- A disconnected modern native reference from SR-II on the host kernel
  `6.8.0-149-generic` (`CONFIG_IPV6_SEG6_LWTUNNEL=y`, `CONFIG_IPV6_SEG6_HMAC=y`).
- No tap/bridge or cross-guest link between the legacy guest and a modern peer.

The disconnected reference test is not interoperability. G5 cannot pass from it.

## 2. Required fixture

A future connected harness must provide:

- Legacy Linux 4.14.54 with the standalone module.
- Contemporary Linux with native SRv6, exact version recorded.
- IPv6 transit and at least two independent service networks.
- Multi-segment forwarding and End.DT6 termination in both directions.
- Independently generated packet fixtures and real bidirectional TCP/UDP.
- Route replacement, service withdrawal, MTU/PMTUD, failure recovery and identical
  destination prefixes in independent service tables.

## 3. Current conclusion

G5 is BLOCKED. No native-versus-legacy packet exchange, route replacement or service
withdrawal evidence exists. The SR-II modern native smoke test remains reference-only.
