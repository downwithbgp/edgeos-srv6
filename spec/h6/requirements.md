# H6 — native EdgeOS SRv6 extension requirements (firewall-fidelity revision)

Status: **OFF-DEVICE IMPLEMENTATION AND QUALIFICATION.** H5 is accepted as
PARTIAL — MEASURED AND SAFETY-LIMITED; H2, H3 and H4 remain PASS. This phase
does not run another H5 saturation campaign, install on the production router,
activate a new kernel candidate, expose external SIDs, or start H7.

## 1. Objective

Turn the qualified SRv6 capability into a coherent, installable, maintainable
EdgeOS extension:

- native configuration under `service srv6`;
- deterministic validation and reconciliation;
- transactional apply, change, withdrawal and recovery;
- a reproducible package for the exact firmware/hardware target;
- explicit ownership and fail-closed security boundaries;
- operational status and diagnostics;
- off-device qualification evidence and explicit limitations.

The qualified kernel artifact is fixed:

- file: `srv6_core.ko`
- size: 19,452 bytes
- SHA-256: `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`
- target: EdgeRouter ER-e50; firmware `/etc/version`
  (`EdgeRouter.ER-e50.v3.0.1.5862409.*`), board `/etc/board.info`,
  Linux `4.14.54-UBNT`;
- `vermagic`: `4.14.54-UBNT SMP mod_unload MIPS32_R2 32BIT`.

No kernel change is authorized to accommodate packaging.

## 2. Scope

### Included

- Native EdgeOS configuration hierarchy for enablement/`disabled`, underlay,
  locator prefixes, remote locators, optional tunnel source, segment lists,
  encapsulation routes, local SIDs (`End`, `End.X`, `End.DT6`), service
  routing tables, trusted interfaces/sources and optional scoped rate
  limiting.
- A reconciler that owns/removes only its own forwarding and firewall state.
- A single ordered boundary chain reproducing the measured H4 policy, plus
  the measured inner forwarding chain, with exact snapshots and re-assertion.
- Transactional lifecycle, partial-application rollback, idempotency and
  interrupted-operation recovery.
- Exact module identity/dependency checks and non-forced removal.
- Separate kmod/config Debian packages for the exact target.
- Operational commands and machine-readable status.
- Off-device evidence, docs, examples and manifests.

### Excluded

- VRF, compressed SID, End.DT46, HMAC, dynamic SID allocation, FRR/BGP,
  EVPN and general SRv6 standards compliance.
- Production installation, persistent router configuration, external SID
  exposure, new kernel candidate activation, H7, merge, release or tag.
- Another H5 saturation campaign.
- Claims that the H4 experimental boundary is a complete production security
  model. The stock-core validator residual remains unwaived.
- More than two segments in a segment list.

## 3. Functional requirements

### R1 — Native configuration model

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
            device <interface>                 # required for end-x/end-dt6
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

Semantics:

- `underlay` is required when enabled. `<peer>` is each `trust source`; at
  least one is required. `<trust-if>` is each `trust interface`; if none,
  only the underlay ingress is allowed for the outer SIDs.
- `<underlay-local>` is configured or derived from the first global IPv6
  address of the underlay at plan time; if neither exists, validation fails.
- Local SIDs are `/128` inside a configured locator.
- `end` has no table/next-hop requirement.
- `end-x` requires `nh6` and an explicit `device`.
- `end-dt6` requires a `table` and an explicit `device` (the H4-qualified
  `End.DT6 table <t> dev <anchor>` anchor) and an existing service table.
- `route` encapsulates using the named segment list.
- `service-table` routes supply the service prefixes and interfaces for the
  boundary/inner policy; only `proto 99` routes are owned.
- `tunnel-source` is optional and evidence-driven. H4-R2 recorded
  reference-build evidence that `::` passes; the physical ER-X must confirm
  it, and H4 physical runs used `ip sr tunsrc set`. H6 leaves `tunsrc`
  untouched by default; if configured, it snapshots/restores the global value
  and refuses a conflict.
