# D2 recovery handoff and physical-testing resume gate

Status: **EXTERNAL D2 RECOVERY ACTIVE — NO H7-P MUTATION RUNNING.**
This record is read-only. It does not clear, move, modify, disarm or
reconstruct any D2 recovery state. D2 belongs to its maintainer
(`edgeos-vxlan`).

## 1. Observed state (2026-12-04T14:56:44Z)

Read-only inspection over the controller SSH connection:

| Item | Observation |
|---|---|
| `/root.dev/ixd2-rollback/result` | `RECOVERY_REQUIRED` |
| `stage` | `watchdog-validate` |
| `armed` | `ixd2-r11-20261204T1228Z` |
| Recovery locks | `restore.lock`, `package.mutex` present |
| Recovery tooling | `ixd2-driver.sh`, `ixd2-restore.sh`, `ixd2-watchdog.sh`, `ixd2-monitor.sh`, `ixd2-lib.sh`, `tools.sha256`, `vendor-procs.baseline`, `running-config.txt`, `recovery-stages/`, hard/stale validation directories |
| `/root.dev/ixd1-rollback/result` | `OK` |
| `/config/config.boot` | `d5dc3a0b6f2cfd3d4fe9eca62e7c07a6d9f1ae09a5f940df7ea32fc3908859f2`, 52,110 B, mtime 2026-12-04 13:05:03Z |
| `srv6_core` | not loaded |
| Vendor BGP | `bgpd` listening on `0.0.0.0:179` (pid 1224) |
| H7-P host lock | free (`host_lock_held=false`, owner `null`) |
| H7-P wrapper `check` | `BUSY: RECOVERY:D2-RECOVERY-REQUIRED` (rc=3) |

The current production configuration is newer than the D2 failure-time
value `1076f39d…` and the D2 baseline `f40adb97…` recorded at 12:26Z. The
D2 transaction did not write the 13:05Z configuration. The D2 baseline
comparison is therefore stale; the maintainer must reassess against the
current configuration.

No H7-P residual was observed: the module is not loaded, no experiment
SID or chain is installed, and the vendor routing process is intact.
The H7-P host lock is free.

## 2. Prohibited while recovery remains active

- Clearing or modifying `/root.dev/ixd2-rollback/*` markers.
- Removing `restore.lock`, `package.mutex` or the recovery tooling.
- Disarming, re-running or reconstructing the D2 transaction.
- Restoring an obsolete production configuration over the current one.
- Any physical mutation, module load, SID installation or daemon
  activation on the ER-X.
- Treating the router as a clean idle baseline.

Read-only discovery remains permitted where it does not interfere with
recovery. The H7-P wrapper continues to fail closed while the D2 result
is `RECOVERY_REQUIRED`; the failure is intentional and must not be
bypassed.

## 3. Resume gate

Physical testing may resume only after all of the following:

1. The D2 maintainer completes recovery and independently verifies a
   clean state (no recovery marker, no armed transaction, no stale
   restore lock, no orphaned vendor process).
2. A fresh read-only production baseline is captured against the then
   current `/config/config.boot`; the baseline is accepted only if its
   delta from the last qualified legacyless baseline is understood and
   does not conflict with the experiment.
3. `scripts/h7/physical_lock.py check` no longer reports
   `RECOVERY:D2-RECOVERY-REQUIRED`, and the exclusive physical mutation
   lock is acquired for the whole lifecycle.
4. The H7-P receive/lifecycle gates are re-validated only as needed for
   the new baseline; previously qualified matrices are not repeated
   without a technical reason.

A legitimate production configuration change does not itself require
new owner permission; the assignment's standing physical-development
authorization covers acceptance of a compatible baseline. The D2
recovery state is external and is not accepted or cleared by this
repository.

## 4. Evidence and preservation

This record preserves the D2 state as observed. Historical H7-P
evidence remains unchanged (code/evidence commit `b115460`; published
HEAD `1857e4a`). No D2 file was opened for writing and no router
mutation command was issued.

Read-only commands used: `date`, `cat`, `sha256sum`, `stat`, `ls`,
`grep`, `ss`, `cut`, and the wrapper's `check`/`status` probes.
