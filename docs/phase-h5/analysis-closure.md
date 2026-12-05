# H5 analysis closure

Status: **CLOSED FOR INTERPRETATION — PARTIAL MEASURED CAMPAIGN.** This
document corrects the interpretation of the 30 valid H5 measurements without
running another saturation campaign. The raw records remain in
`manifests/h5/measurements.json`, `manifests/h5/measurements.csv` and the
campaign manifest; this document does not replace them.

## 1. What was measured

The reduced-matrix campaign recorded 30 valid cases in two 10 s repetitions:
14 native IPv6/VXLAN baseline cases and 16 SRv6 SID1/multi-segment cases.
The campaign stopped on the management-plane watchdog at SRv6 multi-segment
512 B/50 Mbit/s. The remaining SRv6 paths and higher-rate SRv6 points were
not executed. No new physical saturation test was performed.

## 2. Packet-size model

`iperf3 -l 64` means a **64-byte UDP payload**, not a 64-byte IPv6 or Ethernet
packet. The inner IPv6 packet is payload + 48 bytes (IPv6 40 + UDP 8). The
SRv6 outer header adds IPv6 40 + SRH 8 + 16 bytes per segment.

| UDP payload | Inner IPv6+UDP | One-SID outer | Two-SID outer | Inner + one-SID | Inner + two-SID |
|---:|---:|---:|---:|---:|---:|
| 64 | 112 | 64 | 80 | 176 | 192 |
| 512 | 560 | 64 | 80 | 624 | 640 |
| 1280 | 1328 | 64 | 80 | 1392 | 1408 |

The VXLAN transport adds its own outer IPv6/UDP/VXLAN headers and Ethernet
framing. Those bytes were **not captured** and are excluded from the
`estimated_encap_throughput_mbps` field, which is an estimate, not a wire
rate.

## 3. Goodput versus IP and encapsulation throughput

The legacy `sent_mbps`/`received_mbps` fields in the JSON/CSV are raw bit/s,
despite the name. The explicit aliases are `sent_bps`/`received_bps`; the
Mbit/s application goodput is `sent_goodput_mbps`/`received_goodput_mbps`.
These are **application payload goodput**, not IP-layer throughput and not
line rate.

- `ip_throughput_mbps` = received payload goodput x inner IPv6 packet size /
  payload.
- `estimated_encap_throughput_mbps` = received payload goodput x (inner IPv6
  packet size + outer IPv6/SRH bytes) / payload; VXLAN/Ethernet excluded.

Examples from the measured baseline (medians):

| Payload | Received goodput | IP throughput | One-SID outer estimate |
|---:|---:|---:|---:|
| 64 | 0.974 Mbit/s | 1.705 Mbit/s | 2.679 Mbit/s |
| 512 | 9.997 Mbit/s | 10.934 Mbit/s | 12.184 Mbit/s |
| 1280 | 10.000 Mbit/s | 10.375 Mbit/s | 10.875 Mbit/s |

The 64-byte case is dominated by per-packet work: the goodput is low even
though the IP and encapsulation estimates are larger. Do not describe the
64-byte result as a line-rate or IP-throughput result.

## 4. Offered versus delivered packet rate

`sent_pps` (`offered_pps`) and `received_pps` (`delivered_pps`) are distinct.
The offered rate is the generator's target; the delivered rate is what the
receiver counted. They diverge under loss and must not be used
interchangeably. Examples from the two repetitions:

| Case | Offered pps | Delivered pps | Median loss |
|---|---:|---:|---:|
| Baseline 64 B / 10 Mbit/s | 19,530 | 1,902–1,905 | 90.3% |
| SID1 64 B / 10 Mbit/s | 19,530 | 1,137–1,170 | 94.1% |
| Baseline 512 B / 50 Mbit/s | 12,206 | 2,860–3,362 | 75.0% |
| SID1 512 B / 50 Mbit/s | 12,206 | 1,308–2,216 | 85.7% |
| Multi-segment 512 B / 50 Mbit/s | 12,206 | 146–313 | 83.5% |
| Baseline 1280 B / 50 Mbit/s | 4,882 | 3,762–4,619 | 13.6% |

