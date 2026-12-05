# H4-R3 design

Status: **OFF-DEVICE CORRECTION. NO PHYSICAL EXECUTION AUTHORIZED.**

## 1. EdgeOS-compatible bounded ICMPv6

### 1.1 Root cause of the H4-A failure

The shipped EdgeOS userspace has `/bin/ping6 -> ping` (iputils-s20161105), which supports
`-c`, `-I`, `-w` and `-W`. The root login shell (`/bin/bash` for root) defines
`ping6` as an alias to `_vyatta_op_run ping6`; the alias parses the command as a Vyatta
op-mode request, rejects `-W` and prints `Invalid command` before any packet is sent.
The physical adapter invoked the alias, not the binary. The reverse H4-A direction and
H4-B through H4-G prove the underlay itself was operational.

### 1.2 Corrected invocation

- Use the absolute binary `/bin/ping6` (or `/bin/ping -6`), never the bare `ping6` alias.
- Preserve the destination and explicit interface selection:
  `/bin/ping6 -I <underlay> -c <count> -W <per-packet-timeout> <destination>`.
- Bound the whole process with the qualified external timeout mechanism. The EdgeOS
  BusyBox lacks the `timeout` applet, so the static Malta BusyBox `timeout` applet (the
  H3-qualified userspace tool) is staged and invoked explicitly.
- Classify outcomes distinctly:
  - `DELIVERED` — all requested Echo Replies received, exit 0.
  - `NO_REPLY` / `PARTIAL` — the binary ran but did not receive every reply; exit 1.
  - `INVOCATION_FAILURE` — command/option/alias failure before transmission; exit 2.
  - `TIMEOUT` — the external process bound expired; exit 3.
  - `COLLECTOR_FAILURE` — missing output or an unclassifiable result; exit 4.
- Emit a stable `H4_PING6 <CLASS> ...` line and preserve the raw output.

`test/h4/h4-ping6` implements this contract. The exact EdgeOS `/bin/ping` and
`/bin/ping6` are staged into the H4 runtime (with their `libcap`, `libidn`, `libnettle`,
`libresolv`, `libm`, `libc` dependencies) so the Malta regression exercises the same
iputils implementation. The static BusyBox `timeout` is staged as the external bound.

### 1.3 Physical-command audit

Every physical command is re-checked against the actual EdgeOS utilities: `ip`
(ss171113), `ip6tables` (xtables-multi 1.4.21), `ping`/`ping6` (iputils-s20161105),
`sh`/`bash`, BusyBox applets (`ps`, `df`, `awk`, `grep`, `sha256sum`, `tar`), `sudo`,
`insmod`/`rmmod`, and the staged static MIPS tools. Full paths are used where a shell
alias or a different BusyBox implementation could change semantics. The controller's
command rewrites are covered by the session-parser tests.

## 2. Physical execution controller and parser

`scripts/h4/physical_session.py` provides:

- a persistent root SSH session with a reader thread;
- a unique command marker and an exit-status echo;
- CRLF normalization before matching;
- line-anchored token matching so the shell's echoed command line cannot satisfy a
  result check;
- explicit `command`/`marker`/output framing and timeout handling;
- a `guest()`-compatible interface used by the committed rehearsal driver.

`scripts/h4/run-physical.py` binds that session to the committed driver (the same
checkpoint functions, receiver readiness logic, counters and teardown order) and applies
the checkpoint and resource enforcement described below. It refuses to execute unless the
owner-authorization guard is present; R3 does not run it.

Regression tests under `scripts/h4/test_physical_session.py` cover the echoed-token and
CRLF defects, marker parsing, timeout/collector failures and command rewriting.

## 3. Mandatory checkpoint enforcement

The rehearsal driver gains `checkpoint_run(name, fn)`:

1. Apply the pre-checkpoint resource gate.
2. Snapshot the result list.
3. Run the checkpoint.
4. Apply the post-checkpoint resource gate.
5. If any new result is `FAIL`, raise `CheckpointFailure` after recording the failing
   assertion names.
