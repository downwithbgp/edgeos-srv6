# H3 design — isolated physical forwarding qualification

Status: **PREPARED — OFF-DEVICE ONLY.** Physical execution is not authorized and has not
been performed.

## 1. Scope, authorization model and rehearsal delta

H3 is a single physical experiment: one qualified insertion of the exact candidate, one
harness run through checkpoints H3-A to H3-E, and one normal removal. Off-device work in
this phase produces and rehearses the harness, the compatibility record, the runbook and
the machine-readable manifests. The physical run is a separate owner decision.

The harness is the same command sequence on Malta and on the ER-X. The differences are the
`ip` binary path, the directory holding the statically linked test tools and the module
build. The vendor candidate cannot load on the Malta kernel because its vermagic is
`4.14.54-UBNT`, not `4.14.54`; the Malta rehearsal uses the SR-IV-B Malta reference build
`5f9348401174c9fddbb7b29d7accaa08573690dc2770e1a5582fa581b045b486`, while the physical run
uses the exact vendor candidate `25488f45…`.

The existing qualified SR-III-C Malta forwarding harness used host-side namespaces and
tap/bridge links into a Malta guest. H3 deliberately changes that execution model: all four
namespaces, veth pairs, SID state and captures live inside the target kernel. That delta —
`ip netns` and `veth` on EdgeOS, per-device `seg6_enabled`, `/var/run/netns` and the
MIPS-static capture tool — is exactly what the Malta rehearsal must prove. The rehearsal
does not inherit the host-side harness's PASS.

## 2. Topology

Four disposable network namespaces, connected only by dedicated veth pairs:

```
h3src (source + SRv6 ingress)
  h3s0 2001:db8:10::1/64
    |
    | veth pair
    |
h3mid (intermediate segment endpoint)
  h3m0 2001:db8:10::2/64
  h3m1 2001:db8:11::1/64
    |
    | veth pair
    |
h3term (terminal service endpoint)
  h3t0 2001:db8:11::2/64
  h3t1 2001:db8:13::1/64
  h3a0/h3a1  (local veth SID route anchor; no addresses; admin up)
    |
    | veth pair
    |
h3dst (destination workload)
  h3d0 2001:db8:13::2/64
       2001:db8:100::1/64  (service address)
```

All prefixes are documentation-only (`2001:db8::/32`). No production prefix, interface,
bridge, switch port, VLAN, VXLAN device, namespace or routing table is referenced.

The SID route anchor is the locally qualified veth anchor, not loopback and not `dummy`.
SR-IV-B B2 qualified veth with real End.DT6 forwarding; loopback is disqualified by the
4.14 route promotion; `dummy.ko` is present in the stock rootfs but is not loaded and is
not used by H3. The anchor pair is brought administratively up before the End.DT6 route is
installed; SR-IV-B B2 showed that admin-down removes the SID route.

## 3. Namespace roles and local state

| Namespace | Role | Forwarding | SRv6 state |
|---|---|---|---|
| `h3src` | Source and SRv6 ingress | no | tunnel source set to `2001:db8:10::1`; encap route |
| `h3mid` | Intermediate segment endpoint | yes | End and End.X SID routes |
| `h3term` | Terminal service endpoint | yes | End.DT6 SID routes and service tables |
| `h3dst` | Destination workload | no | service address and static return route |

IPv6 forwarding and `seg6_enabled` are written only under
`/proc/sys/net/ipv6/conf/...` inside these namespaces. The `seg6_enabled` sysctl is
per-device on 4.14, so the harness writes `1` to `all`, `default` and every device-specific
`seg6_enabled` file in `h3src`, `h3mid` and `h3term`. The initial namespace is never
configured for forwarding, SRv6 or tunnel source by the harness.

### 3.1 Fail-closed namespace guard

`ip -n` and `ip netns exec` are the only mutating forms used after setup. Every mutating
call goes through a wrapper that first resolves the target namespace to the unique
interface that can only exist there:

| Namespace | Guard interface |
|---|---|
| `h3src` | `h3s0` |
| `h3mid` | `h3m0` |
| `h3term` | `h3t0` |
| `h3dst` | `h3d0` |

The guard runs `ip -n NS link show GUARD_IFACE` and treats any failure as an abort. An
unknown namespace name is rejected. Initial-namespace mutations (namespace creation, veth
creation and moving the peer into a namespace) are guarded by comparing
`readlink /proc/self/ns/net` with the initial-namespace handle captured at harness start.
A guard failure stops all further mutation; it is an isolation-boundary violation. The
harness records the failed guard and the exact command.

