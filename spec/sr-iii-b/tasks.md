# Phase SR-III-B tasks

Legend: `[x]` executed with evidence; `[~]` attempted with actual failure/blocker;
`[ ]` not tested.

- [x] A1 Branch from `978464a` and audit host/vendor resources.
- [x] A2 Rebuild vendor MIPS module and x86 legacy/KASAN/debug/netfilter modules.
- [x] B1 Execute KASAN isolation suite; record 7 PASS / 2 FAIL.
- [x] B2 Execute netfilter traversal/boundary suite; record 9 PASS / 0 FAIL and the
  outer INPUT/FORWARD bypass finding.
- [x] B3 Build/boot MIPS32r2 Malta kernel, module, BusyBox and iproute2; record partial
  route installation and IPv4 networking.
- [~] B4 Execute FRR 10.7.1 F1/F2: exact package starts zebra/staticd; locator Up, no
  SID programmed, zebra northbound errors.
- [ ] C1 Connected legacy/modern interoperability harness — NOT TESTED.
- [ ] C2 Strategy B prototype and A/B comparison — NOT TESTED.
- [ ] C3 Lifecycle/concurrency/fault-injection expansion — NOT TESTED.
- [x] D1 Preserve raw logs and artifact hashes.
- [x] D2 ADR-0004 execution decision.
- [x] D3 Local commit of the executed candidate and evidence.