6. Classified `OBSERVED` / `NOT_QUALIFIED` results do not raise.

The main loop catches `CheckpointFailure`, sets `ABORTED`, logs
`H4_ABORTED checkpoint=H4-<name>`, and breaks before the next checkpoint. The `finally`
cleanup runs the qualified fail-closed teardown; the harness retains the boundary on any
teardown failure. `--inject-mandatory <checkpoint>` records a mandatory failure at the
named checkpoint for the off-device abort regression; the log must show no
`H4_CHECKPOINT_START` for a later checkpoint.

## 4. Resource policy and gates

`manifests/h4-r3/resource-policy.json` defines:

| Phase | MemAvailable | rootfs free | `/tmp` free | load |
|---|---|---|---|---|
| starting | ≥ 96 MB | ≥ 100 MB | ≥ 64 MB | < 6 |
| pre-mutation readiness | ≥ 96 MB | ≥ 100 MB | ≥ 64 MB | < 6 |
| runtime warning | < 128 MB | < 120 MB | < 80 MB | ≥ 4 |
| runtime abort | < 96 MB | < 100 MB | < 64 MB | ≥ 6 |
| post-teardown recovery | ≥ 96 MB | ≥ 100 MB | ≥ 64 MB | < 6 |

The abort values are the existing approved H3 floors; the warning values are explicit
headroom above them. The policy is not a retrospective redefinition of the failed run.

`h4-legacy.sh` exposes a read-only `resource` command that reports
`H4_RESOURCE mem_available_kb=... rootfs_free_kb=... tmp_free_kb=... load=...`, and a
`resource-gate` command that evaluates a phase and prints `H4_RESOURCE_GATE <PASS|FAIL>`.
`H4_RESOURCE_FAIL=<phase>` injects a controlled violation in the disposable environment.
The driver/controller enforces the gate before and after every checkpoint and after
teardown; a failed gate prevents the next checkpoint. The post-teardown check runs after
the experiment's own staging/tmpfs is removed.

## 5. Memory analysis

The existing physical evidence is analyzed without new physical measurement:

- `resources.log` samples every 10 s and records load, `free`, `df`, taint, module
  presence, BGP and VXLAN state.
- `dmesg.log` records the kernel/interface events.
- `observer.log` records 2 s production reachability.
- `physical-stdout.log` records the command/checkpoint sequence.
- The ER-X invariant captures record the pre/post production state.

Measured values are reported with their timestamps. Measurements the evidence does not
contain (per-process RSS, slab, socket buffers, exact per-checkpoint boundaries) are
classified **unavailable**, not reconstructed. The measured `/tmp` growth is attributed to
the staging runtime (`ip`/`ip6tables`/`ping` + libs), the static tools and the capture
files; the remaining difference is left unattributed. No leak is claimed.

## 6. Boundary observations

The R3 boundary analysis compares the physical G records with the R2 reference records for
the two raw-injection cases, Destination Options and Hop-by-Hop. For each it records the
transmitted frame, expected behavior, boundary rule/counter, disposition, callback
execution, delivery, reference behavior and physical behavior. Differences are classified
as implementation, injector, harness or unresolved security-relevant; observations are not
promoted to security PASS. The stock-core residual remains unwaived.

## 7. Regression and review

The corrected rehearsal runs twice from clean environments with the exact EdgeOS ping
binary and the external timeout. The regression also runs:

- the injected mandatory H4-A abort (no B–G execution),
- the injected runtime resource abort (no subsequent checkpoint),
- the existing abort, preserve, partial-setup, route-removal, sysctl-restoration,
  boundary-set-mismatch and module-drain drills.

An independent review covers the physical execution controller, resource requirements,
evidence classification and cleanup. Blocking findings are resolved before publication.

## 8. Requalification

The original physical execution is immutable and FAIL. R3 prepares one corrected full H4
execution in a new owner-authorized window; it does not splice the physical B–G results
with a new H4-A result. The package states the exact execution commit, candidate identity,
changes from the previous run, approved mutations, starting/runtime resource requirements,
abort behavior, remaining security limitations and required owner confirmations.
