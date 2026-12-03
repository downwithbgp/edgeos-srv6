# H6 reboot and persistence readiness

Status: **PREPARED — NOT_TESTED.** Saving an experimental startup configuration
and rebooting the production router require one explicit owner authorization
for the complete reboot campaign. Neither action was performed.

H6-P remains **PARTIAL**. This package prepares the bounded reboot campaign; it
does not change the H6-P or H5 verdicts.

## Baseline

- Qualified package source: `bb7a170` (0.1.8); kernel module unchanged,
  19,452 bytes, SHA-256
  `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`.
- Production `config.boot` baseline:
  `92aaf640142ec42bf39f5debb57350b3bd75091d47f471c0ceedc4c8b6c174cd`.
- Private backup and recovery tooling must be re-verified immediately before
  the authorized window; the H6-P2/H6-P3 evidence is not a substitute for a
  current backup.

## Vendor lifecycle findings

| Area | Expected vendor behavior | Basis |
|---|---|---|
| Package persistence | The config package installs `/opt/vyatta/sbin/vyatta-srv6`, the service templates, the `show srv6` templates and `/config/scripts/commit/post-hooks.d/90-edgeos-srv6`. The package database and installed files persist across reboot. There is no service unit or auto-start. | Package contents and `dpkg` lifecycle evidence. |
| Saved configuration | The vendor configuration loader applies `/config/config.boot` at boot. Saving experimental `service srv6` is **not authorized** until the reboot campaign is approved. | H6-P manual and H6-P2 native-commit evidence; runbook. |
| Boot and post-configuration hooks | The vendor loader runs the commit post-hooks after applying the saved configuration. There is no installed boot unit. The post-hook selects `reconcile-working` inside a configuration session and `reconcile-active` outside one; the boot path has no session, so it must enter through the active path. | `packaging/h6/config/post-hook`, H6-P2 lifecycle fix. |
| Reconciler ordering | `reconcile-active` validates the active configuration, withdraws any old owned forwarding while the old boundary remains, replaces the boundary, then installs new forwarding. The boundary must exist before a SID becomes reachable. | `apply_plan`, H6-P2/P3 campaign evidence. |
| `/var/lib/edgeos-srv6` | `state.json` and the journal persist across reboot. The post-hook may verify/rebuild the owned state; removing the state file was physically recovered by `reconcile-active` (health ok, 3 SIDs, 5 routes). | H6-P2 closure missing-state probe. |
| Firewall before SID | The apply order installs the boundary before forwarding; the boot post-hook must complete before the locator/SID is externally reachable. The vendor boot ordering is the remaining physical unknown. | Apply-order tests and H6-P2 campaign. |
| Module loading | The reconciler loads the exact `srv6_core.ko` with `insmod`, verifies size/hash, and never force-removes it. The package install does not load the module. | Package and module lifecycle evidence. |
| Disabled configuration | An absent or disabled `service srv6` subtree withdraws owned routes, SIDs and chains; status reports the disabled state. | H6-P2 disable/re-enable/delete evidence. |
| Package removal | Removal/purge after withdrawal removes the hook and owned files; no residual hooks or owned forwarding state remain. | H6-P2/H6-P3 package lifecycle evidence. |

## Bounded reboot campaign (requires owner authorization)

### Preconditions

- One explicit owner authorization covering the save, the reboot and the
  restoration window.
- Current recovery access, independent observer, maintenance window and
  exclusive experiment ownership confirmed.
- Exact package hashes, source commit, kernel/module identity, production
  configuration hash, package inventory and `/var/lib` backup captured.
- Production invariants and a tested restoration procedure captured.
- Serial/wired recovery access and a tested recovery package.

### Sequence

1. Capture pre-reboot invariants, package inventory, module/routing/firewall
   state, `/var/lib` state and the observer baseline.
2. Save the experimental `service srv6` configuration **only after the
   authorization**; record the saved configuration hash.
3. Reboot the router.
4. Verify the vendor boot ordering: the loader applies the saved subtree and
   runs the post-hook. Confirm the boundary chains and head jumps exist before
   any SID is reachable.
5. Verify the exact module loads, local SIDs and service-table routes return,
   `/var/lib/edgeos-srv6` state is consistent, and `seg6_enabled` is owned and
   restored.
6. Re-run the functional End.DT6/End.X and security negative controls, plus
   the aggregate limiter check.
7. Remove the experimental startup configuration and all experiment-owned
   state; reboot again only if the approved plan requires it.
8. Compare production invariants and confirm no residual package, module,
   chain, route or configuration.

### Failure handling

- If the boundary or forwarding is not restored, withdraw/remove the
  experiment and restore the private configuration.
- Do not force module removal or package operations.
- Preserve private evidence and report **NOT_TESTED/FAILED**, never PASS.

## Residuals

- Physical reboot and `/var/lib` persistence across boot remain **NOT_TESTED**.
- No experimental startup configuration was saved and no reboot was performed.
- The exact vendor boot hook remains vendor-dependent; the campaign must prove
  the ordering, not assume it.
