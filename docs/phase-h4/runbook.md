# H4 physical runbook

Status: **EXECUTED — H4 FAIL AT H4-A; B–G PASS; TEARDOWN AND PRODUCTION INVARIANTS PASS.**
The committed procedure was executed under the owner authorization; see
[`results.md`](results.md). The H4-A underlay check's `ping6 -W` form was rejected by the
EdgeOS userland; the failure and the memory-floor breach are recorded there.

## 1. Authorization gate (blocking)

The owner must confirm all of the following in writing; the consolidated request is
[`authorization-package.md`](authorization-package.md):

- [ ] Maintenance window and owner presence.
- [ ] Independent production observer.
- [ ] SR-IV-B portable recovery package verified; independent wired recovery access.
- [ ] No concurrent VXLAN, SADR, FRR or other qualification work.
- [ ] Temporary use of the existing isolated lab VXLAN, **or** the temporary-new-VXLAN
      fallback; no existing VXLAN/SADR configuration change.
- [ ] The overlay is a single-peer trusted segment; no other host can inject VNI 900.
- [ ] The exact temporary ER-X `H4_BOUNDARY`/`H4_INNER` rules in the production firewall
      tables.
- [ ] `seg6_enabled` stays disabled: the matrix shows all/ingress 0/0 passes every path
      and the run pins `H4_ALL_SEG6=0 H4_UL_SEG6=0`, writing 0 and restoring the recorded
      value at teardown. IPv6 forwarding (`all` and the overlay) is required and is
      separately authorized.
- [ ] The temporary Jayne macvlan attach on `vxlan900c` and its move into `h4j0`. **No**
      initial-namespace forwarding, `accept_ra`, default-route or `H4_HOSTFWD` change is
      required; the attach raises the parent `promiscuity` to 1 while present and the flag
      returns to 0 when it is deleted.
- [ ] Active SRv6 service with the unwaived stock-core validator residual; no security
      waiver is granted.
- [ ] Maximum duration, packet limits and abort authority.

If any item is refused, stop. The selected transport cannot be safely used without the
ER-X and Jayne production-firewall approvals.

## 2. Staging and identity