- `disabled` is the off switch: it skips locator/SID/trust validation and
  performs a clean withdrawal. There is no mutating `delete:` hook;
  reconciliation runs on `end` and the commit post-hook.
- Mutating paths run under the EdgeOS config lock (`vyattacfg`) and the H6
  lock; commands are argv-form, with no shell interpolation. `device`/`trust
  interface` use `type: ifname`; hostile characters are rejected.
- Unsupported fields/behaviors are rejected, not ignored.

### R2 — Validation

Validation applies only when `disabled` is absent. It must fail closed for:

- malformed prefixes/addresses/SIDs/table IDs; 0/253/254/255 rejected;
  duplicate tables and table ownership conflicts;
- missing underlay; missing trust source when enabled; unresolvable
  underlay-local; invalid ifnames and hostile leaf characters;
- SIDs outside locators; duplicate SIDs/locators;
- unsupported/missing behaviors; `end-x` missing nh6/device; `end-dt6`
  missing table/device or service table;
- empty/>2/non-`/128` segment lists; route referencing a missing list;
- duplicate/conflicting routes; service-table devices that do not exist;
  service-link derivation failure (omit the rule and record a warning);
- interface-role collisions: `underlay` must not equal a service route
  device or a trust interface; service devices must not equal trust
  interfaces;
- unsupported platform/firmware/board/kernel/vermagic/module hash/deps;
- unsupported features (VRF, compressed SID, End.DT46, unknown behavior).

Validation runs in `commit:expression` before the apply hook; diagnostics go
to stderr. `validate-working` must not mutate. The reconciler revalidates
before mutation and refuses if the working config changed.

### R3 — Transactional lifecycle

Order:

1. Validate config/platform.
2. Verify module identity/dependencies (without loading).
3. Establish/refresh the single boundary chain and its head jump.
4. Load the exact module only when necessary.
5. Apply service tables, local SIDs, encapsulation routes and optional
   tunsrc.
6. Verify operational state.
7. Reconcile changes against owned state.
8. Withdraw forwarding before removing protection.
9. Drain module references.
10. Remove owned resources safely.

Requirements:

- Unchanged re-apply is a no-op.
- Failure removes forwarding first, restores the firewall snapshot in
  forward order (removal is reverse), restores tunsrc only if owned, keeps
  the module at refs>0 and records immutable residue.
- A failed withdrawal preserves recovery tooling and reports residue.
- Interrupted journal operations recover by rollback/withdrawal.
- No wholesale table/chain/route flush.
- State/journal/snapshots live under `/var/lib/edgeos-srv6/`; assume
  reboot-persistent and detect/report if not.
- The boundary jump is installed at the head (`-I PREROUTING 1`) and verified
  first by identity. The committed post-hook
  `/config/scripts/commit/post-hooks.d/90-edgeos-srv6` re-asserts it after
  every commit. On boot, the vendor config system applies the saved config
  and runs the post-hook; the exact boot hook is verified in physical
  integration (no systemd assumption). If the `service srv6` subtree is
  absent after a committed deletion, the post-hook treats it as a withdrawal
  and does not resurrect forwarding; an absent subtree without a committed
  deletion is reported as committed-but-not-applied with residue.
- The jump/rule set is snapshotted exactly; removal compares byte-for-byte
  and deletes in reverse order. A mismatch preserves residue and refuses;
  the post-hook re-installs missing jumps/rules at the head.
- The active configuration is not treated as last-applied truth; rollback/
  recovery use the owned snapshot/journal. If the `end` hook fails, the
  config stays committed and `status` reports committed-but-not-applied.
- Retained residue is immutable; a new apply refuses to overwrite it.
- Interrupted recovery restores firewall/jump/tunsrc from the snapshot and
  re-derives forwarding from the current config; it does not replay a stale
  forwarding snapshot.
- `withdraw` is a post-delete cleanup command; it refuses while the config
  is enabled and is not an override.
- Module removal only at reference count 0; no forced removal.

