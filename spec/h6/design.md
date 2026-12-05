# H6 — native EdgeOS SRv6 extension design (firewall-fidelity revision)

Status: design for off-device implementation and qualification. H5 remains
PARTIAL — MEASURED AND SAFETY-LIMITED. No physical installation, persistent
router configuration, external SID exposure or new kernel candidate is
authorized.

This revision resolves the second review: the qualified H4 policy is one
ordered mangle PREROUTING chain plus one filter FORWARD chain, not a
PRE/OUTER split; every rule parameter is bound or derived; jump placement is
at the head and re-asserted; `disabled` can withdraw; package scripts handle
upgrade and postinst verification correctly; and the tunnel-source evidence
residual is preserved.

## 1. Architecture

```text
EdgeOS CLI
  service srv6 ...            templates/service/srv6/**.node.def
        |
        | end: vyatta-srv6 reconcile-working
        | commit:expression: vyatta-srv6 validate-working
        v
config adapter (my_cli_shell_api working/active)
        |
        v
EdgeOS::SRV6::Config  -- normalize -->  desired state
        |
        v
EdgeOS::SRV6::Validate  -- platform/module/config checks
        |
        v
EdgeOS::SRV6::Reconcile  -- plan, journal, apply, verify, rollback
        |            \
        |             \-- EdgeOS::SRV6::State (state/journal/snapshots/residue)
        |             \-- EdgeOS::SRV6::Firewall (owned chains/rules/jumps)
        v
EdgeOS::SRV6::Runner  -- exact argv-form ip/ip6tables/insmod/rmmod commands
        |
        v
kernel: srv6_core, routes/SIDs/tables, ip6tables
```

Two trigger paths:

- the `service srv6` subtree `end` hook runs `reconcile-working`;
- the package installs `/config/scripts/commit/post-hooks.d/90-edgeos-srv6`,
  which re-asserts the boundary after **every** commit, including commits
  outside `service srv6` that rebuild vendor mangle state. The hook verifies
  the jump is at the head and its rules match by identity.

On boot, EdgeOS applies `/config/config.boot` through its config system and
runs the commit post-hooks. The exact vendor boot/config hook is verified
during physical integration; H6 does not assume systemd. If the vendor boot
path does not run post-hooks, the physical test records the limitation and
the package must add the vendor boot hook at its verified path. `status`
reports configuration committed but forwarding not applied when the boundary
is absent or out of sync. If the `service srv6` subtree is absent after a
committed deletion, the post-hook treats it as a withdrawal and must not
resurrect owned forwarding; if it is absent without a committed deletion, the
post-hook reports committed-but-not-applied and preserves residue.

All mutation paths run under the EdgeOS configuration lock (`vyattacfg`) plus
the H6 lock. Commands are argv-form; no configuration leaf is interpolated
into a shell. `device`/`trust interface` use `type: ifname`; hostile
characters are rejected.

The sibling projects are external references, not vendored code. Their API
names must be verified against the installed vendor CLI before release; the
off-device fixture implements the documented family.

## 2. Native configuration and adapter

The installed templates expose:

```text
service {
    srv6 {
        disabled
        underlay <interface>                  # transport ingress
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
            device <interface>                 # required for end-x and end-dt6
        }
        service-table <1..252> {
            route <ipv6-prefix> {
                device <interface>
                via <ipv6-address>
            }
        }
        trust {
            interface <name>                   # additional outer ingress
            source <ipv6-prefix>               # underlay peer source
        }
        rate-limit {
            pps <n>
            burst <n>
        }
    }
}
```

Parameter binding:

- `<underlay>` = `underlay`; required when enabled.
- `<peer>` = each `trust source`; at least one is required when enabled.
- `<trust-if>` = each `trust interface`; additional allowed outer ingress.
  If none, only `<underlay>` is allowed.
- `<underlay-local>` = `underlay-local` if present; otherwise the first
  global IPv6 address of `<underlay>` read at plan time. If neither exists,
  validation fails.
- `<local-locator>` = each `locator` prefix.
- `<remote-locator>` = each configured `remote-locator`; optional.
- `<local-sid>` = each `local-sid`; must be a `/128` inside a locator.
- `<service-route>` = each `service-table route` pair (prefix, device). The
  service-egress and INNER rules are emitted per pair, never as a
  cross-product. A prefix mapped to multiple devices is a validation error;
  duplicate pairs are deduplicated. If no service route exists, the service
  rules are omitted.