- Candidate: SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`,
  19,452 bytes, vermagic `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`.
- Stage `/tmp/h4` on the ER-X with the candidate, `test/h4/h4-legacy.sh`, the static MIPS
  tools and the EdgeOS-compatible `ip`/`ip6tables`.
- Stage the Jayne side from `scripts/h4/run-rehearsal.py` for the namespace-confined
  `h4j0`/service state and the temporary macvlan attach described in
  `security-boundary.md` §4. The physical run needs no initial-namespace forwarding change
  and no `H4_HOSTFWD` chain; the off-device harness exercises the same attach in a
  disposable stand-in of the initial namespace.
- Verify every staged hash; abort on mismatch.
- The harness is the same reviewed script used in the rehearsal. Do not edit it on the
  target.

## 3. P0 — read-only baseline

Record: firmware, kernel, candidate identity, module absent, taint bitmask, memory/rootfs/
tmp, load, existing SRv6 routes/namespaces, no conflicting `h4*` state, production
invariants (routes, RPDB, firewall, BGP, VXLAN), the owner/observer/window, recovery package,
and the boundary-rule baseline (`ip6tables-save`, rule hash). Verify `ip6tables` mangle/
filter/raw accessibility and numeric `proto 99` parsing. Stop on any prerequisite failure.

## 4. Intended temporary mutations

### ER-X

| Object | Mutation |
|---|---|
| Sysctls | record every interface; set `all.forwarding=1` and `<overlay>.forwarding=1`; pin `seg6_enabled=0` for the run and restore the recorded value (matrix S0 0/0 passes every path); never write `default.*` |
| Tunnel source | record; leave unchanged (matrix: unset passes every path); restore only if the preflight finds it changed |
| Namespaces | create `h4e1`, `h4e2`, `h4decoy`, `h4u`; veths `h4e1i/s`, `h4e2i/s`, `h4decoyi/s`, `h4u0/1`; anchor `h4a0/1` |
| Service addresses | `::11`, `::13` on `h4e1s`; `::12` on `h4e2s`; `::99` on `h4decoys` |
| Routes | `proto 99` docs-prefix encap/outer/transfer/table/decoy/SID routes; exact prefixes only |
| SIDs | `End.DT6` tables 100/101 with anchor `h4a0`; `End.X` on the overlay; no compressed SID |
| Firewall | `H4_BOUNDARY` mangle `PREROUTING` position 1; `H4_INNER` filter `FORWARD` position 1 (exact rules in [`security-boundary.md`](security-boundary.md)) |
| Module | one ordinary `insmod` of the exact candidate; one normal `rmmod`; never forced |

### Jayne

| Object | Mutation |
|---|---|
| Host initial ns | one temporary macvlan attach (`h4j0u`, moved into `h4j0`); no locator route, no forwarding/`accept_ra`/default-route change, no `H4_HOSTFWD` chain; parent promiscuity 1 while present and restored to 0 |
| `h4j0` | underlay veth `h4j0u`; locator routes; SIDs/tables 200/201; decoy; `End.DT6`/`End.X`; `tunsrc`; `seg6_enabled`; boundary/inner chains |
| Service namespaces | `h4j1`, `h4j2`, `h4decoy`; service veths; `::21`, `::22`, `::99`; no default route |

No production route is advertised. No BGP, Kubernetes, switch, VLAN, Unraid, firmware,
bootloader, VXLAN/SADR configuration or FRR state is changed. No persistence or autoload.

## 5. Checkpoints

Run the reviewed orchestrator; stop at the first failure; no automatic retry. Invoke
it with `H4_ALL_SEG6=0 H4_UL_SEG6=0 H4_SKIP_TUNSRC=1` so `seg6_enabled` and `tunsrc`
stay at their recorded values (matrix S0 0/0 and unset `tunsrc` pass every path);
`all.forwarding=1` and the overlay `forwarding=1` are the authorized change. Any other
`H4_*` override is out of scope for the physical run.

- **H4-A** underlay: bidirectional ICMPv6, ND, MTU 1430, locator routes, production
  invariants.
- **H4-B** ER-X to Jayne: outer SRH and inner capture, UDP and TCP delivery, selected table.
- **H4-C** Jayne to ER-X: outer SRH and inner capture, UDP and TCP delivery, selected table.
- **H4-D** multi-segment: `[ER-X End.X, ER-X End.DT6]`, DA/SL transitions, delivery.
- **H4-E** service separation: overlapping prefix in tables 100/101 and 200/201, decoy
  self-test, empty-table blackhole, no cross-service delivery.
- **H4-F** recovery: withdrawal, expected failure, restoration, recovery, ICMPv6
  unreachable, PTB, PMTUD within the MTU budget.
- **H4-G** boundary: trusted/untrusted, SRH-bearing/SRH-less, spoofed source, fragments,
  extension headers and inner policy, with counters.

After every checkpoint verify the guest `H4_BOUNDARY`/`H4_INNER` and the `h4j0`
`H4_BOUNDARY`/`H4_INNER` chains, their jumps
positions and rule-set hashes; abort on any firewall regeneration or reorder.

## 6. Monitoring and abort

Continuously collect dmesg, memory, load, module refs, production BGP state, VXLAN state,
management reachability and the independent observer. Abort on any unexpected diagnostic,
failed assertion, resource exhaustion, connectivity loss or isolation violation. Do not
retry automatically. Preserve evidence before cleanup.

Limits: maximum duration 90 minutes; bounded functional traffic only; no saturation or
sustained throughput. Reuse the H3 resource floors (MemAvailable 96 MB, rootfs 100 MB,
/tmp 64 MB, load < 6) as the starting point and stop on any breach.

## 7. Teardown

Remove the experimental userspace processes, `H4_BOUNDARY`/`H4_INNER` chains
and jumps, exact `proto 99` routes, SIDs, namespaces, veths and the anchor. Restore exactly
the values the run changed: the ER-X `all.forwarding`/overlay-forwarding sysctls and the
`h4j0` `seg6_enabled`/forwarding/`tunsrc` settings, each read back before the change.
`seg6_enabled`, `tunsrc`, the default route and `accept_ra` are not modified by the
authorized invocation (`H4_ALL_SEG6=0 H4_UL_SEG6=0 H4_SKIP_TUNSRC=1`; matrix S0 and the
unset tunnel source pass every path); verify they still equal the recorded pre-run values
instead of "restoring" them. Remove the temporary macvlan
and verify the parent promiscuity returns to its recorded value. Verify deferred references
drain; one normal `rmmod`; never force. Verify both endpoints return to the pre-experiment
state; preserve private logs on Jayne; verify no persistence, autoload, route leakage or
production change; compare production invariants.

## 8. Evidence

Record the topology, transport rationale, exact commands, rehearsal result, candidate
manifests, bidirectional captures, decoded SRH/SID transitions, service isolation, PTB/
ICMPv6, boundary counters, production invariant comparisons, resource/diagnostics and
cleanup. Publication-safe artifacts belong in `docs/phase-h4/` and `manifests/h4/`; private
underlay addressing and raw production captures stay outside Git.

**Do not execute this runbook without the owner's separate physical authorization.**