The delivered PPS is not the offered load. A receive-side count of 1.9 kpps
on a 19.5 kpps offer is a loss result, not a 19.5 kpps forwarding result.

## 5. Loss and repeatability

Two repetitions are not a sustained-throughput qualification. Some points
repeat closely, while others vary widely:

- Baseline 64 B / 10 Mbit/s: 90.28% and 90.29% loss (close).
- SID1 64 B / 10 Mbit/s: 94.03% and 94.14% loss (close).
- Baseline 1280 B / 50 Mbit/s: 3.85% and 23.40% loss (a factor of six).
- SID1 1280 B / 50 Mbit/s: 2.65% and 6.93% loss.
- SID1 512 B / 50 Mbit/s: 89.31% and 82.10% loss.
- Multi-segment 512 B / 10 Mbit/s: 23.58% and 28.65% loss.
- Multi-segment 512 B / 50 Mbit/s: 68.25% and 98.81% loss.

The tables report medians and ranges, but a two-repetition point is not a
production guarantee. Do not establish a "safe sustained throughput" from
these samples.

## 6. CPU per packet and SID cost

The previously reported `cpu_us_per_packet` is a **receive-normalized derived
statistic**: CPU core-seconds divided by delivered packets. Under loss, the
denominator shrinks while the CPU still processes offered packets, so the
value inflates. It also includes the benchmark endpoint, VXLAN transport,
firewall and all other ER-X work, not an isolated SRv6 instruction cost.
The CPU window now includes warm-up (`duration + warmup`).

`cpu_us_per_offered_packet` divides by offered packets and is less
loss-biased. Both are derived case-level statistics; neither is an intrinsic
SID cost. The SID-cost table now reports both normalizations. At 512 B/50
Mbit/s the delivered/offered ratio is roughly 0.1–0.18, so the legacy
receive-normalized SID deltas are inflated by about one order of magnitude.
At 512 B/10 Mbit/s the comparison is closer but still not a clean
instruction-level measurement.

## 7. Traffic-generator limits

The generator is not a calibrated traffic appliance. In the earlier
attempt-7 64-byte series, the 50 and 100 Mbit/s offers were only about 22 and
20 Mbit/s of actual client goodput. Those points are preserved as campaign
records but are not valid 50/100 Mbit/s offered points. The reduced matrix
therefore skipped 64-byte offers above 10 Mbit/s. Larger payloads reached
their configured offers (50 and 100 Mbit/s) in the measured data.

## 8. Operational findings

- **Attempt 7 production impact.** The independent observer recorded
  `router=up internet=down` for about 10 s at 64 B/100 Mbit/s. This is a
  genuine operational finding; it is not a throughput measurement. The owner
  then approved the reduced matrix.
- **Attempt 10 management-plane stop.** Three management SSH probes failed at
  SRv6 multi-segment 512 B/50 Mbit/s. The independent production observer
  stayed up. This is a management-plane responsiveness finding, not a
  data-plane outage. The watchdog was not weakened.
- The management plane can be starved before the data plane is fully lost.
  Management responsiveness and production reachability are separate
  observations and must not be conflated with forwarding throughput.

## 9. Not measured

- HWNAT coexistence: `NOT_TESTED`; no diagnostic interface and no authorized
  global mutation. No hardware-offload claim.
- SRv6 End.DT6 SID3, ER-X-local encapsulation, reverse, optional End, and
  SRv6 TCP/latency: not executed under the safety envelope.
- Thermal sensors: unavailable.
- No VRF, compressed SID, End.DT46 or general standards-compliance claim.
- No production security waiver; the stock-core validator residual remains
  unwaived.

## 10. Evidence

- `manifests/h5/measurements.json` and `manifests/h5/measurements.csv`.
- `docs/phase-h5/results.md` and `docs/phase-h5/plots/`.
- `manifests/h5/campaign.json` attempt records, including the attempt-7
  production-impact stop and the attempt-10 management-plane stop.
- The independent observer logs are private and are not published; their
  count and timestamps are summarized in the campaign record.