- `<service-link>` = the global `/64` of each `<service-if>` read at plan
  time; if none, the on-link rule is omitted and a warning is recorded.
- `end-x` requires `nh6` and an explicit `device`.
- `end-dt6` requires `table` and an explicit `device` (the H4-qualified
  `End.DT6 table <t> dev <anchor>` anchor).
- `tunnel-source` is optional. H4-R2 recorded reference-build evidence that
  `::` passes; the physical ER-X must confirm it, and the H4 physical runs
  used `ip sr tunsrc set`. H6 leaves `tunsrc` untouched by default. If
  configured, it snapshots/restores the router-global value and refuses a
  conflict with another owner.
- `disabled` is the off switch: it skips locator/SID/trust validation and
  performs a clean withdrawal. There is no mutating `delete:` hook;
  reconciliation runs on `end` and the post-hook.

`node.def` conventions:

- root `service/srv6/node.def`: `priority: 500`,
  `end: /opt/vyatta/sbin/vyatta-srv6 reconcile-working`,
  `commit:expression: exec "/opt/vyatta/sbin/vyatta-srv6 validate-working >/dev/null"`
  with the diagnostic on stderr.
- leaf types `ipv6net|ipv6addr|ifname|u32|txt`, `multi` where required,
  `val_help`, `syntax:expression` and `commit:expression`.
- The working configuration is read with `exists`/`returnValue`/
  `returnValues`/`listNodes`; the sibling active family
  (`existsActive`/`returnActiveValue`/`listActiveNodes`) is verified before
  release. A negative lookup with a non-empty diagnostic is an API failure.

Normalized internal form:

```text
disabled=0|1
underlay=<if>
underlay-local=<ipv6>|derived
remote-locator=<prefix>
tunsrc=<ipv6>|absent
locator=<name>:<prefix>
segment-list=<name>:<sid>,<sid>
route=<prefix>:<segment-list>:table=<id>:device=<if>
local-sid=<sid>:<behavior>:table=<id>:nh6=<ipv6>:device=<if>
service-table=<id>:<prefix>:device=<if>:via=<ipv6>
trust-if=<if>
trust-src=<prefix>
rate-limit=pps=<n>:burst=<n>
```

## 3. Ownership, snapshot and state

| Object | Marker |
|---|---|
| Routes/SIDs/service routes | `proto 99` and exact prefix/table/device |
| Service tables | configured IDs 1..252; only `proto 99` routes removed |
| Firewall chains | `EDGEOS-SRV6-BOUNDARY`, `EDGEOS-SRV6-INNER` |
| Firewall rules/jumps | `edgeos-srv6-owned` marker prefix |
| Tunnel source | previous value snapshotted; conflict refusal |
| Module | exact `srv6_core`; removal only at reference count 0 |
| State | `/var/lib/edgeos-srv6/state.json`, journal, snapshots, residue |

State records the exact jump rule in the built-in chain (mangle PREROUTING
and filter FORWARD), every owned rule in order, the interface addresses used
for derivation, the firewall snapshot, the tunsrc previous/current/owner and
the last operation. `/var/lib` is assumed reboot-persistent; if not, the
reconciler conservatively withdraws/reapplies and reports it.

The jumps are installed at the head (`-I PREROUTING 1`, `-I FORWARD 1`) and
verified to be first by identity. The post-hook re-inserts a missing jump at
the head after a commit; the withdrawal path is the only path that refuses a
mismatch. Removal compares the live rule text byte-for-byte with the saved
set and deletes in reverse order; a mismatch preserves residue.

A lock at `/run/edgeos-srv6.lock` serializes mutations. Status is read-only
and reports concurrency/residue.

## 4. Validation

Validation applies only when `disabled` is absent; `disabled` requires no
locators/SIDs/trust and performs a clean withdrawal. Checks:

- prefixes, addresses, table IDs (1..252; 0/253/254/255 rejected);
- `underlay` exists; at least one trust source; `underlay-local` resolvable;
- interface-role collisions: `underlay` must not equal a service-table route
  device or a trust interface; a service-table device must not equal a trust
  interface; duplicate roles are rejected;
