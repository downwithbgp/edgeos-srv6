# H7 FRR startup incident — evidence and classification

Status: **ROOT CAUSE UNDETERMINED**. The 46/46 physical Option A verdict and
the 26/26 boundary verdict are unchanged and remain valid within their
recorded scopes. This record covers only the unsuccessful retry that preceded
the owner-assisted power cycle.

## 1. What happened

The physical Option A harness was re-run after an earlier attempt had already
completed FRR activation, the BGP locator exchange, native/FRR coexistence and
SRv6 delivery, then failed on a transient SSH banner timeout during
`install_native`. The harness cleanup completed and the production
configuration hash was unchanged.

On the next attempt the preflight passed, the runtime stage passed, and the
isolated FRR set was started. The ER-X management plane then stopped
answering: ICMP still replied, but SSH timed out during banner exchange and
the HTTPS web UI/web CLI did not respond. The host had no serial console and
no out-of-band path. The owner power-cycled the router. The post-boot audit
found the production configuration hash unchanged, no `srv6_core` module, no
`seg6local`/proto-99 routes, no H7 chains, a dangling `/usr/lib/edgeos-frr`
symlink (removed), and the native packages in the baseline `rc` state.

The final 46/46 campaign was executed later from that clean boot with a
100 MB `MemAvailable` gate and `info`-level logging; it passed.

## 2. Evidence inventory

| Evidence | Source | Available after the power cycle? |
|---|---|---|
| Pre-failure `MemAvailable`, `MemFree`, `buff/cache`, `shared`, load average and uptime | host transcript, 2026-12-04 02:42:37 UTC | yes |
| Harness sequence and the exact command that was in flight | host transcript | yes |
| Host-side TCP/SSH observations (banner timeout, ICMP only) | host transcript | yes |
| Router-side `dmesg`, OOM messages, `sshd`/`lighttpd` state | router `/proc`, `/var/log`, tmpfs | **no** |
| Per-daemon FRR logs (`mgmtd`, `zebra`, `staticd`, `bgpd`) | router tmpfs `/tmp/h7opt/log` | **no** |
| tmpfs free space and log sizes at failure | router tmpfs | **no** |
| Post-boot audit: config hash, module/routes/chains/symlink/packages | router | yes |
| Final successful campaign with the resource gate | evidence log and host transcript | yes |

No router-side evidence survived the power cycle. The absence is recorded
rather than reconstructed.

## 3. Measured pre-failure state

At 2026-12-04 02:42:37 UTC, before the failed retry completed its FRR
activation, the router reported:

- `MemAvailable: 67,284 kB`
- `MemFree: 31,860 kB`
- `buff/cache: 71,652 kB`
- `shared: 27,056 kB`
- load average `1.49, 1.50, 1.89`
- uptime 7 days 4 h 21 min

The final successful campaign started from a clean boot with
`MemAvailable: 132,316 kB` and load `1.77`.

## 4. Timeline (UTC, 2026-12-04)

| Time | Event |
|---|---|
| ~02:40 | Retry 1: FRR activation, BGP locator, native coexistence and delivery pass; SSH banner timeout during `install_native`; cleanup completes and the production hash is unchanged |
| 02:42:37 | Preflight for retry 2: 67,284 kB `MemAvailable`, load 1.49; runtime stage succeeds |
| ~02:43 | Retry 2: isolated FRR startup begins; management plane becomes unresponsive (ICMP only) |
| 02:43–03:05 | Host observes SSH banner timeouts and dead HTTPS/web CLI; no router-side recovery path |
| ~03:05 | Owner power-cycles the router |
| 03:24–03:28 | Router returns; post-boot audit is clean; dangling symlink removed |
| 03:35–03:5x | Final 46/46 Option A campaign from the clean boot with the resource gate and info logging |

The exact second at which FRR daemon startup crossed into the unresponsive
state is not recorded; the harness did not have a per-second independent
observer.

## 5. Hypotheses and disposition

The following were considered. None is assigned as a root cause because the
pre-reboot process and kernel evidence is unavailable.

