# 0.2.0 experimental recovery documentation

Status: **EXPERIMENTAL — RECOVERY IS NOT A PRODUCTION PROCEDURE.** The
native reconciler has transactional rollback and residue detection; the
FRR layer has a local watchdog. Reboot persistence and external
transactions are explicitly out of scope.

## 1. Native reconciler recovery model

`vyatta-srv6` applies a configuration transactionally:

1. Validate the working configuration (`validate-working`, no mutation).
2. Take `/run/edgeos-srv6.lock`.
3. Snapshot the previous owned state in a journal.
4. Withdraw old forwarding while the old boundary is still installed.
5. Replace the boundary only when no owned forwarding is reachable.
6. Load the exact module when needed.
7. Apply service-table routes, local SIDs, encapsulation routes and the
   optional tunnel source.

If the apply fails, the reconciler removes new forwarding, restores the
boundary snapshot, and only then restores previous forwarding. If the
boundary cannot be restored, forwarding stays withdrawn. The failure
records immutable residue; a new apply refuses while residue or an
interrupted journal remains.

State lives under `/var/lib/edgeos-srv6/`; the lock is
`/run/edgeos-srv6.lock`.

## 2. Diagnose first

```sh
vyatta-srv6 status --json
vyatta-srv6 module --json
vyatta-srv6 firewall --json
vyatta-srv6 config --json
show srv6 status
```

`status --json` separates:

- `configuration.committed` — active configuration presence, disabled
  flag, validity and digest;
- `configuration.desired` — selected source (`working` or `active`) and
  digest;
- `applied` — digest, plan version, plan digest, generation and owned
  object counts last applied;
- `observed` — module state, `seg6_enabled`, firewall `in_sync`, live
  route presence;
- `health` / `health_reasons`.

Exit codes: `0` for `ok`, `disabled`, `unconfigured`; `1` for `degraded`
and `failed`. A failed status still prints the report.

## 3. Recovery paths

### 3.1 Disabled or unconfigured

If the configuration is disabled or absent, the reconciler withdraws
owned state. Confirm zero owned SIDs/routes and a withdrawn boundary.

### 3.2 Failed apply with rollback

The reconciler should have restored the previous boundary and
forwarding. Re-run `status --json`; if health is `failed` and residue is
reported, do not re-apply blindly. Preserve the journal/residue and use
the documented withdrawal path, then correct the configuration.

### 3.3 Interrupted apply / residue

- Do not delete foreign routes or firewall rules.
- Re-run `vyatta-srv6 status --json` to identify the phase.
- Use `vyatta-srv6 withdraw` after disabling/deleting the configuration;
  it refuses while the configuration is enabled, which is intentional.
- If the journal is interrupted, restore from the owned snapshot or
  re-run the reconciler; do not hand-edit `/var/lib/edgeos-srv6` while
  the lock is held.

### 3.4 Module mismatch or load failure

`module --json` reports expected vs actual size/SHA-256. A mismatch is a
stop condition: do not load the module, do not force `insmod`, and
reinstall the exact package. The module is not autoloaded.

### 3.5 Boundary out of sync

`firewall --json` distinguishes a missing chain, a missing/non-head
jump and a rule-set divergence. Re-run the reconciler to reassert the
head jump (`reassert`) or re-apply the configuration. If the boundary
cannot be restored, keep forwarding withdrawn.

### 3.6 Router unmanageable

Use the independent watchdog/out-of-band path. Do not reboot as a
recovery step while reboot persistence is unqualified. The local
restoration path is deliberately independent of SSH and FRR.

## 4. FRR layer recovery

- The local watchdog stops only the experiment daemons (PID files under
  the consumer run directory), removes the runtime link and unloads the
  module on a stale heartbeat or management loss. It must not kill
  vendor daemons.
- After a watchdog release, verify: vendor BGP on 179, management
  listeners, no experiment module, no experiment routes/chains, and the
  production configuration hash.
- A killed supervisor must not silently permit package replacement
  while a child holds the runtime lifecycle lock. Verify the lock and
  the package marker before any runtime change.
- If the global-table service lost its peer encapsulation, do not
  manually install a remote encapsulation to "recover" it. Record the
  failure; physical H7-P showed that restart recovery did not restore
  the peer encapsulation or delivery.

## 5. Reboot and external transactions

- Reboot persistence is **NOT_TESTED**. A reboot with an active
  experimental configuration is not a qualified recovery procedure.
- Do not save an experimental `service srv6` configuration to startup.
- An external recovery transaction (for example edgeos-vxlan D2
  `RECOVERY_REQUIRED`) is not this repository's state. Do not clear,
  move or reconstruct its markers. Wait for its maintainer to complete
  recovery, then re-baseline read-only and re-acquire the exclusive
  physical lock.
- Do not restore an obsolete production configuration over an external
  change.

## 6. Stop and escalate

Stop if the production configuration hash changes unexpectedly, the
vendor BGP or management listener is lost, the boundary cannot be
verified before forwarding, the module identity does not match, an
external recovery marker appears, or the router becomes unmanageable.
Preserve evidence and report; do not weaken the guard or bypass the
physical mutation lock.
