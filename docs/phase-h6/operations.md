# H6 operations

## Commands

`vyatta-srv6` is the only reconciler. It reads the working/active EdgeOS
configuration through `my_cli_shell_api`; `--config` supplies a JSON source
for off-device tests.

Read-only commands default to the committed **active** configuration.
`--source working` selects the candidate view explicitly, including inside a
configuration session. An unavailable working API is reported as an error; it
is never silently replaced with active data.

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

`status --json` separates five views:

- `configuration.committed`: active configuration presence, disabled flag,
  validity and type-stable digest;
- `configuration.desired`: the selected source (`working` or `active') and its
  digest/validity;
- `applied`: the digest, plan version, plan digest, generation and owned
  object counts last applied;
- `observed`: module load/reference state, `seg6_enabled`, firewall
  `in_sync` and live route presence;
- `health` and `health_reasons`: the overall committed-configuration health.

Top-level compatibility fields remain: `configured`, `config_valid`,
`config_errors`, `disabled`, `committed_not_applied`, `desired_not_applied`,
`module`, `firewall`, `post_hook`, `journal_phase`, owned counts, `last` and
`residue`. `committed_not_applied` compares the active digest with the applied
digest; `desired_not_applied` compares the selected source. Health is based on
the committed configuration, so `--source working` can preview a candidate
without degrading committed health.

`firewall` canonicalizes equivalent representations (quoted comments,
compressed or expanded IPv6, omitted `/128`, protocol names, rate suffixes,
option order and packet counters) while treating missing, reordered, altered
or foreign rules, changed targets/interfaces/prefixes, non-head jumps and
duplicate jumps as `out_of_sync`.

Exit codes: `0` for `ok`, `disabled` and `unconfigured`; `1` for `degraded`
and `failed`. A failed status still prints the report.

## Reconciliation

`reconcile-working` validates, takes the mutation lock, snapshots the previous
owned state in a journal, withdraws old forwarding while the old boundary is
still installed, replaces the boundary only when no owned forwarding is
reachable, loads the exact module when needed, and only then applies service-
table routes, local SIDs, encapsulation routes and the optional tunnel source.
An unchanged configuration whose config digest, plan version, plan digest and
live state verify is a no-op.

If the apply fails, H6 removes new forwarding, restores the boundary snapshot,
and only then restores previous forwarding. If the boundary cannot be
restored, forwarding stays withdrawn. The failure records immutable residue;
a new apply refuses while residue or an interrupted journal remains.

`withdraw` is a post-delete cleanup command. It refuses while the `service
srv6` configuration is enabled; disable or delete the configuration and commit
first. Withdrawal removes owned forwarding first, then firewall rules/jumps in
reverse order, restores an owned tunnel source and removes the module only at
reference count zero.

## Commit and boot

The config package installs the `commit:expression` and the `end:` action on
the `service srv6` node. The commit expression runs `validate-working` without
mutation. The `end:` action runs `reconcile-working`: it applies the committed
working configuration and its failure fails the `end` command, in which case
the reconciler has already rolled the owned state back. This matters because
the active configuration is not yet readable from the commit post-hook; a
post-hook that read it and found it absent would withdraw the state the
commit just installed (the 0.1.6 physical attempt). The post-hook therefore
selects the source by context: `reconcile-working` inside a configuration
session, `reconcile-active` outside one (the vendor boot/post-configuration
load). `reconcile-active` withdraws owned state if the subtree is absent or
disabled, rebuilds the boundary before forwarding if `/var/lib` state was
lost, and otherwise verifies/no-ops. The exact vendor boot hook is verified during physical
integration; no systemd assumption is made.

## State

Owned state, the journal, snapshots and residue live under
`/var/lib/edgeos-srv6/` (overridable for tests). The lock is
`/run/edgeos-srv6.lock`. `/var/lib` is assumed reboot-persistent; if it is not,
the post-hook's `reconcile-active` rebuilds the boundary and forwarding from
the active configuration. The installed package and `/config/config.boot` are
the authoritative boot inputs.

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
