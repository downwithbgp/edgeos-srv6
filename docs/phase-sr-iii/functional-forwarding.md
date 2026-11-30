# SR-III functional forwarding qualification

Status: **x86-64 reference evidence**. This is not MIPS, EdgeOS or connected
legacy/modern qualification.

## 1. Environments

| Environment | Kernel | Instrumentation | Evidence |
|---|---|---|---|
| KASAN | Linux 4.14.54 x86-64 | KASAN inline, DEBUG_LIST, DEBUG_OBJECTS, REFCOUNT_FULL, SLUB_DEBUG | `manifests/sr-iii/evidence/qemu-kasan-functional-2.log` |
| Debug | Linux 4.14.54 x86-64 | lockdep, PROVE_RCU, DEBUG_ATOMIC_SLEEP, DEBUG_LIST, DEBUG_OBJECTS, REFCOUNT_FULL, kmemleak, SLUB_DEBUG_ON, DEBUG_PAGEALLOC | `manifests/sr-iii/evidence/qemu-debug-functional-8.log` |

Both guests were run with QEMU 8.2.2/KVM, four vCPUs and 4096 MiB (`scripts/sr-iii/run-qemu.sh`). The kernel configs are committed as
`manifests/sr-iii/kernel-config-kasan.txt` and `kernel-config-debug.txt`.

## 2. Topology

```
src -- left(encap) -- r1(End/End.X/End.T) -- r2(End.DT6/End.DX6) -- right(service)
```

Each link is a veth pair. The packet observer (`test/sr-iii/tools/srv6sniff.c`) captures
before encapsulation, after encapsulation, at the intermediate endpoint, after
decapsulation and at the service interface. It parses outer/inner IPv6, SRH, UDP/TCP and
ICMPv6 fields and filters on a unique payload marker.

## 3. Result

KASAN run:

```
SRIII_functional_RESULT pass=70 fail=0 skip=2
SRIII_TEST_RC=0
```

Debug run:

```
SRIII_functional_RESULT pass=70 fail=0 skip=2
```

Covered:

- SRv6 `encap` mode with one and two segments.
- End, End.X, End.T, End.DX6, End.DT6 (table 100).
- Multi-segment path: `left -> r1 End -> r2 End.DT6 -> right`.
- Destination transitions: first SID at ingress, terminal SID at r1 egress; segments
  left 1 -> 0.
- SRH presence/absence at each capture point; decapsulated inner destination restored.
- UDP and TCP terminal delivery, including TCP return path.
- Outer traffic-class and hop-limit inheritance.
- Hop-limit expiry, missing service-table route, invalid local attributes and missing
  next hop.
- KASAN run produced no KASAN report; debug run produced no lockdep/refcount/object
  warning. The debug log contains the informational string `RCU callback
  double-/use-after-free debug enabled`, which is a boot banner, not a finding.

## 4. Skips and limitations

| Item | Status | Reason |
|---|---|---|
| Inline mode terminal delivery | SKIP | SRH is inserted and DA is the SID, but the service packet was not delivered in this fixture; not claimed. `encap` is the qualified mode. |
| Flow-label inheritance | SKIP | Sender rejected nonzero labels without an `IPV6_FLOWLABEL_MGR` reservation; not exercised. |
| PMTUD/ICMPv6 Packet Too Big | NOT TESTED | No MTU/PTB fixture in this phase. |
| Fragmentation, headroom/writable-skb stress | NOT TESTED | Partial checks only through normal kernel path. |
| End.DX2, End.B6, End.B6.Encaps, End.DX4, End.DT4/DT46 | NOT TESTED | Outside the qualified action set; not silently claimed. |
| HMAC | NOT APPLICABLE | `CONFIG_IPV6_SEG6_HMAC=n` in the vendor-equivalent config. |

## 5. Behavior matrix

| Behavior | Installation | Forwarding (x86-64) | Negative tests | Interop |
|---|---|---|---|---|
| SRv6 encap | PASS | PASS | PASS (missing route/nh) | NOT TESTED |
| End | PASS | PASS | PASS (hop-limit) | NOT TESTED |
| End.X | PASS | PASS | PASS (missing nh) | NOT TESTED |
| End.T | PASS | PASS | route/table path; no dedicated negative | NOT TESTED |
| End.DX6 | PASS | PASS | installation/missing-nh only | NOT TESTED |
| End.DT6 | PASS | PASS | missing table (empty table suite not run) | NOT TESTED |
| Multi-segment | PASS | PASS | PASS (route/nh) | NOT TESTED |
| Inline | PASS | NOT QUALIFIED | PARTIAL | NOT TESTED |

“PASS” above is limited to the x86-64 reference tests and the exact logs listed in
§1. It does not establish Malta, MT7621, EdgeOS or modern-peer behavior.
