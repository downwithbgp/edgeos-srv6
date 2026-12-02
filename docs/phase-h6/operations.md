# H6 operations

## Commands

`vyatta-srv6` is the only reconciler. It reads the working/active EdgeOS
configuration through `my_cli_shell_api`; `--config` supplies a JSON source
for off-device tests.

| Command | Mutation | Purpose |
|---|---|---|
| `validate-working` (`validate`) | none | validate the working configuration |
| `status [--json]` | none | health, configuration, module, firewall and owned state |
| `routes [--json]` | none | configured and owned encapsulation routes |
| `sids [--json]` | none | configured and owned local SIDs |
| `segment-lists [--json]` | none | configured segment lists |
| `firewall [--json]` | none | owned chains, jumps and out-of-sync state |
| `module [--json]` | none | artifact, load and reference state |
| `config [--json]` | none | normalized configuration |
| `reconcile-working` (`reconcile`) | yes | apply/verify the working configuration |
| `reconcile-active` | yes | apply/verify the active configuration at boot |
| `reassert` | yes | re-assert missing head jumps after a commit |
| `withdraw` | yes | post-delete cleanup; refuses while the config is enabled |
| `version` | none | print the reconciler version |

`show srv6 status|routes|sids|segment-lists|firewall|module|config` dispatch
to the corresponding read-only command. They never take the mutation lock and
never change kernel state.

## Status

`status` reports:

- `configured`: a `service srv6` subtree exists;
- `config_valid`, `config_errors`: validation result;
- `disabled`: the off switch is set;
- `committed_not_applied`: the enabled configuration differs from the last
  applied digest;
- `health`: `ok`, `degraded`, `failed`, `disabled` or `unconfigured`;
- `health_reasons`: named reasons for a degraded/failed state;
- `module`: artifact path/size/hash, loaded, reference count;
- `firewall`: owned chains, live rule counts, jump presence/head placement
  and `in_sync`/`out_of_sync`;
- `post_hook`: the expected commit post-hook and whether it is installed;
- `journal_phase`: an interrupted operation, if one exists;
- `generation`, `config_sha`, owned object counts, `last` and `residue`;
- `platform_errors`: firmware/kernel/module artifact warnings.

Exit codes: `0` for `ok`, `disabled` and `unconfigured`; `1` for `degraded`
and `failed`. A failed status still prints the report.

## Reconciliation

`reconcile-working` validates, takes the mutation lock, snapshots the previous
owned state in a journal, creates the owned chains and head jumps, loads the
exact module only when needed, applies service-table routes, local SIDs,
encapsulation routes and the optional tunnel source, verifies the result and
commits the new state. An unchanged configuration whose owned state verifies
is a no-op.

If the apply fails, H6 removes the new forwarding first, restores the previous
forwarding, restores the firewall snapshot in forward order, restores an owned
tunnel source and records immutable residue. A new apply refuses while residue
or an interrupted journal remains.

`withdraw` is a post-delete cleanup command. It refuses while the `service
srv6` configuration is enabled; disable or delete the configuration and commit
first. Withdrawal removes owned forwarding first, then firewall rules/jumps in
reverse order, restores an owned tunnel source and removes the module only at
reference count zero.

## Commit and boot

The config package installs
`/config/scripts/commit/post-hooks.d/90-edgeos-srv6`. After every commit it
runs `reassert`: a missing boundary/inner jump is re-inserted at the head. If
the active `service srv6` subtree is absent or disabled, `reassert` withdraws
owned state instead of resurrecting forwarding. The exact vendor boot hook is
verified during physical integration; no systemd assumption is made.

## State

Owned state, the journal, snapshots and residue live under
`/var/lib/edgeos-srv6/` (overridable for tests). The lock is
`/run/edgeos-srv6.lock`. `/var/lib` is assumed reboot-persistent; if it is not,
the reconciler conservatively withdraws and re-applies after a reboot.

## Diagnostics

```text
vyatta-srv6 status
vyatta-srv6 status --json
vyatta-srv6 firewall --json
vyatta-srv6 module --json
vyatta-srv6 config --json
show srv6 status
show srv6 routes
```

`firewall --json` distinguishes a missing chain, a missing or non-head jump,
and a rule-set divergence. `module --json` reports the expected and actual
artifact size/SHA-256. `status --json` is the machine-readable health source;
`show srv6 status` is the human report.