- local SIDs inside a locator; duplicate SIDs/locators;
- `end` no table/next-hop; `end-x` explicit `nh6`+`device`; `end-dt6`
  explicit `table`+`device` (anchor) and an existing service table;
- segment lists non-empty, at most two, each `/128`;
- route references an existing segment list;
- service-table routes' devices exist; service-link derivation succeeds or
  the omission is warned;
- route/SID conflicts with non-H6 state in the same table;
- platform/firmware/board/kernel/vermagic/module hash/dependencies;
- unsupported features and hostile leaf/ifname values.

Validation is pure; `validate-working` does not mutate. The reconciler
revalidates before mutation.

## 5. Transactional lifecycle

Apply:

1. Acquire the EdgeOS config lock and H6 lock.
2. Read/validate the working configuration; verify module identity and
   dependencies (without loading).
3. Compute desired state/digest. If equal to state and verification passes,
   return success (idempotent).
4. Snapshot current owned state, built-in jumps and owned rules; journal
   `applying`.
5. Install/refresh the boundary and jumps at the head; verify identity and
   position 1.
6. Load the exact module with `insmod` if needed; verify.
7. Apply service-table routes, local SIDs, encapsulation routes and the
   owned tunnel source (if configured).
8. Verify operational state; write state/journal `done`.

On failure after mutation:

- remove forwarding first, then restore the firewall snapshot in **forward**
  order (removal uses reverse order);
- restore tunsrc only if still the H6 value;
- keep the module if refs nonzero;
- write journal `failed` and immutable residue;
- return nonzero.

Change: diff desired/owned; add new forwarding before removing obsolete
where no collision; otherwise remove and verify first. Firewall additions
precede forwarding additions; firewall removals follow forwarding removal.
Failure rolls back to the previous owned state.

Withdraw:

1. Read owned state/journal (not active config as truth).
2. Remove owned forwarding first.
3. Verify removal.
4. Remove owned firewall jumps/rules in reverse order by exact saved text.
5. Restore tunsrc if still owned.
6. Drain module refs; remove only at zero.
7. Remove owned state; preserve recovery on failure.

Package `prerm` refuses while the configuration is **enabled** or owned
state remains. A committed `disabled` subtree requests nothing and withdraws
cleanly; package removal with a disabled subtree is allowed after withdrawal.
CLI `withdraw` refuses while the configuration is enabled; it is a
post-delete cleanup command, not an override, and may clear owned residue
after the config is deleted. The documented safe path is disable/delete and
commit, then withdraw any residue.

`end` failure: the configuration stays committed; H6 exits nonzero, writes
the divergence and `status` reports committed-but-not-applied. H6 does not
roll back the configuration.

Interrupted operations: journal `applying`/`rolling_back` completes rollback;
`withdrawing` completes withdrawal; `done`/`failed` is closed. Retained
recovery/residue is immutable; a new apply refuses to overwrite it. Recovery
restores firewall/jump/tunsrc from the snapshot, while forwarding desired
state is re-derived from the current configuration; it does not replay a
stale forwarding snapshot.

## 6. Firewall and security model

The qualified H4 policy is one ordered chain in mangle PREROUTING
(`H4_BOUNDARY`) and one in filter FORWARD (`H4_INNER`). H6 reproduces that
order exactly:

- `EDGEOS-SRV6-BOUNDARY` (mangle PREROUTING);
- `EDGEOS-SRV6-INNER` (filter FORWARD).

There is no separate PRE/OUTER/LOCAL chain split. The pre-encapsulation
service policy is the service-egress portion of the one boundary chain; the
outer locator protection is the earlier portion of the same chain.

### `EDGEOS-SRV6-BOUNDARY` (exact H4 order)

1. For each ingress in `<underlay>` plus each `<trust-if>`, each `<peer>`,
   and each `<local-sid>`:
   `-i <ingress> -s <peer> -d <local-sid>/128 -j ACCEPT`.
2. For each `<local-locator>`:
   `-i <underlay> -d <local-locator> -j DROP`;
   `! -i <underlay> -d <local-locator> -j DROP`.
