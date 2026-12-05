# H5 — physical performance results

Status: **MEASURED — PARTIAL CAMPAIGN.** The baseline, SID1 and multi-segment SRv6 measurements were collected; the campaign stopped on the management-plane watchdog at the approved SRv6 multi-segment 50 Mbit/s exposure while the independent production observer stayed up. The remaining SRv6 paths and higher-rate SRv6 points are not executed under the safety envelope.

## Campaign

- Baseline HEAD: `91452a76fe1d6201bc7d88b9455417bc40d8097c`
- Candidate: `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` (19452 bytes)
- Cases recorded: 30 (30 valid; 36 skipped by the safety cap)
- Campaign: time-bounded, 67 min, 10 min restoration reserve
- Attempt: 10; 3 physical setup cycles, 1 module insertions, 394 s measured exposure
- Outcome: aborted: watchdog triggered

## Measurement definitions

- `payload_bytes` is the iperf3 UDP block size (`-l`), not the IPv6 packet size. IPv6 + UDP adds 48 bytes; `ip_packet_bytes` is the inner IPv6 packet size.
- `sent_mbps` and `received_mbps` in the JSON/CSV are raw bit/s despite the legacy name. `sent_bps`/`received_bps` are explicit aliases; `sent_goodput_mbps`/`received_goodput_mbps` are the same application payload goodput in Mbit/s. These are **not** IP-layer throughput or line rate.
- `ip_throughput_mbps` = received payload goodput x inner IPv6 packet size / payload. `estimated_encap_throughput_mbps` adds the outer IPv6 + SRH bytes only (64 for one SID, 80 for two) and excludes VXLAN/Ethernet. Both are estimates, not packet captures.
- `offered_pps` and `delivered_pps` are distinct. `sent_pps` and `received_pps` are compatibility aliases. Delivered PPS is not the offered load.
- `cpu_us_per_received_packet` = CPU core-seconds / delivered packets; `cpu_us_per_offered_packet` = CPU core-seconds / offered packets. The CPU window includes warm-up and the sample covers all ER-X forwarding, firewall, VXLAN and endpoint work. Both are derived case-level statistics; the receive-normalized value inflates under loss and is **not** an intrinsic SID cost.
- Only two 10 s repetitions exist per point. Medians/min/max are shown; no safe sustained production throughput is established.

## Highest tested offered load with median loss <= 1%

Two repetitions per point; this is not a production guarantee.

| Path | Payload | Offered | Received goodput | IPv6 throughput | +SRv6 outer (est.) |
|---|---:|---:|---:|---:|---:|
| ipv6-vxlan | 512 | 10 | 9.995 | 10.931 | 10.931 |
| ipv6-vxlan | 1280 | 10 | 10.000 | 10.375 | 10.375 |
| srv6-end-dt6-sid1 | 512 | 10 | 9.972 | 10.907 | 12.153 |
| srv6-end-dt6-sid1 | 1280 | 10 | 10.002 | 10.377 | 10.877 |

## First tested point with median loss > 1%

Two repetitions per point; loss variability is shown in the machine-readable records.

| Path | Payload | Offered | Received goodput | IPv6 throughput | +SRv6 outer (est.) | Loss median | Loss max |
|---|---:|---:|---:|---:|---:|---:|---:|
| ipv6-vxlan | 64 | 10 | 0.975 | 1.706 | 1.706 | 90.286 | 90.291 |
| ipv6-vxlan | 512 | 50 | 12.744 | 13.938 | 13.938 | 74.934 | 77.122 |
| ipv6-vxlan | 1280 | 50 | 42.909 | 44.518 | 44.518 | 13.625 | 23.399 |
| srv6-end-dt6-sid1 | 64 | 10 | 0.591 | 1.033 | 1.623 | 94.084 | 94.142 |
| srv6-end-dt6-sid1 | 512 | 50 | 7.218 | 7.895 | 8.797 | 85.705 | 89.307 |
| srv6-end-dt6-sid1 | 1280 | 50 | 47.992 | 49.791 | 52.191 | 4.790 | 6.926 |
| srv6-end-x-multiseg | 512 | 10 | 7.451 | 8.149 | 9.314 | 26.113 | 28.649 |

## Two-segment SID cost (derived, not intrinsic)

The offered-normalized columns divide the case-level CPU sample by the offered packets and are less loss-biased. The receive-normalized legacy columns divide by delivered packets and inflate under loss. Both include the endpoint, firewall and VXLAN work; neither is an instruction-level SID measurement.

| Payload | Offered | One-SID offered-norm | Two-SID offered-norm | Delta | One-SID recv-norm | Two-SID recv-norm | Delta |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 512 | 10 | 1055.937 | 1210.969 | 155.032 | 1054.614 | 1605.732 | 551.118 |
| 512 | 50 | 233.259 | 303.430 | 70.171 | 1677.820 | 16415.003 | 14737.183 |

## Operational findings

- **Attempt 7 production impact.** The independent observer recorded `router=up internet=down` for about 10 s at 64 B/100 Mbit/s. This is a production-impact finding, not a throughput result. The owner then approved the reduced safety matrix.
- **Attempt 10 management-plane stop.** Three management SSH probes failed at SRv6 multi-segment 512 B/50 Mbit/s; the independent production observer stayed up. This is a management-plane responsiveness finding, not a data-plane outage. The watchdog was not weakened.
- **Generator limits.** The client is not a calibrated traffic appliance. The attempt-7 64 B/50 and 64 B/100 cases offered only about 22 and 20 Mbit/s; those points are generator-limited and are preserved as campaign records, not valid 50/100 Mbit/s offered points. The reduced matrix skipped 64 B above 10 Mbit/s.

## Not measured

- HWNAT coexistence: **NOT_TESTED**; no diagnostic interface and no authorized global mutation. No hardware-offload claim.
- SRv6 End.DT6 SID3, ER-X-local encapsulation, reverse, optional End and SRv6 TCP/latency: **NOT EXECUTED** under the safety envelope.
- Thermal sensors: **UNAVAILABLE**.
- No VRF, compressed SID, End.DT46 or general standards-compliance claim. The stock-core validator residual remains unwaived.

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
- Values are application payload goodput. IPv6-packet and estimated encapsulation throughput are derived, not captured wire rates; VXLAN/Ethernet overhead is excluded.
- CPU per packet is a derived case-level statistic. Receive-normalized values inflate under loss; offered-normalized values are less loss-biased but still include endpoint, firewall and VXLAN work, so neither is an intrinsic SID instruction cost.
- Only two 10 s repetitions exist per point; the medians and ranges are not a safe sustained production throughput claim.
- The unexecuted SRv6 paths are End.DT6 SID3, ER-X-local encapsulation, reverse, optional End and SRv6 TCP/latency.

See [`analysis-closure.md`](analysis-closure.md) for the detailed H5 closure: packet-size model, offered/received PPS, goodput and IP/encapsulation throughput, loss repeatability, SID-cost derivation, generator limits and operational findings.

Plots: [`plots/`](plots/). Machine-readable records: [`../../manifests/h5/measurements.json`](../../manifests/h5/measurements.json) and [`../../manifests/h5/measurements.csv`](../../manifests/h5/measurements.csv).
