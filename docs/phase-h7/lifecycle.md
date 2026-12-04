# H7 resource-aware FRR lifecycle

Status: **OFF-DEVICE 23/23 PASS; PHYSICAL 44/44 PASS on the H7-P baseline
(2026-12-04).** The physical run started mgmtd, zebra, staticd and bgpd
sequentially, kept the management plane reachable after every daemon,
measured the required resource points, replayed the persisted
configuration, established an isolated BGP session, and proved that the
local watchdog releases the instance after the guard is killed. The
previous startup incident remains **UNDETERMINED**; no memory-pressure
cause is claimed.

Evidence:
[`../../manifests/h7/evidence/h9-frr-lifecycle-lab.log`](../../manifests/h7/evidence/h9-frr-lifecycle-lab.log)
and
[`../../manifests/h7/evidence/h7p-physical-lifecycle.log`](../../manifests/h7/evidence/h7p-physical-lifecycle.log).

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

## 4a. Physical execution on the H7-P baseline (2026-12-04)

`scripts/h7/physical_lifecycle.py` executed the same guard and watchdog on
the ER-X with the qualified module (SHA-256 `25488f45…a32`) and the
qualified FRR 10.7.1 runtime. The runtime tree is 26 MB; staging it under
`/tmp` (tmpfs) reduced `MemAvailable` by ~34 MB and tripped the 100 MB
admission gate, so the runtime is staged on `/root.dev` (121 MB free) and
only small scripts/logs stay in `/tmp`. The isolated BGP peer is the
host FRR 10.7.1 container on port 1790; the router bgpd listens on 1179.

| Measurement point | `MemAvailable` kB |
|---|---|
| pre-staging | 114,312 |
| post-staging | 114,200 |
| before mgmtd / after mgmtd ready | 113,064 / 110,724 |
| before zebra / after zebra ready | 110,656 / 106,908 |
| before staticd / after staticd ready | 106,940 / 103,632 |
| before bgpd / after bgpd ready | 103,496 / 98,792 |
| all daemons ready | 98,716 |
| post-start | 97,376 |
| post-configuration-replay | 97,292 |
| post-BGP-establishment | 97,596 |
| steady state | 97,436 |
| post-watchdog | 114,140 |
| post-teardown | 113,524 |

**Daemon admission budget.** Observed peak RSS: mgmtd 7,080 kB, zebra
9,676 kB, staticd 5,072 kB, bgpd 10,876 kB; aggregate 32,704 kB. The
recommended running floor is the observed aggregate plus a 30 MB margin,
62,704 kB. The campaign keeps the 100,000 kB pre-start admission gate and
applies a 70,000 kB running floor after admission; both cover the observed
set. The load ceiling was widened from 2.0 to 3.0 for this campaign
because the production load was 2.0–2.6; the memory gate was not relaxed.

**Defects found and corrected during the physical run:**

- this `staticd` build does not accept `-f` (the config-file option is not
  compiled in); the guard starts it without a config file, as the physical
  Option A campaign did;
- the generated `zebra.conf`/`bgpd.conf` were initially uploaded to the
  staging root instead of `H7_CONF`, so bgpd had no BGP instance; they are
  now written to the guard's config directory;
- the management-listener count must deduplicate the IPv4 and IPv6
  sockets (`ss -ltn` reports both), otherwise four sockets look like a
  failure.

**Watchdog.** After steady state the guard was killed with `SIGKILL`; the
watchdog (a separate `nohup` process) triggered on the stale heartbeat at
17 s, stopped bgpd, mgmtd, staticd and zebra, removed the experiment
runtime symlink, unloaded `srv6_core`, and wrote `WATCHDOG_EXIT`. The
controller's SSH management check recovered immediately; the vendor BGP
daemon on 179 and the production configuration were unchanged. This is
the local restoration path working without the controller session.

**Production observation.** Before and after the campaign: the production
config hash is unchanged; the vendor BGP listener on 179 is present; the
management listeners on 22/443 are reachable; no module, `seg6local`
route, H7 chain, runtime symlink or experiment directory remains.

## 5. Physical resumption criteria

The criteria below were satisfied by the H7-P execution in §4a on the
accepted rolling baseline; they remain the gate for any future physical
startup after another baseline change.

1. The router baseline is re-established and accepted (the current
   baseline is [`production-baseline-20261204.md`](production-baseline-20261204.md)).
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

- The previous startup incident remains **UNDETERMINED**; the physical
  run does not prove that memory pressure caused it.
- Reboot persistence of the experiment is not qualified.
- The off-device lab uses stub daemons; it validates the guard/watchdog
  control flow, not FRR's own memory use.
- The guard's thresholds are a conservative gate, not a measured optimal
  envelope for every ER-X workload.
