# SR-IV FRR 10.7.1 management runtime

Status: **BLOCKED.** Root cause of the absent `mgmtd` process identified; a functional
zebra + mgmtd + staticd runtime and an ordinary static route were not established in SR-IV.

## Root cause: mgmtd was never started by the probe

`mgmtd` is **shipped** in the exact FRR 10.7.1 runtime:

- payload: `bin/mgmtd`, SHA-256 `b490836d99a2d0bbe4eb04d58044c51b5aca43a414e1f4d879f9405361aba56b`, mode 755;
- package path: `usr/lib/edgeos-frr/10.7.1/bin/mgmtd`;
- runtime manifest: `daemons=mgmtd,zebra,bgpd,staticd`,
  `management-executables=vtysh,mgmtd`.

The SR-III-C probe init (`manifests/sr-iii-c/evidence/frr-config/init`) created the run
directories and started only `zebra` and `staticd`. It never started `mgmtd`. Therefore
the prior “mgmtd absent” observation is a **harness omission**, not a missing-binary or
packaging defect. No FRR source change is justified by this finding.

## Required runtime structure (not yet exercised)

The runtime manifest specifies:

| Item | Value |
|---|---|
| Runtime prefix | `/usr/lib/edgeos-frr/10.7.1` |
| Configuration directory | `/usr/lib/edgeos-frr/10.7.1/etc/frr` |
| Run directory | `/run/edgeos-frr` |
| Pathspace run directory | `/run/edgeos-frr/frr` |
| Pathspace state directory | `/run/edgeos-frr/lib/frr` |
| ZAPI socket (probe) | `/run/frr/zserv.api` |
| Daemons | mgmtd, zebra, bgpd, staticd |
| Service units / auto-start | none; daemons must be started explicitly |

Minimum startup order to test:

1. create the run and pathspace directories with root ownership;
2. start `mgmtd` first with a coherent management configuration and socket/pathspace;
3. start `zebra` with the integrated configuration and ZAPI socket;
4. start `staticd` as the static-route northbound client;
5. verify `vtysh` can reach the daemons and that a northbound transaction is committed to
   the running datastore;
6. configure one ordinary IPv4/IPv6 static route, confirm it appears in `show
   running-config` and in the kernel RIB;
7. only then proceed to SRv6 locator/SID configuration.

The exact mgmtd socket/pathspace flags were not established from the live runtime in SR-IV;
they must be read from the shipped runtime documentation or the mgmtd `--help` output before
the startup recipe is finalized.

## What was not done

- No functional zebra + mgmtd + staticd runtime.
- No verified management connection or northbound transaction.
- No datastore-commit proof.
- No ordinary static route through the full management and dataplane path.
- No SRv6 configuration or SID programming (see C3).

This is an FRR control-plane qualification gap, not a kernel-module dataplane defect. It
does not change the H2 insertion experiment, which does not enable FRR.