## 4. SID, table and route plan

| Object | Value | Location | Purpose |
|---|---|---|---|
| `SID_END` | `2001:db8:ffff::1/128` | `h3mid` | End action; main-table next hop to the terminal SID |
| `SID_ENDX` | `2001:db8:ffff::2/128` | `h3mid` | End.X action with explicit `nh6 2001:db8:11::2` |
| `SID_DT6` | `2001:db8:ffff::10/128` | `h3term` | End.DT6 table 100, `dev h3a0` |
| `SID_400` | `2001:db8:ffff::40/128` | `h3term` | End.DT6 table 400 (empty) |
| `SID_401` | `2001:db8:ffff::41/128` | `h3term` | End.DT6 table 401 (positive service route) |
| `SID_402` | `2001:db8:ffff::42/128` | `h3term` | End.DT6 table 402 (unreachable service route) |
| service | `2001:db8:100::1/128` | `h3dst`, `h3term` | actual UDP/TCP delivery target |
| table 100 | `2001:db8:100::1/128 dev h3t1` | `h3term` | single-segment service path |
| table 400 | empty | `h3term` | no main-table fallback |
| table 401 | `2001:db8:100::1/128 dev h3t1` and covering `2001:db8:100::/64 unreachable` | `h3term` | positive isolation case; the covering route prevents fall-through after the `/128` withdrawal |
| table 402 | `unreachable 2001:db8:100::1/128` and covering `2001:db8:100::/64 unreachable` | `h3term` | negative isolation case |

Ordinary and return routes are installed before SRv6 state, so H3-A can prove baseline
forwarding and the later error/TCP paths have a return path:

| Namespace | Route | Purpose |
|---|---|---|
| `h3src` | `2001:db8:100::/64 via 2001:db8:10::2` | H3-A ordinary service path |
| `h3mid` | `2001:db8:100::/64 via 2001:db8:11::2` | H3-A ordinary service path |
| `h3term` | `2001:db8:100::/64 via 2001:db8:13::2` | H3-A ordinary path and main-table decoy |
| `h3dst` | `2001:db8:10::/64 via 2001:db8:13::1` | TCP and ICMPv6 return path |
| `h3term` | `2001:db8:10::/64 via 2001:db8:11::1` | TCP and ICMPv6 return path |
| `h3mid` | `2001:db8:10::/64 via 2001:db8:10::1` | TCP and ICMPv6 return path |

First-hop routes to every SID are installed in `h3src` (`via 2001:db8:10::2`) and, for the
terminal SIDs, in `h3mid` (`via 2001:db8:11::2`). The `h3term` main table also carries the
ordinary service route `/64`; it is the decoy that makes the empty-table assertion
meaningful. The independent tables therefore contain overlapping prefixes: a main-table
`/64` and table-401/402 `/128` service entries. The positive and negative cases prove that
End.DT6 uses the selected table, not the main table.

`h3mid` must have an exact `/128` route to the terminal SID for the End case and no
covering prefix during the End.X case. The End.X case removes the exact `/128`, asserts the
absence of any covering route for that SID, and restores the exact route after the case.
No other route in `h3mid` may cover the terminal SID.

## 5. Checkpoint design

### P0 — pre-insertion gate (outside the harness)

Before any module insertion: exact firmware/kernel/candidate identity; module absent; no
seg6/seg6local routes; module inventory, refcount and taint baseline; production invariants
captured and hashed; recovery package verified; owner, observer, maintenance window and no
concurrent experiments confirmed; no conflicting `h3*` namespaces or interfaces. Stop on
any failure.

### P1 — post-insertion gate (outside the harness)

After one normal insertion: module identity and refcount 0; taint recorded independently;
no seg6 routes; forwarding and `seg6_enabled` unchanged; configuration, RPDB, firewall,
links, addresses, BGP and VXLAN invariants unchanged; veth already loaded and unchanged.
Only then start the harness.

### H3-A — baseline namespace forwarding

Create the topology and ordinary routes. Verify adjacent IPv6 reachability, neighbor
discovery entries and ordinary source-to-service delivery. Capture initial-namespace link,
address, route and rule state. Assert that no `h3*` interface or H3 prefix appears in the
initial namespace. The harness calls the optional `H3_CHECKPOINT_HOOK` after the
checkpoint; the physical wrapper uses it to capture and compare the production invariants.

### H3-B — single-segment forwarding

Install `SID_DT6` and table 100. Install the source encap route for `segs SID_DT6`. Send
one marked UDP datagram. Capture five points:

1. `h3src/h3s0` — ingress encapsulation point. The source and SRv6 ingress share one
   namespace, so the first on-wire capture is already the outer packet with the SRH. The
   SRH inner header and the later decapsulated capture prove the exact inner addresses;
2. `h3mid/h3m0` — outer packet and SRH (`dst=SID_DT6`, `sl=0`, inner source/destination);
3. `h3term/h3t0` — outer packet and SRH at the terminal;
4. `h3term/h3t1` — decapsulated packet (`dst=service`, no SRH);
5. `h3dst/h3d0` — actual application delivery.

Assert the receiver's `RECEIVED` line, the inner source and destination addresses, the SRH
presence and the installed SID route type. Route installation alone is not a PASS.

### H3-C — multi-segment forwarding

Install `SID_END` and `SID_ENDX` on `h3mid`. Two cases:

- `segs SID_END,SID_DT6`: capture `dst=SID_END`, `sl=1`, then `dst=SID_DT6`, `sl=0`;
  terminal decapsulation and UDP delivery.
- `segs SID_ENDX,SID_DT6` with the `h3mid` exact `/128` route to `SID_DT6` removed and no
  covering prefix present: only the End.X `nh6` path can deliver; capture the same DA/SL
  transition and UDP delivery.
- A TCP client/server exchange through the multi-segment path proves bidirectional
  delivery.

After the End.X case, restore the exact `/128` route and assert it before continuing. The
End.X case restores the route; H3-E restores the service-link MTU to 1500. A failed restore
is a checkpoint failure.

No compressed-SID, uSID, HMAC or unsupported flavour is exercised.

### H3-D — service isolation and recovery

Reuse the corrected SR-III-C ordering and source-pinning assertions:

- table 400 empty, main-table `/64` decoy present: no delivery;
- table 401 positive `/128`: delivery;
- table 402 `unreachable` `/128`: no delivery;
- table 401 `/128` route withdrawal: no delivery because the covering `/64` is
  `unreachable`; reinstall: delivery;
- source-dependent route in table 401 (`from 2001:db8:10::3`): `::3` delivers, `::1` does
  not, with both sources proven by the SRH inner header; the alternate address is removed
  after the case so later checkpoints use the deterministic primary source;
- before the withdrawal test, explicitly reset the source encap route to the terminal SID
  under test and verify the selected SID; this is the SR-III-B G6 defect that must not
  recur.

Every discriminating case records the selected first SID, the terminal SID and the inner
source address from the packet capture. The table-401/402 `/128` routes, their covering `/64` routes and the main-table `/64`
form the overlapping-prefix cross-table case.

### H3-E — MTU and error handling

- Send a 1,300-byte UDP payload through the single-segment path; capture the outer
  `plen=1372` (24-byte one-segment SRH + 40-byte inner IPv6 + 1,308-byte inner IPv6
  payload) and prove delivery. This is the encapsulation-overhead record. A two-segment
  SRH would be 40 bytes and `plen=1388`; that value is not used for the single-segment
  overhead assertion.
- Set `h3term/h3t1` MTU to 1280; send a 1,300-byte UDP datagram with a 1,400-byte socket
  MTU and PMTUD enabled. Capture the ICMPv6 Packet Too Big on `h3src/h3s0` and prove no
  delivery. Restore the MTU.
- Send to the table-402 unreachable destination; capture the ICMPv6 unreachable and prove
  no delivery.
- Use a bounded number of packets; no throughput, packet-rate or benchmarking runs.

## 6. EdgeOS compatibility

The exact EdgeOS 3.0.1 rootfs was extracted, its `ip` binary inspected, and the full H3
harness rehearsed in the Malta guest with that binary. The primary veth grammar was
accepted (`H3_VETH_GRAMMAR=primary`); the grammar fallback remains available but was not
used. Physical execution remains pending:

| Item | Record |
|---|---|
| iproute2 | `ss171113` (iproute2-171113) |
| `ip netns` | present and exercised |
| `ip link ... type veth peer name ...` | **accepted by the EdgeOS binary in the full rehearsal**; the grammar fallback remains available |
| `encap seg6 mode encap segs` | present and exercised |
| `encap seg6local action End/End.X/End.DT6` | present; action names in the binary |
| `ip sr tunsrc set/show` | present and exercised |
| `ip -6 route show table N`, `route get`, `from` | present |
| veth dependency | `CONFIG_VETH=m`; stock `veth.ko` present and loaded at the SR-IV baseline |
| dummy dependency | `CONFIG_DUMMY=m`; `dummy.ko` present but **not loaded** and not used |
| other modules | none introduced; the harness never calls `insmod`/`modprobe` |

