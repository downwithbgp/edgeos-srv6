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

## 2. Baseline path

A plain IPv6 over VXLAN baseline is added without SRv6:

- ER-X `h4e1` receiver address `2001:db8:5000::11/128`.
- ER-X main-table route `2001:db8:5000::11/128 dev h4e1i`.
- Jayne `h4j1` route `2001:db8:5000::11/128 via 2001:db8:4a01::1`.
- Jayne `h4j0` route `2001:db8:5000::11/128 via <ER-X underlay> dev h4j0u`.
- Separate `H5_BOUNDARY` mangle chains accept only the H5 baseline flow and then
  `RETURN` to the H4 boundary. The H5 chains are removed before H4 teardown.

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
| Campaign duration | 120 minutes from confirmation |
| Restoration reserve | 10 minutes before the campaign deadline |
| Maximum physical attempts | 3, including the initial attempt |
| Retry authority | Only understood harness/measurement defects with verified restoration, off-device regression and unchanged scope |
| No-retry conditions | Kernel fault, unexplained forwarding defect, production degradation, unsafe cleanup, watchdog emergency |
| Exclusive lock | `~/edgeos-srv6-private/h5/campaign.lock` (`flock -n`) shared with other ER-X work |
| Maximum offered load | 400 Mbit/s, 100,000 pps |
| Case watchdog | 30 s client timeout, 45 s server lifetime |
| Restoration deadline | Complete teardown within 10 minutes of the last case or campaign stop |

## 6. Controller and lifecycle

`scripts/h5/run-campaign.py` imports the corrected H4 controller and reuses:

1. private SSH session, authoritative staged harness path and staging verification;
2. starting, pre-staging, pre-mutation and pre-insertion resource gates;
3. H4 pre-invariants, one normal `insmod`, H4 harness setup/check;
4. H5 route/boundary setup and benchmark cases;
5. H5 cleanup, H4 post-invariants, evidence collection and the corrected fail-closed
   teardown (`mod.cleanup_all()`), including staging retention on failure and no forced
   module removal.

The controller refuses to stage over retained state, holds the exclusive lock for the
whole attempt, checks the campaign/restoration deadlines before each case, and aborts to
teardown on any safety condition. A physical attempt is a single controller invocation;
a permitted retry is a new invocation after the off-device fix and restoration check.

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
