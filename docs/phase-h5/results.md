# H5 — physical performance results

Status: **MEASURED — PARTIAL CAMPAIGN.** The baseline, SID1 and multi-segment SRv6 measurements were collected; the campaign stopped on the management-plane watchdog at the approved SRv6 multi-segment 50 Mbit/s exposure while the independent production observer stayed up. The remaining SRv6 paths and higher-rate SRv6 points are not executed under the safety envelope.

## Campaign

- Baseline HEAD: `91452a76fe1d6201bc7d88b9455417bc40d8097c`
- Candidate: `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` (19452 bytes)
- Cases recorded: 30 (30 valid; 36 skipped by the safety cap)
- Campaign: time-bounded, 67 min, 10 min restoration reserve
- Attempt: 10; 3 physical setup cycles, 1 module insertions, 394 s measured exposure
- Outcome: aborted: watchdog triggered

## Maximum sustainable offered load (UDP, loss <= 1%)

| Path | Payload | Offered Mbit/s |
|---|---:|---:|
| ipv6-vxlan | 512 | 10 |
| ipv6-vxlan | 1280 | 10 |
| srv6-end-dt6-sid1 | 512 | 10 |
| srv6-end-dt6-sid1 | 1280 | 10 |

## Loss onset (UDP, first median loss > 1%)

| Path | Payload | Offered Mbit/s |
|---|---:|---:|
| ipv6-vxlan | 64 | 10 |
| ipv6-vxlan | 512 | 50 |
| ipv6-vxlan | 1280 | 50 |
| srv6-end-dt6-sid1 | 64 | 10 |
| srv6-end-dt6-sid1 | 512 | 50 |
| srv6-end-dt6-sid1 | 1280 | 50 |
| srv6-end-x-multiseg | 512 | 10 |

## Two-segment SID cost

| Payload | Offered | One-SID CPU us/pkt | Two-SID CPU us/pkt | Incremental us/pkt |
|---:|---:|---:|---:|---:|
| 512 | 10 | 874.536 | 1094.894 | 220.358 |
| 512 | 10 | 747.947 | 1375.463 | 627.516 |
| 512 | 50 | 1583.427 | 10151.876 | 8568.449 |
| 512 | 50 | 997.834 | 15101.976 | 14104.142 |

## Hardware offload

- `NOT_TESTED`: read-only discovery found no HWNAT/hw_nat/mtk module or diagnostic /proc interface, and no ethtool; isolating software vs hardware forwarding would require an unauthorized global mutation

## Limitations

- All measurements traverse the existing VXLAN/macvlan transport; absolute values are transport-constrained, not native SRv6 forwarding capacity.
- The ER-X-local encapsulation case includes traffic-generator overhead; external-generator cases are identified in the data.
- iperf3 server/client overhead is included; latency percentiles are not supported by the available echo service.
- HWNAT coexistence is NOT_TESTED; no acceleration is assumed.
- Thermal sensors are unavailable on this EdgeOS image.
- The optional End-action case is recorded as NOT_QUALIFIED if the current topology cannot establish it.
- The campaign stopped when the ER-X management SSH probe was starved by SRv6 multi-segment 512-byte/50 Mbit/s traffic; the independent production observer remained up (no router or internet outage). The remaining SRv6 paths and higher-rate SRv6 points were not executed under the safety envelope.
- The reduced matrix caps 64 B at 10, 512 B at 50 and 1280 B at 100 Mbit/s with a 20k pps backstop and a 50 Mbit/s TCP limit.

Plots: [`plots/`](plots/). Machine-readable records: [`../../manifests/h5/measurements.json`](../../manifests/h5/measurements.json) and [`../../manifests/h5/measurements.csv`](../../manifests/h5/measurements.csv).