3. For each `<remote-locator>`: `-d <remote-locator> -j DROP`.
4. `-d <underlay-local>/128 -j RETURN`.
5. For each `<peer>`: `-d <peer> -j RETURN`.
6. For each `<service-route>` pair (prefix ↔ device), emit the four accepts:
   `-i <service-if> -d <service-prefix> -j ACCEPT`;
   `-i <service-if> -d ff00::/8 -j ACCEPT`;
   `-i <service-if> -d fe80::/10 -j ACCEPT`;
   `-i <service-if> -d <service-link> -j ACCEPT` (if derived).
   After all pairs' accepts, emit `-i <service-if> -j DROP` once per unique
   service device. This is the H4 two-loop order: a per-pair DROP would
   shadow a later pair that shares the same device.
7. For each unique `<service-prefix>`: `-d <service-prefix> -j RETURN`.
8. `-i <underlay> -p ipv6-icmp --icmpv6-type 135 -j RETURN`.
9. For each `<peer>`: `-i <underlay> -s <peer> -j DROP`.

The optional rate-limit rule is inserted at the head of the chain (before
item 1), not after the ordered sequence: `-i <underlay> -p ipv6-route` +
hashlimit (scoped, stable name) `-j DROP`.

The jump `-I PREROUTING 1 -j EDGEOS-SRV6-BOUNDARY` is installed at the head
and verified first. The RETURNs resume the vendor parent policy. The H4
test-only `h4u0` drop is not reproduced; the chain is scoped to the
experiment underlay/service interfaces and does not drop production
interfaces. This deviation is recorded.

### `EDGEOS-SRV6-INNER` (exact H4_INNER order)

1. For each `<service-route>` pair (prefix ↔ device):
   `-i <underlay> -d <service-prefix> -o <service-if> -j ACCEPT`.
2. For each `<local-locator>`: `-i <underlay> -d <local-locator> -j ACCEPT`.
3. For each `<remote-locator>`:
   `-i <underlay> -d <remote-locator> -j ACCEPT`.
4. `-i <underlay> -j DROP`.
5. No `h4u0`/untrusted-interface rule: the H4 test-inject veth has no H6
   analogue. Recorded deviation.

The jump `-I FORWARD 1 -j EDGEOS-SRV6-INNER` is installed at the head and
verified. The chain does not drop production interfaces; it only applies to
the experiment underlay ingress.

### Ownership and removal

Every rule carries `edgeos-srv6-owned`. The exact jump and rule text is
saved. Removal compares live rules byte-for-byte, deletes in reverse order,
and preserves residue on mismatch. The post-hook re-installs missing rules
at the head; only withdrawal refuses a mismatch.

### Fragments, extension headers and residuals

- `CONFIG_NF_DEFRAG_IPV6=m` reassembles at PRE_ROUTING before mangle; a
  non-initial-fragment drop may be vacuous. H6 does not claim a working
  fragment-drop rule without a counter-backed test; the outer non-first
  fragment case was never qualified.
- SRH presence is inexpressible; an SRH-less packet to an authorized SID is
  accepted. HBH extension-header subgates were not re-run. Carry both.
- The H4 boundary is not a complete production security model; the stock-core
  validator residual remains unwaived.
- No global `seg6_enabled`; any per-interface setting is exact, owned and
  restored.

## 7. Module lifecycle

- Verify size, SHA-256, `modinfo`, exact `vermagic`
  (`4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`) and dependencies before
  loading.
- Load only the exact artifact with `insmod`; verify `lsmod` and
  `/sys/module/srv6_core`. No `MODULE_ALIAS`/autoload path.
- Never force removal; read `/sys/module/srv6_core/refcnt` or `/proc/modules`.
- Removal only at refcount 0; otherwise keep and report.
- Package removal refuses while loaded/configured; normal removal after
  withdrawal.

## 8. Packaging

`edgeos-srv6-kmod` (`mipsel`):

- exact module at `/lib/modules/4.14.54-UBNT/extra/srv6_core.ko`;
- `preinst`: firmware/board/kernel only;
- `postinst`: verify unpacked hash/size/`modinfo`/`vermagic`; on mismatch
  remove/quarantine the file, do not run `depmod`, exit nonzero; otherwise
  `depmod -a` and do not load;
- `prerm`: on `remove`/`deconfigure`, refuse if loaded/referenced; on
  `upgrade`, do not refuse and do not withdraw;
