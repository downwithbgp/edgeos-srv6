# H7-P shared physical mutation lock

Status: **IMPLEMENTED AND REGRESSION-TESTED; ADOPTED BY
edgeos-ipv6-sadr; edgeos-vxlan/edgeos-evpn DECLINED ADOPTION THIS
SESSION (D2); LEGACYLESS GAP RECORDED.** This contract serializes physical mutation of
the ER-X and of the controller host for the whole qualification lifecycle:
baseline capture, staging, execution, teardown and restoration
verification.

## 1. Why a new entry point

No existing project lock spans every actor that can mutate the router:

| Project | Existing mechanism | Scope |
|---|---|---|
| edgeos-srv6 (native) | `/run/edgeos-srv6.lock`, `flock` `LOCK_EX` | the installed reconciler |
| edgeos-ipv6-sadr | `/run/sadr-qualification.lock`, `flock -n -o -E 3` | SADR qualification resources on the controller host |
| edgeos-vxlan / edgeos-evpn | per-instance `flock` (`$EVPN_STATE_ROOT/<instance>/lock`), D1 `rollback.lock`, runtime lifecycle lock/package marker | its own instance and package transactions |
| legacyless | no lock | configuration transactions |

Each is real and is honored. None excludes the others. The H7-P wrapper
therefore holds the union of these locks, in a fixed order, rather than
declaring a private lock and pretending it is exclusive.

## 2. Lock set and order

Acquire in this order; any conflict fails closed before a mutation:

1. **Host canonical** — `${XDG_RUNTIME_DIR:-/run/user/$UID}/edgeos-physical-mutation.lock`
   (`flock`, exclusive, non-blocking). On this controller the concrete
   path is `/run/user/1000/edgeos-physical-mutation.lock`. The user
   runtime directory is used because the lifecycle runs as the operator
   account; a root-only `/run` path would force the whole wrapper, and
   therefore its SSH identity, to change.
2. **Host SADR** — `/run/sadr-qualification.lock`, held through a
   persistent `sudo -n flock ... cat` when the file is root-owned
   (SADR-owned semantics).
3. **Router native** — `/run/edgeos-srv6.lock`, held by a persistent
   `flock ... cat` over the controller SSH connection. Closing stdin or
   losing the connection releases it. The local watchdog restoration path
   is independent of this lock and of SSH.
4. **EVPN D1** — `/root.dev/ixd1-rollback/rollback.lock`, probed when the
   file exists.
5. **EVPN D2** — `/root.dev/ixd2-rollback/rollback.lock`,
   `/root.dev/ixd2-rollback/package.mutex` and
   `/root.dev/ixd2-rollback/restore.lock`, probed when present. The
   `/root.dev/ixd2-rollback/result` file is checked for
   `RECOVERY_REQUIRED`; that state fails the wrapper closed.
6. **EVPN instance and runtime** — `/run/edgeos-evpn/*/lock` and
   `/run/edgeos-frr/*/lock`, probed when present.

The host lock is the canonical path for new consumers. The other locks are
held because they are the real locks those projects honor today.

## 3. Protocol

```
python3 scripts/h7/physical_lock.py run \
    --project h7 --purpose "H7-P receive matrix" -- \
    python3 scripts/h7/seg6_receive_matrix.py
```

- `run` acquires the union, writes the owner record, executes the command
  with no lock descriptors inherited, and releases on exit, failure or
  signal.
- A conflict exits **3** before the command starts and prints `BLOCKED:`.
- `check` reports `free` (exit 0) or `BUSY` (exit 3).
- `status` prints the host lock state and the owner record.
- `force-release` removes an owner record only when its recorded process
  is gone and its TTL has expired; it never breaks a live `flock`.

Owner record (`${XDG_RUNTIME_DIR:-/run/user/$UID}/edgeos-physical-mutation.owner.json`,
mode 0600; `/run/user/1000/edgeos-physical-mutation.owner.json` here):
project, purpose, pid, host boot id, start, TTL/expiry, git HEAD, router
host and the lock list. It is diagnostic; the `flock` is authoritative.
A killed holder releases the lock at once but may leave a stale record for
`status`/`force-release` to clean.

## 4. Drift detection

The lock prevents cooperating actors. It cannot stop an actor that does
not honor it. Every harness therefore records the accepted baseline
(`/config/config.boot` SHA-256), the router boot id and the underlay
identity at start, and re-reads them at each mutation checkpoint. On a
mismatch the harness stops experimental traffic, withdraws only
experiment-owned state, preserves the external configuration and reports.
It never restores an obsolete production configuration over an external
change.

