# 0.2.0 experimental withdrawal procedure

Status: **EXPERIMENTAL — WITHDRAW BEFORE REMOVAL.** Withdrawal is ordered:
forwarding first, then the boundary, then the module, then packages and
state. Do not remove the boundary while an owned SID or route is still
reachable.

## 1. Preconditions

- `vyatta-srv6 status --json` is available and reports the expected
  committed configuration and owned counts.
- The production configuration hash and vendor BGP listener state have
  been captured read-only.
- No external recovery marker is active. Do not touch an external
  recovery transaction (for example the edgeos-vxlan D2 state).
- An out-of-band management path exists; the local watchdog is the
  independent release path for the FRR layer.

## 2. Native static product

### 2.1 Disable the service

```text
configure
set service srv6 disabled
commit
```

The disabled flag skips configuration validation and withdraws owned
state. Confirm:

```text
show srv6 status
show srv6 routes
show srv6 sids
show srv6 firewall
```

The expected state is `health=disabled`, `disabled=1`, zero owned SIDs
and zero owned routes. The boundary may still be present until the
withdraw step; do not remove it before owned forwarding is gone.

### 2.2 Delete the subtree and withdraw

If the experiment is finished:

```text
configure
delete service srv6
commit
```

Then run the post-delete cleanup:

```sh
vyatta-srv6 withdraw
```

`withdraw` refuses while the `service srv6` configuration is enabled.
It removes owned forwarding first, then firewall rules/jumps in reverse
order, restores an owned tunnel source and removes the module only at
reference count zero.

### 2.3 Remove the module and packages

Only after withdrawal reports success and no owned state remains:

```sh
rmmod srv6_core
dpkg -r edgeos-srv6 edgeos-srv6-kmod
# or, after verifying no state/residue:
dpkg -P edgeos-srv6 edgeos-srv6-kmod
```

Package removal refuses while the module is loaded or the saved
configuration is enabled. `postrm remove` preserves
`/var/lib/edgeos-srv6`; `purge` removes it only after a verified clean
withdrawal.

### 2.4 Verify exact restoration

- `/config/config.boot` hash matches the pre-experiment value (or the
  accepted current production value).
- No `proto 99` route and no `EDGEOS-SRV6` chain/jump remains.
- `srv6_core` is not loaded.
- Vendor BGP still listens on 179; management listeners are restored.
- No experiment state under `/var/lib/edgeos-srv6` or `/run` remains.
- No firewall rule, qdisc or sysctl owned by the experiment remains.

## 3. Optional FRR integration

1. Withdraw the service SID/route before touching the boundary:
   remove the synthetic network or disable the consumer configuration,
   then force a final advertisement/withdrawal as appropriate.
2. Refresh/withdraw the owned boundary only after the SID is gone. The
   boundary controller refuses while SIDs are still installed; that
   refusal is correct.
3. Stop the consumer daemons in the safe order (bgpd, staticd, zebra,
   mgmtd) or let the local watchdog stop the instance and remove the
   runtime link/module. The watchdog must not kill vendor daemons.
4. Remove the consumer pathspace, generated config, run/libstate and
   sockets. Do not remove the shared runtime package while another
   consumer instance is running or the lifecycle lock is held.
5. If the shared runtime is being removed, verify no consumer lock or
   live record remains, then remove the runtime symlink/package. A
   package transaction must not replace files under a running instance.
6. Verify no second FRR tree, `vtysh` or daemon copy remains; verify the
   vendor BGP listener and production configuration are intact.

## 4. External state

- Do not clear, move or reconstruct an external D2 recovery marker.
- Do not restore an obsolete production configuration over an external
  change.
- If the production configuration changed during the experiment,
  preserve the current configuration and record the change; do not
  revert it as part of withdrawal unless the owner explicitly directs
  it.

## 5. Failure handling

- If withdrawal is interrupted, do not remove the module or package.
  Re-run `vyatta-srv6 status --json` and `vyatta-srv6 withdraw`.
- If residue or an interrupted journal is reported, use the reconciler's
  recovery path; do not hand-delete foreign rules or routes.
- If the boundary cannot be restored, keep forwarding withdrawn and
  escalate; do not re-enable the service.
- If the router is unmanageable, use the independent watchdog/recovery
  path and the out-of-band management channel; do not reboot as a
  recovery step while reboot persistence is unqualified.

## 6. Evidence to preserve

Keep the pre/post configuration hashes, `status --json`, `module
--json`, `firewall --json`, owned route/SID counts, vendor BGP state and
the withdrawal log. Do not rewrite historical evidence.
