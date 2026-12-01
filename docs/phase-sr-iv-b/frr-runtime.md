# SR-IV-B FRR management runtime

Status: **PASS for the ordinary static route.** The FRR 10.7.1 management path now runs
with mgmtd, zebra, staticd and vtysh, and a vtysh-configured static route reaches the
kernel RIB.

## Startup recipe

The runtime uses the package's `/run/edgeos-frr` localstatedir. The run directories and
`/var/tmp/frr` must exist first.

1. **mgmtd first**:
   `mgmtd -d -i /run/edgeos-frr/mgmtd.pid --log file:/tmp/mgmtd.log --log-level debug -u root -g root`
2. **zebra**:
   `zebra -f /etc/frr/zebra.conf -d -i /run/edgeos-frr/zebra.pid -z /run/edgeos-frr/zserv.api --log file:/tmp/zebra.log --log-level debug -u root -g root`
3. **staticd**:
   `staticd -d -i /run/edgeos-frr/staticd.pid -z /run/edgeos-frr/zserv.api --log file:/tmp/staticd.log --log-level debug -u root -g root`

`staticd` in this build has **no `-f/--config_file` option**; passing it fails with
`invalid option -- 'f'`. Its configuration comes through mgmtd/vtysh. The per-daemon config
files are read by mgmtd from the compiled sysconfdir
(`/usr/lib/edgeos-frr/10.7.1/etc/frr/`). `vtysh` uses the integrated datastore and
`vtysh.conf` carries `service integrated-vtysh-config`.

## Evidence

- mgmtd log: `zebra registers with mgmtd (client-id: 1)` and
  `staticd registers with mgmtd (client-id: 2)`.
- `vtysh -c 'configure terminal' -c 'ip route 192.0.2.0/24 10.0.2.2' -c 'end'` was
  accepted.
- `show running-config` contains `ip route 192.0.2.0/24 10.0.2.2` alongside the zebra and
  staticd hostnames.
- `show ip route` reports `S>* 192.0.2.0/24 [1/0] via 10.0.2.2, eth0`.
- The kernel RIB contains
  `192.0.2.0/24 via 10.0.2.2 dev eth0 proto 196 metric 20`.

The ordinary static route therefore traversed vtysh → mgmtd → staticd → zebra → kernel.

Recipe: [`evidence/frr-runtime/init`](../../manifests/sr-iv-b/evidence/frr-runtime/init).
Full log: [`frr-runtime.log`](../../manifests/sr-iv-b/evidence/frr-runtime.log).

The runtime root and the run are reproducible with
[`scripts/sr-iv-b/build-malta-frr-runtime.sh`](../../scripts/sr-iv-b/build-malta-frr-runtime.sh)
and [`scripts/sr-iv-b/run-malta-frr-runtime.sh`](../../scripts/sr-iv-b/run-malta-frr-runtime.sh);
the inputs are the vendor FRR root, the Malta kernel and `srv6_core.ko`, the static MIPS
BusyBox/ip, and the committed `evidence/frr-runtime/` configs and init.

## Caveats

- `vtysh -c 'show version'` printed the build/usage line in this minimal build; it was not
  used as a gate. The running-config and route queries succeeded.
- Some daemons logged `Unable to set log file: /tmp/...` despite the `--log file:` option;
  logging was partially unavailable, but the management and dataplane transactions
  succeeded. `/var/tmp/frr` must exist for the intended log path.
- zebra logs non-fatal 4.14 netlink limitations (`RTNLGRP_TUNNEL`, `RTNLGRP_BRVLAN`,
  `RTM_NEWLINK`) and disables MPLS; it still installs the static route.
- This is an isolated Malta MIPS reference runtime, not MT7621 hardware and not the
  production router.
- FRR is not a prerequisite for the isolated H2 module-insertion experiment.

## Next

B3 can now attempt SRv6 locator/SID configuration through the working vtysh/mgmtd runtime.
