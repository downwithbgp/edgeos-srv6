# Phase SR-III design

## 1. Evidence model

Every gate points to a raw log and an artifact hash. The machine-readable matrix is
`manifests/sr-iii/traceability.csv`; gate status is recalculated manually from evidence,
never inferred from a test name.

## 2. Instrumented environments

Two x86-64 Linux 4.14.54 reference kernels are built from the SR-II base config:

- **KASAN**: `KASAN_INLINE`, `DEBUG_LIST`, `DEBUG_OBJECTS`, `REFCOUNT_FULL`,
  `SLUB_DEBUG`, `STACKTRACE`.
- **Debug**: `LOCKDEP`, `PROVE_LOCKING`, `PROVE_RCU`, `DEBUG_ATOMIC_SLEEP`,
  `DEBUG_LIST`, `DEBUG_OBJECTS`, `REFCOUNT_FULL`, `DEBUG_KMEMLEAK`, `SLUB_DEBUG_ON`,
  `DEBUG_PAGEALLOC`, `FAILSLAB`/fault injection.

A third non-instrumented kernel adds built-in IPv6 netfilter/xtables/nftables, VXLAN,
bridge and e1000 for the netfilter and connected-topology work.

## 3. Runtime topology

The functional harness uses five namespaces in one guest:

```
src -- left(encap) -- r1(End/End.X/End.T) -- r2(End.DT6/End.DX6) -- right(service)
```

Each link is a veth pair. A capture occurs before encapsulation (`src0`), after
encapsulation (`left1`), at the intermediate endpoint (`r1r`), after decapsulation
(`r2r`) and at the service interface (`right0`). The observer is a static AF_PACKET tool
with marker correlation and full outer/inner IPv6/SRH/transport parsing.

## 4. Lifecycle design

`seg6_conflict.ko` is a test-only module that reserves `LWTUNNEL_ENCAP_SEG6` or
`LWTUNNEL_ENCAP_SEG6LOCAL`. It forces the two failure points in `srv6_core` init without
symbol hacks or forced unload. After a failed `SEG6LOCAL` conflict, an SRv6 route must be
rejected, proving the successful `SEG6` registration was rolled back.

## 5. Scope boundaries

The design deliberately does not claim:

- that table-based End.DT6 is VRF or multi-tenant isolation;
- that x86-64/KVM is the EdgeOS target;
- that the Malta build or MT7621 hardware was exercised;
- that a disconnected modern native test is interoperability;
- that an installation-only action forwards.
