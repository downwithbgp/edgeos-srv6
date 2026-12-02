# H5 design — physical performance characterization

Status: **OFF-DEVICE DESIGN.** The campaign becomes executable only after the consolidated
owner confirmation and a successful preflight.

## 1. Architecture

Reuse the H4 physical topology and the corrected lifecycle controller:

- ER-X: `vxlan900` underlay, experiment namespaces `h4e1`, `h4e2`, `h4decoy`, `h4u`,
  SIDs `2001:db8:9001:100::1/::2/::3`, services `2001:db8:4000::11/::12/::13/::99`.
- Jayne: `h4j0` macvlan private attach on `vxlan900c`, service namespaces `h4j1`,
  `h4j2`, `h4decoy`, experiment SIDs `2001:db8:9001:200::1/::2/::3`.
- The correct H4 harness (`test/h4/h4-legacy.sh`, SHA-256 `fc2ac3c3…`) remains unchanged.
- H5 adds only a separate `H5_BOUNDARY` chain and H5-specific routes/addresses on top of
  the H4 topology. The H4 boundary chain and saved rule set are untouched.
- Traffic generation: `iperf3 3.6` on the ER-X and Jayne, JSON output on both sides.
  External generator on Jayne for the main forwarding cases. The ER-X-local encapsulation
  case is labelled as a generator-limited measurement.

## 2. Native IPv6 baseline

The baseline is an independent experiment, not a layer over the H4 service state. The
previous `2001:db8:4000::/64`-based baseline is preserved only as a negative record.

- ER-X receiver namespace `h5e1` on veth `h5e1s`/`h5e1i` (ER-X main namespace):
  `2001:db8:5000::11/128`, link `2001:db8:5e01::/64`, all addresses `nodad`;
  main-table route `2001:db8:5000::11/128 dev h5e1i proto 98`.
- Jayne client namespace `h5j1` on veth `h5j1s`/`h5j1i` (inside `h4j0`):
  `2001:db8:5001::21/128`, link `2001:db8:5a01::/64`, all addresses `nodad`;
  route `2001:db8:5000::11/128 via 2001:db8:5a01::1`.
- ER-X main-table native reverse route
  `2001:db8:5001::21/128 via <Jayne underlay> dev vxlan900 proto 98`.
- Jayne `h4j0` routes `2001:db8:5000::11/128 via <ER-X underlay> dev h4j0u proto 98`
  and `2001:db8:5001::21/128 dev h5j1i proto 98`.
- Separate `H5_BOUNDARY` (mangle `PREROUTING`) and `H5_INNER` (filter `FORWARD`)
  chains are inserted first on both hosts and are pinned to the exact inner
  source/destination pair:
  - request `2001:db8:5001::21 -> 2001:db8:5000::11`;
  - reply `2001:db8:5000::11 -> 2001:db8:5001::21`.

  They `ACCEPT` only those two tuples and `RETURN` everything else to the H4 chains. The
  H4 boundary/inner chains and the H4 service prefix are untouched.
- DAD is disabled on the new veths before link-up; the controller polls for `preferred`
  addresses and ND reachability before probing.
- The baseline reuses the same physical VXLAN underlay and macvlan path as the SRv6 cases,
  but not the H4 service addresses, SIDs or SRv6 routes.

### 2.1 Root cause of the retired baseline

The previous baseline reused `h4j1`/`h4e1` and `2001:db8:4000::/64`. Its ER-X `H5_BOUNDARY`
allow rule matched the *underlay* source (`<Jayne underlay>`) rather than the inner source
`2001:db8:4000::21`, so the request fell through to the H4 `2001:db8::/32` documentation
drop. `H4_INNER` had a second underlay catch-all drop, and a reply to `2001:db8:4000::21`
selected the H4 `2001:db8:4000::21/128 encap seg6` route instead of a native route. The old
"preferred source" diagnostic was misleading: the probe source on the wire was correct.
The off-device reproduction and physical trace requirements are recorded in
[`../../docs/phase-h5/baseline-root-cause.md`](../../docs/phase-h5/baseline-root-cause.md).

