# H7 resource-aware FRR lifecycle

Status: **OFF-DEVICE PASS 23/23** (stub-daemon guard/watchdog lab). Physical
multi-daemon startup remains gated by the resumption criteria below; no new
physical startup was performed after the management-plane incident.

Evidence:
[`../../manifests/h7/evidence/h9-frr-lifecycle-lab.log`](../../manifests/h7/evidence/h9-frr-lifecycle-lab.log).

## 1. Purpose

The unsuccessful H7 retry left the ER-X management plane unresponsive while
the isolated FRR daemon set was starting. The pre-reboot router evidence was
lost with the power cycle, so the incident is classified **UNDETERMINED**
(see [`frr-startup-incident.md`](frr-startup-incident.md)). The response is
a startup and recovery design that fails closed even when the controller
cannot observe the router.

## 2. Guard sequence

[`../../scripts/h7/frr_guard.sh`](../../scripts/h7/frr_guard.sh):

1. **Resource gate** — `MemAvailable`, load average and the run-directory
   free space must meet explicit thresholds. A refusal starts nothing.
2. **Management check** — the configured management listeners must be
   reachable before the first daemon.
3. **Sequential start** — one daemon at a time in `H7_DAEMONS` order
   (default `mgmtd zebra staticd bgpd`), with a bounded start timeout.
4. **Readiness** — a per-daemon readiness check (`vtysh -N h7 -c 'show
   daemons'` on the router, or a readiness file in the stub lab).
5. **Measurement** — `/proc/<pid>/status` `VmRSS`, `VmSize` and thread count
   are appended to a metrics file at start, ready and final.
6. **Management re-check** — after every daemon.
7. **Containment** — on a start failure, readiness timeout or management
   loss, the guard stops the daemons it started in reverse order and removes
   only its own PID/socket files.
8. **Supervise** — after a successful start, the guard keeps the heartbeat
   alive (default `H7_SUPERVISE=1`); a signal triggers the same rollback.

The guard is configuration-driven (`H7_BIN`, `H7_RUN`, `H7_CONF`, `H7_LOG`,
`H7_READY_FILE_DIR`, `H7_MGMT_CHECK_CMD`, thresholds). The stub lab uses the
same script with fake daemons; the physical path uses the FRR runtime.

## 3. Local watchdog

[`../../scripts/h7/frr_watchdog.sh`](../../scripts/h7/frr_watchdog.sh) runs
with `nohup` outside the controller/SSH session. It triggers on either:

- a stale guard heartbeat for longer than `H7_WD_TIMEOUT`; or
- repeated management-check failures (`H7_WD_MGMT_FAILURES`).

On trigger it kills only the PIDs recorded in `$H7_WD_RUN/*.pid` (it skips
`watchdog.pid`, `guard.pid` and `mgmt.pid`), removes those PID/VTY files,
runs the caller's bounded cleanup command, and writes `WATCHDOG_TRIGGERED` /
`WATCHDOG_EXIT` to its log. It never kills the vendor routing daemons or
touches production state.

The watchdog is the independently functioning local restoration mechanism:
if SSH dies, it still runs on the router and can release the experiment's
processes. The host observer (ICMP plus TCP/22 and TCP/443 at one-second
intervals) is the independent production observation for the controller
side.

## 4. Off-device failure handling lab

[`../../scripts/h7/lifecycle_lab.py`](../../scripts/h7/lifecycle_lab.py) runs
[`../../scripts/h7/lifecycle-lab.sh`](../../scripts/h7/lifecycle-lab.sh) in
a disposable FRR image container with stub daemons and two management
listeners.

| Case | Result |
|---|---|
| Healthy sequential start | PASS — 4 daemons ready, start/final metrics, rollback leaves no daemons |
| Readiness timeout (zebra hangs) | PASS — guard fails, rolls back the already-started daemons |
| Startup failure (staticd exits) | PASS — guard fails, rolls back |
| Resource gate refusal | PASS — no daemon starts |
| Management loss after start | PASS — watchdog triggers, kills the daemon set, completes containment |
| Watchdog PID scope | PASS — only daemon pidfiles; `guard.pid`, `mgmt.pid` and `watchdog.pid` are skipped; the guard survives the trigger |
| Watchdog identity mismatch | PASS — a pidfile whose stem does not match `/proc/<pid>/comm` is logged, its pidfile removed, and the process is not killed |
| Watchdog matching identity | PASS — a pidfile whose stem matches `comm` is killed |

The guard-driven cases use `H7_WATCHDOG_SKIP_IDENTITY=1` because the stub
daemons are plain `sh` processes; the identity case runs the watchdog with
the check enabled (`0`) and exercises both the mismatch and match branches.
The guard's own rollback applies the same `comm` check unless
`H7_GUARD_SKIP_IDENTITY=1` is set for a stub run. The lab's `no_pids` check
confirms that no stub daemon survives a rollback or watchdog trigger.

## 5. Physical resumption criteria

Physical multi-daemon startup may resume only when:

1. The router baseline is re-established with the owner (the production
   config changed during the continuation session; see
   [`production-baseline-change.md`](production-baseline-change.md)).
2. The resource gate has margin (`MemAvailable >= 100 MB`, load <= 2.0 in
   the qualified campaign).
3. The guard and watchdog are installed before the first daemon, and the
   watchdog cleanup path is tested against the exact experiment state.
4. The host observer is running and records management reachability
   independently.
5. The startup is single-attempt and bounded; a management loss is not
   retried automatically.
6. The owner-assisted power-cycle path remains available; no deliberate
   reboot, firmware change or production routing replacement is performed.

## 6. What is not claimed

- No new physical FRR startup was executed after the incident.
- Reboot persistence of the experiment is not qualified.
- The off-device lab uses stub daemons; it validates the guard/watchdog
  control flow, not FRR's own memory use.
- The guard's thresholds are a conservative gate, not a measured optimal
  envelope for every ER-X workload.