- `postrm`: on `remove`/`purge`, remove the module file and preserve
  recovery state; on `upgrade`/`abort-*`, do nothing (dpkg has already
  unpacked the new package's module, and deleting it here would break the new
  `postinst` hash check).

`edgeos-srv6` (`all`):

- templates, CLI, Perl modules, post-hook, docs, examples;
- `Depends: edgeos-srv6-kmod (= ${binary:Version}), perl, iproute2,
  vyatta-cfg-system`;
- `preinst`: firmware/board/kernel/config-system;
- `postinst`: install files/post-hook; do not activate routes/SIDs or load;
- `prerm`: on `remove`/`deconfigure`, withdraw if state exists; refuse only
  while the config is **enabled** or owned state remains; on `upgrade`, do
  not refuse and do not discard state;
- `postrm`: on `upgrade`/`abort-*` do nothing; on `remove`, preserve
  `/var/lib/edgeos-srv6`; on `purge`, remove only after a verified clean
  withdrawal.

The post-hook path is `/config/scripts/commit/post-hooks.d/90-edgeos-srv6`.
Boot behavior follows the vendor config-start commit; the exact hook is
verified in physical integration (no systemd assumption).

Build:

- `scripts/h6/build-package.sh` stages a normalized tree, uses
  `SOURCE_DATE_EPOCH`, sorted order/fixed perms, `dpkg-buildpackage -b -us
  -uc` or deterministic `dpkg-deb` fallback; emits
  `manifests/h6/package.json` with hashes/ABI/version/commit; refuses a
  missing/altered module, dirty tree or unsupported target.
- `scripts/h6/validate-package.sh` extracts to a temp root, checks hashes/
  perms and exercises preinst/postinst/prerm/postrm with test-root overrides.

No installation activates routes/SIDs.

## 9. Operations

`vyatta-srv6`: `validate-working`, `reconcile-working`, `reassert`,
`reconcile-active`, `withdraw`, `status [--json]`, `routes`, `sids`,
`segment-lists`, `firewall`, `module`, `config`, `version`. The names
`validate`/`reconcile` are aliases for the working forms. `withdraw` refuses
while the configuration is enabled; it is a post-delete cleanup command, not
an override. `show srv6 *` dispatches to the read-only code. Status
distinguishes configuration
validity/disabled/committed-but-not-applied, module state, owned objects,
firewall/jump ownership and out-of-sync, boot/post-hook state, last
operation, generation, residue and platform/ABI warnings.

## 10. Off-device qualification

- Fake `my_cli_shell_api` with working/active/multi/tag semantics and
  fail-closed diagnostics.
- Fake argv runner with simulated routes/SIDs/tables/chains/module state.
- Golden command graph against the H4-qualified forms for End, End.X and
  End.DT6 (including the End.DT6 anchor device).
- Simulated forwarding model labeled as a model, not forwarding/security
  evidence.
- Tests: validation/invalid/disabled; idempotency; golden graph/forwarding
  model; change/withdrawal; firewall ownership/jump snapshot/unrelated
  preservation; partial rollback; interrupted recovery/immutable residue;
  module refs/non-forced removal; package install/upgrade/remove/refusal;
  hostile leaf; unrelated state; docs registration; fragment counter or
  unverified label.
- No `sudo`, `ip netns` or router access. Evidence labels: implementation,
  off-device, emulated-configuration, package-fixture.

## 11. Limitations and deviations

- No physical install/hardware forwarding qualification in H6.
- Stock-core validator residual unwaived; no production security claim.
- SRH presence inexpressible; SRH-less packet to an authorized SID accepted;
  HBH subgates not re-run; outer non-first-fragment unqualified.
- H4's `h4u0` untrusted test-veth drop has no H6 analogue; recorded
  deviation. H4's remote-locator INNER accept is included.
- No LOCAL/filter-INPUT chain: local delivery is not part of the qualified
  profile; service tables route to interfaces. A future extension may add
  it after measurement.
- No VRF, compressed SID, End.DT46, HMAC, FRR or dynamic allocation.
- At most two segments.
- Tunnel-source default rests on reference-build evidence; the physical
  ER-X must confirm `::` if the profile omits it.
- H4/H5 transport is VXLAN/macvlan; H5 performance values are separate.
- Installation does not activate the service; the minimum physical test is
  deferred.