There is no plain non-VXLAN path in the authorized topology. Absolute results are therefore
VXLAN-constrained; the plain IPv6 over VXLAN baseline is the comparison point for SRv6
processing overhead.

## 3. Case matrix

| Case | Path | Server | Client | Traffic |
|---|---|---|---|---|
| `ipv6-vxlan` | Plain IPv6 over VXLAN | `h4e1` `2001:db8:5000::11` | `h4j1` external | UDP matrix, TCP, latency |
| `srv6-end-dt6-sid1` | SRv6 H.Encaps on Jayne → ER-X SID1 End.DT6 | `h4e1` `2001:db8:4000::11` | `h4j1` external | UDP matrix, TCP, latency |
| `srv6-end-x-multiseg` | SRv6 `SIDX,SID1` → End.X + End.DT6 | `h4e1` `2001:db8:4000::13` | `h4j1` external | UDP matrix |
| `srv6-end-dt6-sid3` | SRv6 SID3 End.DT6 | `h4e2` `2001:db8:4000::12` | `h4j2` external | UDP representative |
| `srv6-erx-encap` | ER-X H.Encaps → Jayne JSID1 End.DT6 | `h4j1` `2001:db8:4000::11` | `h4e2` ER-X-local | UDP representative, generator-limited |

Bidirectional measurements use `iperf3 -R` for the baseline and SID1 End.DT6 cases.
The multi-segment and SID3 cases are unidirectional unless time allows a reverse run.

## 4. Traffic matrix and acceptance

- UDP offered rates: 10, 50, 100, 200, 400 Mbit/s per flow.
- UDP payload sizes: 64, 256, 512, 1024, 1280 bytes.
- Warm-up: 3 s (`iperf3 -O 3`); measurement: 10 s; repetitions: 2 per point, 3 at the
  loss knee. TCP: 10 s, 1 repetition per direction.
- Latency: 20 ICMPv6 probes per path, sequential, with a 1 s interval.
- Maximum case wall time: 30 s; maximum offered load: 400 Mbit/s; maximum rate cap:
  100,000 pps.
- A point is valid when the client and server JSON are complete, no safety stop was
  triggered, and the router remained responsive.
- Maximum sustainable rate: highest offered rate with UDP loss ≤ 1% over the measurement
  interval. Loss onset is the first rate with loss > 1%. A point with loss > 2% stops
  further increases for that case.
- Stop increasing load immediately on sustained loss, CPU saturation with management
  degradation, resource warning/abort, queue growth, kernel diagnostics or watchdog.
- High CPU during a benchmark is recorded, not automatically a failure. Production
  responsiveness and recovery capability remain protected.

## 5. Campaign limits

| Limit | Value |
|---|---|
| Campaign duration | Agreed maintenance window; the absolute UTC deadline is supplied before execution |
| Restoration reserve | 10 minutes before the campaign deadline |
| Physical attempts | Time-bounded; no fixed count. Each controller invocation is one attempt |
| Retry authority | Only understood harness/measurement defects with verified restoration, off-device regression and unchanged scope; never repeat an unchanged failing configuration |
| No-retry conditions | Kernel fault, unexplained forwarding defect, production degradation, unsafe cleanup, watchdog emergency |
| Tracked cycles | Physical setup cycles, module insertion cycles and actual performance-exposure seconds, recorded separately |
| Exclusive lock | `~/edgeos-srv6-private/h5/campaign.lock` (`flock -n`) shared with other ER-X work |
| Maximum offered load | 400 Mbit/s, 100,000 pps |
| Case watchdog | 30 s client timeout, 45 s server lifetime |
| Restoration deadline | Complete teardown within 10 minutes of the last case or campaign stop |

## 6. Controller and lifecycle

`scripts/h5/run-campaign.py` imports the corrected H4 controller and reuses:

1. private SSH session, authoritative staged harness path and staging verification;
2. starting, pre-staging, pre-mutation and pre-insertion resource gates;
3. H4 pre-invariants, one normal `insmod`, H4 harness setup/check;
4. per-family H5 setup: the dedicated native baseline first, then the SRv6 cases; each
   family is removed before the next family is staged where the campaign schedule allows;
