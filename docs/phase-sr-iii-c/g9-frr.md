# SR-III-C FRR northbound and SID programming (G9)

## Runtime and probes

FRR 10.7.1 MIPS package on the Malta guest; zebra and staticd running; locator
MAIN `2001:db8:ffff::/48` Up. Two placements were executed:

1. `zebra.conf` carrying `segment-routing srv6 static-sids`.
2. `staticd.conf` carrying the same static SIDs (`uDT6 vrf default`, `uN`,
   `uA`).

The exact probe init and configuration are under
`manifests/sr-iii-c/evidence/frr-config/`.

## Solid finding: command ownership

zebra 10.7.1 rejects the block in `zebra.conf`:

```
ZEBRA: [SHWNK-NWT5S][EC 100663304] No such command on config line 10: static-sids
ZEBRA: [SHWNK-NWT5S][EC 100663304] No such command on config line 11: sid 2001:db8:ffff::10/128 ...
```

The `static-sids` CLI/model is staticd-side: `staticd/static_vty.c` registers
`[no] static-sids`, and `staticd/static_nb_config.c` implements the
`/frr-staticd:.../segment-routing/srv6/static-sids` nodes. Placing the block in
`zebra.conf` cannot work.

## Staticd-side probe

With the SIDs in `staticd.conf`, the SID table is still empty and no SID route
appears in the kernel. The log additionally shows:

- staticd running and announcing as ZAPI client 17
  (`client 17 says hello ... only static routes vrf=0`);
- zebra repeatedly logging
  `BE-client: msg_conn_send_msg: can't send message on closed connection` and
  `oper_walk_done` errors for
  `/frr-interface:lib/interface[name="eth0"]/state`;
- `mgmtd` absent from the process list.

The BE-client/interface-state loop is zebra's management/northbound path; the
log does not prove that the closed client is staticd itself. No post-connection
SID-install or staticd running-config output was captured. The **empty SID
table is therefore not fully root-caused**: the management/northbound runtime
is incomplete (`mgmtd` absent), and the `uDT6`/`uN`/`uA` behaviors were not
observed to install. The `uDT6`-specific VRF path was never reached.

## VRF compatibility hypothesis

`zebra/zebra_srv6.c` rejects a locator whose `vrf_id != VRF_DEFAULT` with
`EC_ZEBRA_SRV6_LOCATOR_VRF_UNSUPPORTED` ("SRv6 locator doesn't support vrf").
Staticd's SID model has a `vrf-name` leaf and the CLI accepts `vrf default`.
The target lacks `NET_L3_MASTER_DEV` and kernel VRF support. This remains a
compatibility risk, but it cannot be evaluated until the management/northbound
runtime is functional and a SID install is reached.

## A/B/C classification

- **A — existing supported configuration programs classic End.DT6:** **not
  demonstrated.** The staticd-side SID did not reach the zebra SID table in the
  probe; the management/northbound runtime is incomplete. The kernel dataplane
  itself programs End.DT6 via `ip route` (G10); FRR is not required for the
  isolated module experiment.
- **B — another FRR interface exercises the netlink encoding:** **not
  demonstrated for SID netlink.** Ordinary connected/RA routes are visible in
  zebra's RIB, but the zebra log also records generic-netlink errors, and no
  zebra-installed SID route was observed.
- **C — a narrowly scoped FRR compatibility change:** **not yet justified.**
  The immediate blocker is the management/northbound runtime (mgmtd absent /
  BE-client closed), which may be a startup/runtime issue rather than a code
  defect. A patch should only be prepared after a post-`mgmtd` SID install is
  attempted and the uDT6 default-VRF path is reached. No external FRR
  repository was modified; no patch was submitted.

## Decision

G9 is **BLOCKED** at the FRR management/northbound/staticd path. This is an
FRR control-plane qualification gap, not a kernel-module dataplane defect, and
it does not block the isolated kernel module-loading experiment.
