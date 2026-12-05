# SR-IV FRR SID programming

Status: **BLOCKED.** C3 depends on C1 (management runtime) and C2 (qualified SID anchor);
neither prerequisite is complete.

## Prior evidence (SR-III-C G9)

- zebra 10.7.1 rejects `static-sids` in `zebra.conf` (`EC 100663304 No such command`); the
  static-SID model is staticd-side.
- With the SID block in `staticd.conf`, the SID table remained empty and no SID route was
  observed in the kernel.
- staticd announced as ZAPI client 17; zebra logged a closed `BE-client` and interface-state
  operational errors; `mgmtd` was absent.
- The empty SID table was not fully root-caused at the time.

## SR-IV root-cause contribution

C1 shows that `mgmtd` is shipped and was simply not started by the probe. That removes one
confounder from the prior G9 observation, but it does not establish a working management
runtime: mgmtd has not been started, zebra has not been shown to connect to it, and a
northbound transaction has not been committed.

C2 shows that the dummy anchor is available in the vendor configuration but has not been
tested on 4.14.54. Loopback is incompatible (route promoted to unreachable); Ethernet works
but changes the deployment model; veth works only in the lab.

## What was not produced

- No locator/SID configuration through a working management runtime.
- No northbound transaction trace, ZAPI signalling trace or Zebra RIB/dataplane queue
  inspection.
- No captured rtnetlink request/acknowledgment for a SID route.
- No installed SID action/table/device verification.
- No actual SRv6 packet forwarding through an FRR-installed SID.
- No withdrawal, replacement, daemon-restart or stale-state reconciliation test.
- No End.DT6 vs terminal uDT6 resolution.

## Patch decision

No local FRR compatibility patch was prepared or applied. A patch is considered only after
C1 and C2 are complete and the full failure path (northbound, ZAPI, rtnetlink, kernel
encoding) is captured. No external FRR repository was modified and nothing was submitted
upstream.

## Next steps

1. Establish the C1 runtime with mgmtd first, then zebra and staticd; prove an ordinary
   static route through the datastore and dataplane.
2. Qualify the dummy anchor on 4.14.54 (unicast retention, End.DT6 forwarding, state
   change, deletion, namespace teardown, route recovery).
3. Configure the locator and SID through the working runtime; capture northbound, ZAPI and
   rtnetlink evidence; verify the installed action/table/device and actual forwarding.
4. Only then decide whether a narrowly scoped local FRR patch is needed.

FRR is not a prerequisite for the isolated module-loading experiment, and H2 does not
depend on C3.
