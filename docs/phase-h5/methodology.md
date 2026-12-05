# H5 methodology

## 1. Topology and isolation

The H5 campaign reuses the H4-qualified physical topology:

- ER-X underlay `vxlan900` (VNI 900) and experiment namespaces `h4e1`, `h4e2`,
  `h4decoy`, `h4u`.
- Jayne underlay `vxlan900c` and experiment namespaces `h4j0`, `h4j1`, `h4j2`,
  `h4decoy`.
- The H4 harness (`test/h4/h4-legacy.sh`) and its `H4_BOUNDARY`/`H4_INNER` chains are
  unchanged. H5 adds only a separate `H5_BOUNDARY` mangle chain, H5 routes/addresses and
  the target's own `iperf3`.

The plain IPv6 baseline is an H5-only experiment path: `2001:db8:5000::11` on the ER-X
`h4e1` receiver, with H5 routes on the ER-X and Jayne and an H5 boundary exception that
`ACCEPT`s only that flow before returning to the H4 boundary.

## 2. Case matrix

| Case family | Path | Generator |
|---|---|---|
| `ipv6-vxlan` | Plain IPv6 over VXLAN | External Jayne `h4j1` |
| `srv6-end-dt6-sid1` | Jayne H.Encaps → ER-X SID1 End.DT6 → `h4e1` | External Jayne `h4j1` |
| `srv6-end-x-multiseg` | Jayne H.Encaps `SIDX,SID1` → ER-X End.X + End.DT6 | External Jayne `h4j1` |
| `srv6-end-dt6-sid3` | Jayne H.Encaps → ER-X SID3 End.DT6 → `h4e2` | External Jayne `h4j2` |
| `srv6-erx-encap` | ER-X H.Encaps → Jayne JSID1 End.DT6 | ER-X-local `h4e2` (generator-limited) |
| `srv6-end` | ER-X End action → SID1 End.DT6 | External Jayne `h4j1` (optional) |
| `srv6-end-dt6-sid1-reverse` | ER-X → Jayne reverse path | External Jayne `h4j1` (`iperf3 -R`) |
| TCP / latency | Baseline and SRv6 | External Jayne `h4j1` |

## 3. Traffic matrix

- UDP payload sizes: 64, 512, 1280 bytes.
- UDP offered rates: 10, 50, 100, 200, 400 Mbit/s per flow.
- Warm-up 3 s (`iperf3 -O 3`); measurement 10 s; repetitions 2 per point.
- TCP: 10 s, one repetition per case.
- Latency: 20 ICMPv6 probes per path, one-second spacing.
- Maximum case wall time 30 s; maximum offered load 400 Mbit/s; maximum rate 100,000 pps.
- Each case starts at a low rate and stops increasing when sustained loss exceeds 2%.
- Maximum sustainable rate is the highest offered rate with UDP loss ≤ 1% over the
  measurement interval; loss onset is the first rate with loss > 1%.

## 4. Measurements

Before and after each case the controller samples on the ER-X:

- `iperf3` client/server JSON: offered/received Mbit/s, PPS, loss, jitter, TCP bytes.
- `/proc/stat`: per-CPU utilization and softirq time.
- `/proc/softirqs`: NET_RX/NET_TX deltas per CPU.
- `/proc/interrupts`: Ethernet and gsw interrupt deltas.
- `/proc/net/dev` and `vxlan900` statistics: packets, bytes, errors, drops.
- `/proc/meminfo`, `/proc/vmstat`, `/proc/modules`: MemAvailable, Shmem, Slab,
  SUnreclaim, OOM/allocation diagnostics, direct reclaim/stall counters, module refs.
- Thermal: unavailable on this EdgeOS image.
- HWNAT: read-only module/proc discovery; no diagnostic interface found.

Derived metrics: received Mbit/s, PPS, loss, jitter, CPU microseconds per forwarded
packet, aggregate/per-core utilization, softirq share, incremental two-SID cost,
size/MTU effects and repetition spread.

## 5. Safety and lifecycle

The campaign uses the corrected H4 controller's session, authoritative staged harness,
resource gates, one normal `insmod`, H4 pre-invariants, evidence collection and
fail-closed teardown. H5 cleanup removes the H5 chain/routes/address before H4 teardown.
The staging is retained if cleanup fails; `rmmod` is never forced. The controller holds
the exclusive lock for the attempt, checks the 120-minute campaign deadline and
10-minute restoration reserve before every case, and aborts on OOM/allocation
diagnostics, MemAvailable below 48 MiB, management watchdog failure, unexpected kernel
diagnostics or a forwarding failure.

## 6. Analysis

`scripts/h5/analyze.py` writes publication-safe `manifests/h5/measurements.json`,
`measurements.csv`, SVG curves under `docs/phase-h5/plots/`, and the results summary.
Raw private captures and addresses remain on Jayne. No RFC-compliant benchmarking claim
is made.

## 7. Reproducibility

```sh
python3 scripts/h5/run-campaign.py --plan
python3 scripts/h5/run-campaign.py --preflight
H5_PHYSICAL_AUTHORIZED=1 python3 scripts/h5/run-campaign.py --execute --attempt 1
python3 scripts/h5/analyze.py
```

The `--execute` path additionally requires the recorded consolidated confirmation in
`manifests/h5/campaign.json`.
