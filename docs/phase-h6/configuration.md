# H6 native configuration

## Hierarchy

```text
service {
    srv6 {
        disabled
        underlay <interface>
        underlay-local <ipv6-address>         # optional; derived if absent
        locator <name> { prefix <ipv6-prefix>; }
        remote-locator <ipv6-prefix>          # optional, multi
        tunnel-source <ipv6-address>          # optional, evidence-driven
        segment-list <name> { segment <ipv6-address>; }
        route <ipv6-prefix> {
            segment-list <name>
            table <1..252>
            device <interface>
        }
        local-sid <ipv6-address> {
            behavior end|end-x|end-dt6
            table <1..252>
            nh6 <ipv6-address>
            device <interface>
        }
        service-table <1..252> {
            route <ipv6-prefix> {
                device <interface>
                via <ipv6-address>
            }
        }
        trust {
            interface <name>
            source <ipv6-prefix>
        }
        rate-limit {
            pps <n>
            burst <n>
        }
    }
}
```

## Semantics

- `underlay` is the transport ingress. At least one `trust source` is
  required when enabled; `trust interface` adds another allowed outer ingress.
- A local SID is a `/128` in a configured locator. `end-x` requires `nh6` and
  an explicit `device`; `end-dt6` requires `table` and an explicit `device`
  (the qualified End.DT6 anchor).
- `route` encapsulates matching traffic through the named segment list, which
  has one or two `/128` segments in the qualified profile.
- `service-table` routes provide the service prefixes and interfaces used by
  the boundary and inner policy. Only `proto 99` routes are owned.
- `tunnel-source` is optional. H4-R2 reference-build evidence shows `::` can
  work; the physical ER-X must confirm it. If configured, it is a
  router-global SRv6 setting and conflicts with another owner are refused.
- `disabled` is a bare native flag (`set service srv6 disabled`), not a
  value. It skips configuration validation and withdraws owned state. It is
  the safe off switch.
- The optional rate limit is scoped to the H6 outer SRv6 ingress; it does not
  modify a global qdisc or sysctl.

## Example

[`../../examples/h6/config.boot.fragment`](../../examples/h6/config.boot.fragment)
shows a complete documented-address configuration. The JSON fixtures
[`valid-basic.json`](../../examples/h6/valid-basic.json) and
[`invalid-missing-trust.json`](../../examples/h6/invalid-missing-trust.json)
exercise the off-device model.

## Validation

`validate-working` rejects malformed prefixes/addresses, table IDs outside
1..252, SIDs outside a locator, duplicate SIDs/locators, unsupported
behaviors, empty or over-two segment lists, missing End.X/End.DT6 fields,
missing service tables, route conflicts, empty trust sets and hostile
interface characters. Domain names, VRF, compressed SID and End.DT46 are
rejected rather than ignored.

The command runs in the EdgeOS `commit:expression` before the apply hook. It
never mutates kernel state.
