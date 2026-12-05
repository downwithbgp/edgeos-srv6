# 0.2.0 experimental configuration examples

Status: **EXPERIMENTAL — DOCUMENTATION ADDRESSES ONLY.** Do not apply
these examples to a production router. The native layer is qualified
only within the H6-P3 scope; the FRR layer is separately experimental
and its global-table forwarding is not qualified.

## 1. Native static SRv6

The native hierarchy is documented in
[`../../phase-h6/configuration.md`](../../phase-h6/configuration.md).
A minimal fragment:

```text
service {
    srv6 {
        underlay vxlan900
        underlay-local 2001:db8:9000::3

        locator blue {
            prefix 2001:db8:9001:100::/64
        }
        remote-locator 2001:db8:9001:200::/64

        segment-list one {
            segment 2001:db8:9001:100::1
        }

        route 2001:db8:4000::/64 {
            segment-list one
            table 100
            device vxlan900
        }

        local-sid 2001:db8:9001:100::1 {
            behavior end-dt6
            table 100
            device h4a0
        }

        service-table 100 {
            route 2001:db8:4e01::/64 {
                device h4e1i
                via 2001:db8:4e01::2
            }
        }

        trust {
            source 2001:db8:ffff::1/128
        }

        rate-limit {
            pps 1000
            burst 100
        }
    }
}
```

Native CLI form:

```text
configure
set service srv6 underlay vxlan900
set service srv6 underlay-local 2001:db8:9000::3
set service srv6 locator blue prefix 2001:db8:9001:100::/64
set service srv6 segment-list one segment 2001:db8:9001:100::1
set service srv6 local-sid 2001:db8:9001:100::1 behavior end-dt6
set service srv6 local-sid 2001:db8:9001:100::1 table 100
set service srv6 local-sid 2001:db8:9001:100::1 device h4a0
set service srv6 service-table 100 route 2001:db8:4e01::/64 device h4e1i
set service srv6 service-table 100 route 2001:db8:4e01::/64 via 2001:db8:4e01::2
set service srv6 trust source 2001:db8:ffff::1/128
set service srv6 rate-limit pps 1000
set service srv6 rate-limit burst 100
commit
```

Semantics and checks:

- `underlay` is the transport ingress; at least one `trust source` is
  required when enabled. `trust interface` adds another allowed outer
  ingress.
- A local SID is a `/128` inside a configured locator. `end-x` requires
  `nh6` and `device`; `end-dt6` requires `table` and `device`.
- `route` uses a one- or two-segment list; only `proto 99` routes are
  owned.
- `service-table` routes define the service prefixes and interfaces for
  the boundary and inner policy.
- `rate-limit` is scoped to the outer SRv6 ingress; it is not a global
  qdisc.
- `set service srv6 disabled` withdraws owned state and is the safe off
  switch. It is a bare flag, not a value.

Read-only verification:

```text
show srv6 status
show srv6 routes
show srv6 sids
show srv6 firewall
show srv6 module
show srv6 config
vyatta-srv6 status --json
vyatta-srv6 module --json
```

The commit expression runs `validate-working` without mutation; the
`end:` action runs `reconcile-working`. A failed apply rolls the owned
state back; residue or an interrupted journal refuses a new apply.

## 2. Optional FRR integration (experimental)

This layer is not needed for native static SIDs. The example below is the
narrow global-table path exercised off-device and partially on the ER-X;
it is **not** a qualified forwarding configuration.

```text
hostname h7
segment-routing
 srv6
  locators
   locator LOC
    prefix 2001:db8:9001:a00::/64
   exit
  exit
 exit
exit

router bgp 65001
 bgp router-id 192.0.2.1
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 no bgp network import-check
 neighbor 2001:db8:9001:ff::2 remote-as 65002
 neighbor 2001:db8:9001:ff::2 disable-connected-check
 segment-routing srv6
  locator LOC
 exit
 address-family ipv6 unicast
  neighbor 2001:db8:9001:ff::2 activate
  neighbor 2001:db8:9001:ff::2 encapsulation-srv6
  sid export auto
  network 2001:db8:c100::/64
 exit-address-family
!
```

Operational requirements:

1. Use the shared FRR 10.7.1 runtime and a dedicated pathspace; do not
   bind the vendor port 179 or share `/etc/frr`.
2. Install the owned boundary/limiter **before** the service route is
   advertised. The boundary controller must refresh to accept the
   dynamically allocated SID without weakening fail-closed withdrawal.
3. Use explicit BGP import/export prefix filters for the authorized
   service prefixes. Do not rely on a SID-export route-map; the
   off-device build suppressed advertisements with that form.
4. Keep the locator in the underlay and the service prefix in the
   global table (or the VRF where the modern-gateway lab uses one).
   Locator reachability and service reachability are separate.
5. The global-table service is one namespace. It is not VPNv6 and does
   not provide tenant isolation.
6. The `no bgp network import-check` form above is the H7-P
   locally-authored/connected shape. For a BGP-learned prefix that must
   be withdrawn with the sender, H8 keeps import-check enabled (see the
   H8 design); this example is not the H8 export mechanism.

Known physical result: dynamic SID allocation, advertisement and
containment passed; the peer did not install the dynamic encapsulation
because its next hop was inaccessible, and UDP/TCP delivery and restart
recovery failed. Do not deploy this example as a service.

## 3. Modern Linux gateway reference (off-device only)

The modern two-PE RFC 9252 reference uses Linux VRFs and a VRF-capable
kernel. It is not available on the ER-X's frozen 4.14.54-UBNT kernel.
See [`../../phase-h7/modern-rfc9252.md`](../../phase-h7/modern-rfc9252.md)
and `scripts/h7/modern_vpn.py`. Do not copy the VRF model onto the ER-X.

## 4. Validation and safety

- Validate the native working configuration before commit:
  `vyatta-srv6 validate-working`.
- Inspect `status --json` before and after every change.
- Withdraw forwarding before the boundary, and the boundary before the
  module.
- Never save an experimental configuration to startup while reboot
  persistence is unqualified.
- Never apply these examples while an external recovery transaction is
  active.