### R4 — Module and platform identity

- Verify size, SHA-256, module name, exact `vermagic`, firmware/board
  identity and dependencies before loading.
- Refuse a different/modified module or unsupported firmware/board/kernel.
- No `MODULE_ALIAS`/autoload path; do not rely on `modprobe` autoloading.
- Do not enable the global SRH receive path unnecessarily; any per-interface
  `seg6_enabled` is exact, owned and restored.
- Keep the module on disk across withdrawal; remove only when unneeded and
  refcount 0.
- `tunnel-source` remains optional; if absent, H6 leaves `ip sr tunsrc`
  untouched (physical residual recorded).

### R5 — Security ownership

- Own only named chains and exact rules with the `edgeos-srv6-owned` marker.
- Preserve unrelated firewall/routes; fail closed if the boundary cannot be
  established or verified.
- Reproduce the measured H4 policy as **one ordered chain** in mangle
  PREROUTING (`EDGEOS-SRV6-BOUNDARY`) plus one filter FORWARD chain
  (`EDGEOS-SRV6-INNER`). No PRE/OUTER split and no unmeasured LOCAL chain.
- `EDGEOS-SRV6-BOUNDARY` order:
  1. trusted ingress/peer → each local SID ACCEPT;
  2. local-locator DROP (underlay and non-underlay);
  3. remote-locator DROP;
  4. underlay-local RETURN; each peer RETURN;
  5. for each service-route pair (prefix ↔ device), emit the four ACCEPTs;
     after all pairs, emit `-i <service-if> -j DROP` once per unique service
     device (H4 two-loop order; a per-pair DROP would shadow later pairs);
  6. each unique service-prefix RETURN;
  7. scoped ND solicitation RETURN;
  8. each peer source-containment DROP.
  The optional scoped rate-limit rule is inserted at the head before item 1.
- `EDGEOS-SRV6-INNER` order:
  1. per service-route pair (prefix ↔ device):
     `-i <underlay> -d <service-prefix> -o <service-if>` ACCEPT;
  2. each local/remote locator `-i <underlay> -d <locator>` ACCEPT;
  3. `-i <underlay>` DROP.
- Parameter derivation: underlay/trust sources/trust interfaces from R1;
  underlay-local from R1 or the interface address; local/remote locators from
  locators; service prefixes/interfaces from service-table routes;
  service-link from the service interface's global `/64`. The H4 test-only
  `h4u0` drop has no H6 analogue and is recorded as a deviation; production
  interfaces are not in the owned chain.
- Jump placement is head and verified first; the post-hook re-asserts.
- Preserve the H4 LWT/netfilter ordering: the service-egress policy is in
  PREROUTING before the redirect; FORWARD carries the post-decap inbound
  policy anchored on the real ingress.
- `CONFIG_NF_DEFRAG_IPV6=m` reassembles before mangle; no working
  fragment-drop claim without a counter-backed test. The outer
  non-first-fragment case was never qualified.
- SRH presence is inexpressible; SRH-less packet to an authorized SID is
  accepted. HBH subgates were not re-run. Carry both residuals.
- Do not claim a complete production security model or waive the stock-core
  validator residual.

### R6 — Packaging

- `edgeos-srv6-kmod` (`mipsel`): exact module at
  `/lib/modules/4.14.54-UBNT/extra/srv6_core.ko`; `preinst` firmware/board/
  kernel only; `postinst` verifies the unpacked hash/size/`modinfo`/
  `vermagic`, quarantines/removes on mismatch without `depmod`, otherwise
  `depmod -a` and does not load; `prerm` refuses on `remove`/`deconfigure`
  while loaded/referenced and does not refuse on `upgrade`; `postrm` on
  `remove`/`purge` removes the file and preserves recovery state, and on
  `upgrade`/`abort-*` does nothing.
