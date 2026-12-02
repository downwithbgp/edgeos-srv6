#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
#
# Generate the native EdgeOS configuration and operational templates for H6.
# The generated files are committed; this script keeps the hierarchy
# reviewable and consistent. It is not run at package installation time.

set -eu
HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
ROOT=${1:-$(CDPATH='' cd -- "$HERE/../.." && pwd)}
TPL=$ROOT/templates

write()
{
    path=$1
    mkdir -p "$(dirname "$path")"
    cat >"$path"
}

# --- configuration hierarchy ------------------------------------------------

write "$TPL/service/srv6/node.def" <<'EOF'
priority: 500
help: SRv6 extension
end: /opt/vyatta/sbin/vyatta-srv6 reconcile-working
commit:expression: exec "/opt/vyatta/sbin/vyatta-srv6 validate-working >/dev/null"
EOF

write "$TPL/service/srv6/disabled/node.def" <<'EOF'
type: txt
help: Disable the SRv6 extension (clean withdrawal)
val_help: <true|false>; Disable state
syntax:expression: pattern $VAR(@) "^(true|false)$" ; "disabled must be true or false"
EOF

write "$TPL/service/srv6/underlay/node.def" <<'EOF'
type: txt
help: SRv6 transport ingress interface
val_help: <interface>; Existing interface
syntax:expression: pattern $VAR(@) "^[A-Za-z0-9][A-Za-z0-9_.:-]{0,31}$" ; "invalid interface name"
EOF

write "$TPL/service/srv6/underlay-local/node.def" <<'EOF'
type: ipv6addr
help: Local underlay address used by the boundary RETURN
val_help: <ipv6-address>; Local address
EOF

write "$TPL/service/srv6/locator/node.tag/node.def" <<'EOF'
tag:
priority: 500
type: txt
help: Locator name
val_help: <name>; Locator name
syntax:expression: pattern $VAR(@) "^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$" ; "invalid locator name"
EOF

write "$TPL/service/srv6/locator/node.tag/prefix/node.def" <<'EOF'
type: ipv6net
help: Locator prefix
val_help: <ipv6-prefix>; Locator prefix
EOF

write "$TPL/service/srv6/remote-locator/node.def" <<'EOF'
type: ipv6net
multi: true
help: Remote locator prefix
val_help: <ipv6-prefix>; Remote locator
EOF

write "$TPL/service/srv6/tunnel-source/node.def" <<'EOF'
type: ipv6addr
help: Optional router-global SRv6 tunnel source
val_help: <ipv6-address>; Tunnel source
EOF

write "$TPL/service/srv6/segment-list/node.tag/node.def" <<'EOF'
tag:
priority: 500
type: txt
help: Segment-list name
val_help: <name>; Segment-list name
syntax:expression: pattern $VAR(@) "^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$" ; "invalid segment-list name"
EOF

write "$TPL/service/srv6/segment-list/node.tag/segment/node.def" <<'EOF'
type: ipv6addr
multi: true
help: Ordered segment SID
val_help: <ipv6-address>; Segment SID
EOF

write "$TPL/service/srv6/route/node.tag/node.def" <<'EOF'
tag:
priority: 500
type: ipv6net
help: Encapsulation route prefix
val_help: <ipv6-prefix>; Destination prefix
EOF

write "$TPL/service/srv6/route/node.tag/segment-list/node.def" <<'EOF'
type: txt
help: Named segment list
val_help: <name>; Segment-list name
EOF

write "$TPL/service/srv6/route/node.tag/table/node.def" <<'EOF'
type: u32
help: Optional routing table
val_help: <1-252>; Table id
EOF

write "$TPL/service/srv6/route/node.tag/device/node.def" <<'EOF'
type: txt
help: Optional output interface
val_help: <interface>; Existing interface
syntax:expression: pattern $VAR(@) "^[A-Za-z0-9][A-Za-z0-9_.:-]{0,31}$" ; "invalid interface name"
EOF

write "$TPL/service/srv6/local-sid/node.tag/node.def" <<'EOF'
tag:
priority: 500
type: ipv6addr
help: Local SID
val_help: <ipv6-address>; Local SID
EOF

write "$TPL/service/srv6/local-sid/node.tag/behavior/node.def" <<'EOF'
type: txt
help: SID behavior
val_help: <end|end-x|end-dt6>; Behavior
syntax:expression: pattern $VAR(@) "^(end|end-x|end-dt6)$" ; "unsupported behavior"
EOF

write "$TPL/service/srv6/local-sid/node.tag/table/node.def" <<'EOF'
type: u32
help: End.DT6 service table
val_help: <1-252>; Table id
EOF

write "$TPL/service/srv6/local-sid/node.tag/nh6/node.def" <<'EOF'
type: ipv6addr
help: End.X next hop
val_help: <ipv6-address>; Next hop
EOF

write "$TPL/service/srv6/local-sid/node.tag/device/node.def" <<'EOF'
type: txt
help: End.X next-hop or End.DT6 anchor device
val_help: <interface>; Existing interface
syntax:expression: pattern $VAR(@) "^[A-Za-z0-9][A-Za-z0-9_.:-]{0,31}$" ; "invalid interface name"
EOF

write "$TPL/service/srv6/service-table/node.tag/node.def" <<'EOF'
tag:
priority: 500
type: u32
help: Service routing table
val_help: <1-252>; Table id
EOF

write "$TPL/service/srv6/service-table/node.tag/route/node.tag/node.def" <<'EOF'
tag:
priority: 500
type: ipv6net
help: Service route prefix
val_help: <ipv6-prefix>; Service prefix
EOF

write "$TPL/service/srv6/service-table/node.tag/route/node.tag/device/node.def" <<'EOF'
type: txt
help: Service interface
val_help: <interface>; Existing interface
syntax:expression: pattern $VAR(@) "^[A-Za-z0-9][A-Za-z0-9_.:-]{0,31}$" ; "invalid interface name"
EOF

write "$TPL/service/srv6/service-table/node.tag/route/node.tag/via/node.def" <<'EOF'
type: ipv6addr
help: Optional service next hop
val_help: <ipv6-address>; Next hop
EOF

write "$TPL/service/srv6/trust/interface/node.tag/node.def" <<'EOF'
tag:
priority: 500
type: txt
help: Additional trusted outer ingress interface
val_help: <interface>; Existing interface
syntax:expression: pattern $VAR(@) "^[A-Za-z0-9][A-Za-z0-9_.:-]{0,31}$" ; "invalid interface name"
EOF

write "$TPL/service/srv6/trust/source/node.def" <<'EOF'
type: ipv6net
multi: true
help: Trusted underlay peer source prefix
val_help: <ipv6-prefix>; Peer source
EOF

write "$TPL/service/srv6/rate-limit/pps/node.def" <<'EOF'
type: u32
help: Optional scoped packet rate limit
val_help: <1-1000000>; Packets per second
EOF

write "$TPL/service/srv6/rate-limit/burst/node.def" <<'EOF'
type: u32
help: Optional rate-limit burst
val_help: <1-100000>; Burst packets
EOF

# --- operational templates --------------------------------------------------

write "$TPL/op/show/srv6/node.def" <<'EOF'
help: Show the native SRv6 extension state
EOF

for cmd in status routes sids segment-lists firewall module config; do
    write "$TPL/op/show/srv6/$cmd/node.def" <<EOF
run: /opt/vyatta/sbin/vyatta-srv6 status --json
help: Show SRv6 $cmd state
EOF
done
