# H5 limitations and non-claims

## Measurement scope

- All data-plane measurements traverse the existing isolated VXLAN/macvlan transport.
  Absolute throughput is **transport-constrained**, not the native MT7621 SRv6
  forwarding capacity. There is no authorized plain non-VXLAN comparison path.
- The plain IPv6 over VXLAN baseline and the SRv6 cases use the same host, NIC, packet
  sizes, generator and measurement method where applicable.
- The ER-X-local encapsulation case includes the ER-X traffic-generator overhead and is
  labelled as generator-limited. External-generator cases are identified in the data.
- `iperf3` client/server processing is included in the endpoint cost. The ER-X CPU
  measurements therefore include the benchmark endpoint, not only the forwarding path.
- The campaign stopped when the ER-X management SSH probe was starved by SRv6
  multi-segment 512 B/50 Mbit/s traffic; the independent production observer remained up.
  The remaining SRv6 paths and higher-rate SRv6 points were not executed under the safety
  envelope.

## Hardware offload

- Read-only discovery found no HWNAT/hw_nat/mtk diagnostic module or `/proc` interface,
  no `ethtool`, and no supported thermal zones. HWNAT coexistence is therefore
  **NOT_TESTED**; no acceleration is assumed from module presence or throughput.
- Isolating software vs hardware forwarding would require a prohibited global mutation
  and was not attempted.

## Latency

- ICMPv6 RTT is reported as min/avg/max/mdev plus loss. Median, p95 and p99 latency are
  **NOT_SUPPORTED** because the available ER-X userland has no timestamping echo service.
- Jitter is the `iperf3` UDP jitter where the server reports it.

## Optional cases

- The `End` action case is optional. If the current topology cannot establish it, it is
  recorded `NOT_QUALIFIED`; this is a topology/action limitation, not a safety pass.
- The ER-X-local encapsulation case is optional. If the control return path or server
  startup cannot be established, it is recorded `NOT_QUALIFIED` rather than causing an
  unsafe retry.
- TCP results are application-level and include the ER-X TCP stack; they are not a
  pure forwarding-capacity measurement.

## Uncertainty and repeatability

- UDP points use two repetitions; the publication record reports median/min/max where
  available. A single repetition is not treated as a stable peak.
- Loss onset is reported as the first tested rate above 1% median loss; it is not an
  interpolated capacity claim.
- No RFC 2544 / RFC 2889 compliance is claimed.
- Raw sensitive captures and private addressing remain on Jayne; the committed
  measurement record is sanitized.

## Safety

- High CPU during a benchmark is a measurement, not an automatic failure. The campaign
  stops on production responsiveness degradation, resource pressure, sustained loss,
  kernel diagnostics or watchdog failure.
- No OOM, panic, deadlock, forced module removal, HWNAT reconfiguration, kernel change,
  persistent installation or production deployment is performed.

## Measurement interpretation

- `payload_bytes` is the `iperf3` UDP block size, not the IPv6 packet size. IPv6 + UDP
  adds 48 bytes. VXLAN and Ethernet bytes were not captured.
- The legacy `sent_mbps`/`received_mbps` fields are raw bit/s application goodput, not IP
  throughput or line rate. Use `sent_goodput_mbps`/`received_goodput_mbps`,
  `ip_throughput_mbps` and `estimated_encap_throughput_mbps` with their stated
  derivations.
- `sent_pps`/`offered_pps` and `received_pps`/`delivered_pps` are distinct. Delivered PPS
  is not the offered load.
- `cpu_us_per_received_packet` is receive-normalized and inflates under loss;
  `cpu_us_per_offered_packet` is less loss-biased. Both are derived case-level statistics
  that include endpoint, firewall and VXLAN work, not an intrinsic SID cost.
- Two 10 s repetitions do not establish a safe sustained production throughput. See
  [`analysis-closure.md`](analysis-closure.md).
- The attempt-7 production internet-down interval and attempt-10 management-plane SSH
  starvation are operational findings; the independent observer stayed up in attempt 10.
  No production guarantee is made.