5. H5 cleanup, H4 post-invariants, evidence collection and the corrected fail-closed
   teardown (`mod.cleanup_all()`), including staging retention on failure and no forced
   module removal.

H5 adds only `H5_BOUNDARY` (mangle `PREROUTING`) and `H5_INNER` (filter `FORWARD`) chains,
inserted before the H4 chains and removed before H4 teardown. The H4 chains, the H4 service
prefix and the H4 routes are not edited. The baseline uses dedicated `h5e1`/`h5j1`
namespaces and `2001:db8:5000::/64`/`2001:db8:5001::/64`; it does not reuse `h4j1`/`h4e1`
or the `2001:db8:4000::/64` service state.

Before any benchmark traffic the controller:

- polls the experiment-owned addresses until they are `preferred` (no `tentative` or
  `dadfailed`) and the next hop is reachable;
- verifies the source-aware route with
  `ip -6 route get <dst> from <src>` and requires the expected `src`/`dev`;
- sends real ICMPv6, UDP and TCP traffic in both directions; a route lookup alone is not
  accepted as connectivity.

The controller refuses to stage over retained state, holds the exclusive lock for the
whole attempt, checks the campaign/restoration deadlines before each case, and aborts to
teardown on any safety condition. If H5 cleanup fails, the H4 teardown is not run and the
staging is retained for recovery. A physical attempt is a single controller invocation; a
permitted retry is a new invocation after the off-device fix and restoration check.

`scripts/h5/local-rehearsal.py` runs the same H5 setup, precheck, case, collection and
cleanup functions against a disposable local namespace topology. It exercises the
baseline delivery, a short measurement, the case transition and both the normal and
failure-path cleanup without touching the physical router.

## 7. Measurements

Per case, before and after the traffic interval:

- `iperf3` client and server JSON: offered/received Mbit/s, PPS, loss, jitter, TCP bytes.
- `/proc/stat`: per-CPU user/system/idle/iowait/softirq/irq deltas.
- `/proc/softirqs`: NET_RX/NET_TX deltas per CPU.
- `/proc/interrupts`: Ethernet interrupt deltas per CPU.
- `/proc/net/dev` and `/sys/class/net/vxlan900/statistics`: packets/bytes/errors/drops
  for the underlay and physical interfaces.
- `/proc/meminfo`, `/proc/vmstat`, `/proc/modules`: MemAvailable, Shmem, Slab,
  SUnreclaim, oom_kill, allocstall, direct reclaim/steal, module references.
- Thermal: `/sys/class/thermal` if present; otherwise `UNAVAILABLE`.
- HWNAT/offload diagnostics: read-only module/proc/dmesg discovery; otherwise
  `NOT_TESTED`.

Derived:

- received Mbit/s and PPS; loss percent; jitter;
- per-core and aggregate CPU utilization; softirq share;
- CPU microseconds per forwarded packet and per Mbit/s;
- incremental SID cost (End.DT6 vs End.X + End.DT6);
- VXLAN/MTU effects from the packet-size series;
- repeatability (min/median/max across repetitions);
- maximum sustainable rate and loss onset per path/size.

## 8. Analysis and publication

- `scripts/h5/analyze.py` parses the per-case JSON, writes
  `manifests/h5/measurements.csv` and `manifests/h5/measurements.json`, and generates SVG
  curves under `docs/phase-h5/plots/`.
- `docs/phase-h5/methodology.md`, `results.md` and `limitations.md` record the method,
  measured findings, uncertainty, HWNAT result and generator limits.
- Private addresses and raw captures remain on Jayne. Publication-safe records contain
  case identifiers, path labels, packet sizes, rates, counters and sanitized results.
- No RFC-compliant benchmarking claim is made unless the methodology actually supports it.

## 9. Decision gate

H5 completes within the approved campaign. The H5 decision gate reports exact HEADs,
methodology, measured results, resource observations, bottleneck analysis, HWNAT
findings, production invariants, teardown results and limitations. No H6, persistent
installation, production SRv6 deployment, firmware change, security waiver, merge, tag or
release follows.
