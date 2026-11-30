# SR-III-C FRR northbound and SID programming (G9)

## Runtime

FRR 10.7.1 MIPS package on the Malta guest, zebra and staticd running, locator
MAIN `2001:db8:ffff::/48` Up. Two configurations were executed on the same
runtime:

1. `zebra.conf` carrying `segment-routing srv6 static-sids` (the SR-III-C probe).
2. `staticd.conf` carrying the same static SIDs (the SR-III-B placement).

## Exact failures and source locations

**zebra cannot parse static-sids.** With the block in `zebra.conf`:

```
ZEBRA: [SHWNK-NWT5S][EC 100663304] No such command on config line 10: static-sids
ZEBRA: [SHWNK-NWT5S][EC 100663304] No such command on config line 11: sid 2001:db8:ffff::10/128 ...
```

The command is a staticd northbound/CLI item: `staticd/static_vty.c` registers
`[no] static-sids` and the SID/behavior/vrf-name nodes; `staticd/static_nb_config.c`
implements the `/frr-staticd:staticd/.../segment-routing/srv6/static-sids` model.
It is not a zebra command, so placing it in `zebra.conf` cannot work.

**staticd's northbound BE connection is closed.** With the SIDs in
`staticd.conf` the SID table remains empty and zebra loops:

```
ZEBRA: [YKHB9-ND03T] BE-client: msg_conn_send_msg: can't send message on closed connection
ZEBRA: [GK6BW-E28RD] NB_OP_CHANGE: oper_walk_done: ERROR: Error sending notification message for path: /frr-interface:lib/interface[name="eth0"]/state
ZEBRA: [X0ASY-1BHSQ] NB_OP_CHANGE: oper_walk_done: ERROR: Error notifying for datastore path: /frr-interface:lib/interface[name="eth0"]/state: generic error
```

The BE-client send is in `lib/mgmt_be_client.c` / `lib/mgmt_msg.c`
(`msg_conn_send_msg`); the operational walk is in `lib/northbound.c`
(`oper_walk_done`). The failing path is the interface operational state
(`/frr-interface:lib/interface[name="eth0"]/state`), not the SRv6 SID path.
Staticd is running but its northbound client connection is not usable, so the
SID configuration is never pushed to zebra. No SID appears in
`show segment-routing srv6 sid`, and no SID route appears in the kernel.

**All behaviors are affected.** The probe configured `uDT6 vrf default`, `uN`
and `uA` SIDs; none appeared. The failure is therefore **not specific to
uDT6/VRF**; the northbound BE connection closes before the behavior-specific
path is reached.

## VRF compatibility hypothesis

`zebra/zebra_srv6.c` explicitly rejects a locator whose `vrf_id != VRF_DEFAULT`
with `EC_ZEBRA_SRV6_LOCATOR_VRF_UNSUPPORTED` ("SRv6 locator doesn't support
vrf"). Staticd's SID model has a `vrf-name` leaf and the CLI accepts `vrf
default`. The target lacks `NET_L3_MASTER_DEV` and kernel VRF support. That
remains a genuine compatibility risk for a VRF-scoped uDT6 install, but it
cannot be evaluated on this runtime until the staticd↔zebra northbound
connection is functional.

## A/B/C classification

- **A — existing supported configuration programs classic End.DT6:** **not
  demonstrated.** The static SID northbound does not complete; the failure is
  in the BE-client/operational-notification path, before SID allocation or
  netlink encoding. The kernel dataplane itself can program End.DT6, as G10
  proved with `ip route`; FRR is not required for the isolated module
  experiment.
- **B — another FRR interface exercises the netlink encoding:** **partial.**
  Ordinary zebra netlink works (connected/default routes are present in the
  kernel), but the SID-specific seg6local encoding is not exercised because the
  SID never reaches the dataplane queue.
- **C — a narrowly scoped FRR compatibility change:** **not yet justified.**
  The immediate blocker is the northbound BE-client connection and the
  interface-state operational notification, which may be a runtime/startup
  issue rather than a code defect. A FRR patch should only be prepared after
  that connection is restored and a uDT6 default-VRF install is shown to fail
  for the missing VRF/L3-master support. No external FRR repository was
  modified; no patch was submitted.

## Decision

G9 is **BLOCKED** at the FRR northbound/staticd path with the exact errors
above. This is an FRR control-plane qualification gap, not a kernel-module
dataplane defect, and it does not block the isolated kernel module-loading
experiment. The stock-core security residual remains unwaived.