The harness fails its preflight if `/sys/module/veth` is absent. It does not autoload veth.
If veth is not already loaded, H3 is **BLOCKED**; loading the stock `veth.ko` is a
separately authorized owner action, not a silent fallback. The physical runbook records
the pre-existing veth module in the baseline and does not unload it during teardown.

The primary veth grammar is `ip link add A type veth peer name B`. If the actual EdgeOS
binary rejects it, the harness retries the SR-IV-B grammars (`name A type veth peer name
B`, `A type veth peer B`, and kernel-auto-named `veth0/veth1` followed by rename) and
records which grammar was used. The fallback changes only the userspace grammar, not the
topology or the kernel objects.

The test tools are the committed SR-III sources (`test/sr-iii/tools/udp6.c`, `tcp6.c`,
`srv6sniff.c`) built statically for MIPS32r2 little-endian with the pinned
`lochnair/debian-crossenv:mipsel` image. The build is reproducible and produces the
manifest-recorded hashes. They are staged in RAM-backed `/tmp` on the router; no package is
installed and no binary is published.

## 7. Resource bounds and abort policy

The physical run uses the H2 thresholds: `MemAvailable` ≥ 96 MB, rootfs free ≥ 100 MB,
`/tmp` free ≥ 64 MB and load average < 6. Maximum harness duration is 900 seconds; the
bounded test stream is 13 UDP datagrams and one TCP exchange. A two-second settle follows
capture/receiver startup, captures use a six-second window and up to two matching frames
for the ICMPv6 error cases, positive receive windows are eight seconds, negative receive
windows are four seconds, individual `ip` commands are bounded to ten seconds and the
module-reference drain is bounded to thirty seconds.

The harness checks resources, kernel diagnostics and module reference state before each
checkpoint, and checks the 900-second deadline at each checkpoint boundary and before each
capture/receiver start. It calls `H3_CHECKPOINT_HOOK` after each checkpoint; the physical
wrapper uses the hook for the production invariant capture and observer record. A failed
checkpoint aborts, preserves the log directory and does not retry.

Two abort modes are distinguished:

- **Harness/checkpoint failure** without a kernel anomaly: stop, record, delete the four
  experimental namespaces and veth objects, preserve logs, do not remove the module.
- **Kernel anomaly or isolation-boundary violation** (BUG, Oops, WARNING, refcount,
  use-after-free, lockdep, or a namespace guard failure): stop, preserve the namespaces,
  interfaces and module state, do not delete namespaces and do not `rmmod`. Namespace
  deletion exercises the module's netns-exit path; recovery is coordinated with the owner.
  The harness prints the preserve-mode instructions and exits non-zero.

The physical run additionally requires the independent production observer and continuous
kernel-log collection to Jayne; those are owner/operator actions, not harness assertions.

## 8. Teardown

In the normal path, delete the four namespaces, which removes the veth pairs, the SID
routes and the service tables. Wait up to 30 seconds for the module reference count to
drain to zero. Verify the namespaces, `h3*` interfaces, `/var/run/netns/h3*` entries and
initial-namespace state are unchanged (ignoring route-lifetime timers). The harness does
not remove the module; it prints `H3_TEARDOWN_READY_FOR_RMMOD refs=0`.

The runbook performs one normal `rmmod` and verifies absence by `/proc/modules` and
`/sys/module/srv6_core`, not by the `rmmod` exit status. This repository recorded BusyBox
`rmmod` returning 0 while the module remained loaded; the presence check is authoritative.
If references remain, the run stops and the owner coordinates recovery. No forced removal
is permitted.

In preserve mode, the run stops before namespace deletion and the owner follows the
recovery procedure. Private logs are copied to Jayne before any cleanup.

## 9. Evidence plan

Publication-safe evidence:

- this specification and the rehearsal record;
- the exact harness, Malta runner and tool-build recipe;
- the candidate identity and tool hashes;
- the sanitized Malta rehearsal log with per-checkpoint results, the abort drill and packet
  decode lines;
- the preflight/runbook templates and the per-checkpoint manifest.

Private, outside Git: the production baseline snapshot, full kernel log, observer record,
resource trace and unredacted command output. The published manifest contains only
documentation prefixes, hashes and statuses. Physical kernel-log excerpts are not
committed verbatim; only counts, rule names, timestamps normalised to relative offsets and
documentation-prefix packet decode lines are published.