## 5. Adoption contract for the sibling projects

A consumer adopts the canonical lock by wrapping its mutation entry point:

```
/path/to/edgeos-srv6/scripts/h7/physical_lock.py run \
    --project <project> --purpose <operation> -- <existing entry point>
```

or by calling `PhysicalLock` from Python. Adoption requires:

- the same canonical host path and the same acquisition order;
- no mutation before acquisition and no inherited lock descriptor;
- the existing project-local lock kept as an additional guard, not
  replaced;
- a response recorded in the project's own records.

Until a consumer adopts the canonical path, the H7-P harness holds that
consumer's real lock (or probes it when it is package-owned) and treats a
conflict as a hard stop. Non-adoption is recorded here rather than assumed
away.

## 6. Endpoints

The wrapper takes both endpoints into account: the host canonical and
SADR locks cover controller-host mutation (veth, routes, sysctls), and the
router native/EVPN locks cover router mutation. A single host `/run` lock
alone would not cover the router, and a single router lock alone would not
cover host mutation.

## 7. Regression evidence

`test/h7/test_physical_lock.py` (`make check`): **21/21 PASS** — free
check, normal execution, owner record, failing command, host conflict
(exit 3 before the command), SADR conflict, killed-holder release, stale
record recovery, status and force-release refusal. The router-side
protocol is exercised by the physical campaigns.

## 8. Coordination record

- **edgeos-vxlan / edgeos-evpn** — **DECLINED adoption in this session**
  (2026-12-04). The D2 controller is a fixed reviewed entry point and no
  further physical mutation is planned; changing it is outside the
  current authorization. If D2 is re-authorized, the wrapper can be
  reconsidered. The D2-R11 attempt ran at 12:26:27Z and failed at
  pkg-transition because the production config was committed
  concurrently at 12:28:10Z; no second attempt is authorized. The ER-X
  is reported in **RECOVERY_REQUIRED** with the D2 armed generation and
  recovery tooling retained; the maintainer is reviewing the newer
  configuration. The wrapper now probes the D2 lock paths and fails
  closed while the D2 result is `RECOVERY_REQUIRED`.
- **edgeos-ipv6-sadr** — **ADOPTED (2026-12-04)** for the physical entry
  point. The one authorized R3 target session will be launched as
  `physical_lock.py run --project edgeos-ipv6-sadr --purpose 'R3 A-G
  target session' -- <r3-execute driver>`, so the canonical, SADR,
  router-native and EVPN locks are held for the whole session. SADR will
  re-baseline and re-check timing after this campaign's release; no R3
  run was planned in the next few hours.
- **legacyless** — no active session and the project is not in the
  controller project list, so the request could not be dispatched. Its
  configuration transactions have no lock; the wrapper cannot hold one.
  The H7-P harness therefore relies on the baseline drift detection and
  does not mutate legacyless configuration. This is recorded as a known
  gap, not an assumption of exclusion.
- **edgeos-evpn** — implemented inside edgeos-vxlan; covered by that
  request.

**SADR caveat (important).** The wrapper already holds
`/run/sadr-qualification.lock` for the whole invocation. The wrapped
driver must **not** re-acquire that file: a second `flock` on the same
file would exit 3 and self-block. `test/recovery/lock.sh` remains the
guard for unwrapped harness runs; inside the wrapper, the wrapper's SADR
hold is the guard. SADR recorded the adoption in
`docs/phase-vii-b/readiness.md` section 8.

**Release check.** The H7-P campaign released the canonical host lock,
the SADR lock, the router-native lock and the EVPN probes at the final
commit (`b115460`). `physical_lock.py status` reports
`host_lock_held=false`, owner `null`; no lock-holder processes remain.
The D2 state is **external and preserved**: `/root.dev/ixd2-rollback`
contains `result=RECOVERY_REQUIRED`, `stage=watchdog-validate`,
`restore.lock`, `tools.sha256` and `vendor-procs.baseline`. The H7-P
cleanup did not touch it. With that state present, the wrapper's `check`
now fails closed with `RECOVERY:D2-RECOVERY-REQUIRED`; a future H7-P run
must wait for the D2 owner to clear it. The current production config is
`d5dc3a0b…` (the 13:05 legacyless delta), newer than the `1076f39d…`
value referenced by the D2 watchdog log; the D2 maintainer must
re-baseline against the current configuration.

