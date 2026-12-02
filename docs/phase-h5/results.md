# H5 — physical performance results

Status: **NOT COMPLETED — NO PERFORMANCE MEASUREMENTS.** The three permitted physical
attempts were used. Every attempt stopped at the H5 baseline path precheck before any
performance traffic was generated. The final attempt restored cleanly. The H4 PASS and
all prior records remain unchanged.

Baseline HEAD: `91452a76fe1d6201bc7d88b9455417bc40d8097c`.
Final H5 execution HEAD: `1ff4336d49ff85cff51c29c81eda7ea98ca23d47`.
Frozen candidate: `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`
(19,452 bytes, unchanged).

## 1. Campaign attempts

| Attempt | Outcome | Restoration |
|---|---|---|
| 1 | Harness defect — long H5 server command corrupted by the PTY; H5 `h4j0` route not removed before the H4 teardown route check | Verified: local namespaces and ER-X staging removed; module absent; parent promiscuity 0 |
| 2 | Harness defect — baseline address still in DAD at the precheck; H4 `compare_erx` missing `shutil` import caused teardown to retain staging | Verified: local namespaces and ER-X staging removed; module absent; parent promiscuity 0 |
| 3 | Harness defect — baseline path precheck returned 100% loss before traffic | **Teardown PASS**: module absent, staging absent, no experiment namespaces, H5 chain/route absent, forwarding 1, taint 4097, parent promiscuity 0 |

All three attempts were needed to correct harness defects. The campaign limit was three
physical attempts; no fourth attempt was started. The final attempt's teardown and
independent post-run verification passed.

## 2. Exact baseline blocker

The final baseline precheck was:

```text
ip netns exec h4j1 ping -6 -c 3 -W 2 -I 2001:db8:4000::21 2001:db8:5000::11
3 packets transmitted, 0 received, 100% packet loss
```

The route lookup in `h4j1` selected:

```text
2001:db8:5000::11 via 2001:db8:4a01::1 dev h4j1s \
  src 2001:db8:4000::11
```

The probe was explicitly bound to `2001:db8:4000::21`, but the preferred route source was
`2001:db8:4000::11`, an address added to `h4j1` for the optional ER-X encapsulation
server case. The H5 baseline path was not established before traffic; the controller
aborted at the precheck. The SRv6 performance cases therefore did not run.

This is classified as a harness/configuration defect, not a kernel fault, forwarding
claim or production degradation. No packet-loss, throughput, CPU, latency, SID-cost,
VXLAN/MTU or HWNAT performance conclusion is drawn from this campaign.

## 3. Restoration and preservation

Final attempt verification:

- `srv6_core` absent; one normal insertion and removal exercised, no forced removal.
- `/tmp/h4` staging absent.
- No experiment namespaces; no H5 chain; no H5 baseline route.
- Forwarding 1; kernel taint 4097; parent promiscuity 0.
- Independent observer: 0 router/internet outages.
- H4 production invariants PASS.

The original physical H4 FAIL, the previous R3 run, the H4 PASS and the off-device H5
package are unchanged. The campaign evidence remains private at
`~/edgeos-srv6-private/h5/run`; sanitized hashes are in
[`../../manifests/h5/measurements.json`](../../manifests/h5/measurements.json).

## 4. H5 decision gate

**H5 NOT COMPLETED.** No performance measurements were collected. A new owner-authorized
campaign is required after the H5 baseline path and source-selection harness defect is
corrected. No H6 execution, persistent installation, production deployment, firmware
change, security waiver, merge, tag or release follows. The stock-core validator residual
remains unwaived.