- `edgeos-srv6` (`all`): templates/CLI/modules/post-hook/docs; declares
  `Depends: edgeos-srv6-kmod (= ${binary:Version}), perl, iproute2,
  vyatta-cfg-system`; `preinst` firmware/board/kernel/config-system;
  `postinst` installs files/post-hook without activation; `prerm` on
  `remove`/`deconfigure` withdraws and refuses only while the config is
  **enabled** or owned state remains; `upgrade` does not refuse/discard;
  `postrm` on `upgrade`/`abort-*` does nothing, preserves recovery on
  `remove`, and purges only after a verified clean withdrawal.
- Deterministic build: normalized mtimes/order/perms, `SOURCE_DATE_EPOCH`,
  `dpkg-buildpackage` or deterministic `dpkg-deb`, manifest with source
  commit/package versions/module hash/size/ABI/file hashes/build identity.
- Package installation never activates routes/SIDs.
- Payload excludes the qualification runtime.

### R7 — Operations

Read-only: `show srv6 status|routes|sids|segment-lists|firewall|module|config`
and `status --json`. Administrative: `validate-working`,
`reconcile-working`, `reassert`, `reconcile-active`, `withdraw`, `version`
(`validate`/`reconcile` aliases). `withdraw` refuses while the config is
enabled; it is a post-delete cleanup command, not an override. Status
distinguishes validity/disabled/committed-but-not-applied, module state,
owned objects, firewall/jump ownership/out-of-sync, boot/post-hook state,
last operation/generation/residue and platform/ABI warnings.

### R8 — Off-device qualification

- Validation/invalid rejection including `disabled`;
- idempotent apply;
- golden command graph against H4-qualified End/End.X/End.DT6 forms,
  including the End.DT6 anchor device;
- simulated forwarding model (labeled a model, no forwarding/security
  claim);
- change/withdrawal/re-application;
- module refs/non-forced removal;
- firewall ownership, head jump, snapshots and unrelated preservation;
- partial rollback and immutable residue;
- package install/upgrade/remove/refusal;
- unrelated routes/tables/config preservation;
- hostile leaf never reaches a shell;
- docs registration/publication.
- No `sudo`, `ip netns` or router access. Evidence labels: implementation,
  off-device, emulated-configuration, package-fixture; not hardware.

### R9 — Documentation and manifests

Provide `spec/h6/`, `docs/phase-h6/`, `examples/h6/`, `manifests/h6/`, exact
HEAD, package architecture, tests, unresolved security requirements and the
minimum physical test. Register `docs/phase-h6/` in
`scripts/ci/check-docs.py` and the publication audit; record exact
firmware/board/vermagic sources and the sibling API-name verification
status.

## 4. Acceptance criteria

- `make check` passes with H6 tests and docs registration.
- Package builds reproducibly and binds the exact module hash/ABI.
- Valid example applies idempotently; invalid examples fail before mutation;
  `disabled` is valid and withdraws cleanly.
- The one ordered boundary chain matches the measured H4 order; the head jump
  is re-asserted after commit and verified.
- Simulated forwarding resolves End/End.X/End.DT6; withdrawal removes owned
  state and preserves unrelated state.
- A forced failure rolls back to the previous owned state; residue is
  immutable and reported.
- Package fixture proves install/upgrade/remove/refusal and recovery-state
  preservation.
- No production-security, hardware, VRF, compressed-SID, End.DT46 or
  standards-compliance claim is made.

## 5. Minimum physical integration test (deferred, not authorized)

1. Install the exact packages on the ER-X in a maintenance window.
2. Configure one locator, one End.DT6 SID (with its anchor device) and one
   encapsulated route in an isolated lab namespace; configure a tunnel
   source only if the profile requires it.
3. Verify one ICMPv6 and one bounded UDP exchange through the SID.
4. Change config; verify old route/SID withdrawn and new effective.
5. Withdraw; verify owned routes/SIDs/tables/firewall jumps removed,
   unrelated state preserved and module removable at refcount 0.
6. Remove packages; confirm saved config/recovery handling.

This is not part of H6 execution and must not be performed on production
without explicit authorization.