| Hypothesis | Evidence for | Evidence against / missing | Disposition |
|---|---|---|---|
| Concurrent daemon initialization | Four daemons started in a fixed sleep sequence with no readiness or resource checks | No per-daemon state at failure; the same sequence succeeded from a clean boot | plausible contributing condition, not proven |
| Memory pressure / allocation failure | 67 MB `MemAvailable` and 31 MB `MemFree` before retry 2; four daemons plus runtime and module need headroom | No OOM message, `dmesg`, or per-daemon RSS at failure | plausible contributing condition, not proven |
| CPU scheduling / contention | Pre-failure load 1.49 on a dual-core embedded CPU; no independent observer | No post-failure load or scheduler evidence | plausible, not proven |
| tmpfs / filesystem pressure | FRR logs and the runtime tree live under `/tmp`; the failed harness used debug-level logging | No `df`/log-size data at failure | plausible, not proven |
| FRR process startup behavior | The failure occurred during the FRR start sequence | No daemon logs; the same binaries passed later | not attributable without logs |
| Management socket initialization | SSH/HTTPS stopped; ICMP survived | No `sshd`/`lighttpd` logs or process state | cannot distinguish from host-wide starvation |
| Configuration replay | None: `/config/config.boot` stayed at the baseline hash; `write memory` had been confined to the pathspace | No evidence of a replay-triggered fault | unlikely |
| Kernel or network subsystem | ICMP survived while TCP did not; the qualified module was loaded | No `dmesg`, soft-lockup, or netlink evidence | cannot distinguish userspace starvation from a kernel fault |
| Experiment-controller behavior | The harness used bounded SSH commands but no independent observer or local watchdog | Cleanup succeeded on retry 1; retry 2 could not be observed | contributing observability gap |

## 6. Classification

**Root cause: UNDETERMINED.** The available evidence supports a resource and
observability failure mode around the isolated FRR startup, not a functional
failure of the qualified module, the FRR binaries, the native reconciler or
the production configuration. It does not support assigning OOM, a kernel
lockup, tmpfs exhaustion or a specific daemon as the cause.

## 7. Controls added

The following controls are now implemented and exercised off-device:

- **Resource gate** (`scripts/h7/frr_guard.sh`): refuses startup unless
  `MemAvailable`, load and the run-directory free space meet explicit
  thresholds.
- **Sequential startup with readiness**: one daemon at a time, a bounded
  start timeout, an explicit readiness check, and a per-daemon
  `VmRSS`/`VmSize`/thread measurement.
- **Management checks**: the guard verifies the management listeners before
  startup, after every daemon, and on failure.
- **Automatic containment**: on a start failure, readiness timeout or
  management loss, the guard stops the daemons it started in reverse order
  and removes only its own PID/socket files.
- **Independent local watchdog** (`scripts/h7/frr_watchdog.sh`): runs outside
  the controller session, triggers on a stale guard heartbeat or repeated
  management-check failures, kills only `$H7_RUN/*.pid` experiment processes
  (never `guard.pid`, `mgmt.pid` or `watchdog.pid`), and runs a caller-owned
  bounded cleanup command.
- **Host observer** (documented in the physical driver): ICMP plus TCP/22
  and TCP/443 checks at one-second intervals, independent of the router.
- **Off-device evidence**:
  [`../../manifests/h7/evidence/h9-frr-lifecycle-lab.log`](../../manifests/h7/evidence/h9-frr-lifecycle-lab.log)
  — 23/23 PASS: healthy startup, readiness timeout, startup failure,
  resource refusal, watchdog trigger on management loss, complete
  containment and no leftover daemons.

## 8. Resumption criteria for physical FRR startup

Physical multi-daemon startup may resume only when all of the following hold:

1. The resource gate passes with margin (the qualified campaign used
   `MemAvailable >= 100 MB`, load <= 2.0).
2. The guard and watchdog are installed before the first daemon starts, and
   the watchdog's cleanup path is tested against the exact experiment state.
3. The host observer is running and records management reachability
   independently of the SSH session.
4. The startup is bounded and has a single attempt; a management loss is
   not retried automatically.
5. The owner-assisted power-cycle path remains available. A deliberate
   reboot, firmware change or production routing replacement is still out
   of scope.

The reboot-persistence question remains separately unqualified.
