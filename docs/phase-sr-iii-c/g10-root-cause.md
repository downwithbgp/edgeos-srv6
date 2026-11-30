# SR-III-C G10 root cause and MIPS forwarding

## Verdict

The `4294967168` value is **not an rtnetlink error and not a MIPS-specific ABI
fault**. It is the IPv6 route's stored `dst.error`, printed by iproute2 from
`RTA_CACHEINFO.rta_error`:

```
4294967168 = 0xffffff80 = -128 = -ENETUNREACH   (MIPS errno 128)
```

The kernel accepted the `RTM_NEWROUTE` request, then **promoted the route to a
reject route** because the test used `dev lo` for a non-loopback destination.
The 4.14 `ip6_route_info_create()` path contains:

```c
/* We cannot add true routes via loopback here, ... promote them to reject */
if ((cfg->fc_flags & RTF_REJECT) ||
    (dev && (dev->flags & IFF_LOOPBACK) &&
     !(addr_type & IPV6_ADDR_LOOPBACK) &&
     !(cfg->fc_flags & RTF_LOCAL))) {
        rt->rt6i_flags = RTF_REJECT|RTF_NONEXTHOP;
        ...
        rt->dst.error = ... -ENETUNREACH;
}
```

`rt6_fill_node()` reports `RTN_UNREACHABLE` and iproute2 prints the cached
error. The same command with a non-loopback `dev eth0` stores `RTN_UNICAST`
with `rta_error=0`, and the End.DT6 route works.

## Raw evidence

`test/sr-iii/tools/rtnlprobe.c` sends the exact `RTM_NEWROUTE` (table 100,
End.DT6, OIF supplied) and dumps the stored route:

| Environment | OIF | NLMSG_ERROR | rtm_type | rta_error |
|---|---|---|---|---|
| Malta 4.14.54 MIPS | `lo` | `0` | `7` (UNREACHABLE) | `4294967168` (-128) |
| Malta 4.14.54 MIPS | `eth0` | `0` | `1` (UNICAST) | `0` |
| x86-64 4.14.54 | `lo` | `0` | `7` (UNREACHABLE) | `4294967195` (-101) |
| x86-64 4.14.54 | `v0` | `0` | `1` (UNICAST) | `0` |
| x86-64 6.8.0 native | `lo` | `0` | `1` (UNICAST) | `0` |

The x86-64 4.14 value is `-101`, the x86 `ENETUNREACH`; MIPS uses 128. This
demonstrates that the number is the architecture's errno value stored in
`dst.error`, not an alignment, byte-order or netlink-attribute defect. The
modern kernel no longer applies the loopback promotion, so `dev lo` happens to
work on 6.8; that is a kernel-version difference, not a module capability.

## Actual MIPS forwarding

`scripts/sr-iii/run-malta-forwarding.py` connects a Malta guest running the
standalone module to modern 6.8 host namespaces over two private tap/bridge
links. The Malta SID routes use non-loopback devices. Result:

```
SRIIIC_MALTA_FORWARDING_RESULT pass=11 fail=0
```

Covered: modern encap -> MIPS End.DT6 (UDP and TCP), MIPS encap -> modern
End.DT6 (UDP and TCP), End.X multi-segment delivery, table-100 withdrawal and
recovery, main-table isolation, ICMPv6 destination-unreachable, ICMPv6
packet-too-big with MTU 1280, active-SID unload refusal, and clean teardown.

Packet captures show the outer SRH (DA/SID and inner packet) on the legacy
ingress and the decapsulated inner packet on the modern side.

## Harness findings

- This BusyBox `rmmod` returns 0 even when the module is busy
  (`Resource temporarily unavailable`) while the module remains listed with a nonzero refcount (the full-run log shows 3; the teardown test checks presence, not the numeric value). The teardown test therefore checks the module list and
  refcount, not the exit status. The kernel refusal itself is correct.
- The static iproute2 build in the Malta initramfs lacks the veth link kind,
  so the guest-side reverse-direction sender uses the root namespace and a
  route-level encapsulation instead of a veth/namespace. This is a userspace
  limitation, not a kernel or module limitation.
- The generic Malta kernel is not MT7621 hardware and carries no KASAN. The
  run recorded no alignment exception, Oops, warning, KASAN report or refcount
  finding; MT7621 qualification remains separate.
