# H5 — physical performance characterization

Status: **MEASURED — PARTIAL CAMPAIGN (30 valid cases).** The renewed time-bounded
campaign corrected the baseline and harness defects and collected native IPv6/VXLAN,
SID1 and multi-segment measurements. It stopped on the management-plane watchdog at the
approved SRv6 multi-segment 50 Mbit/s exposure; the independent production observer
stayed up. Teardown and post-checks passed. The remaining SRv6 paths and higher-rate
SRv6 points were not executed under the safety envelope. H5 is safety-limited and
partial; no H6, merge, tag or release. The H4 PASS and all negative records are
preserved.

Baseline: published H4 PASS HEAD `91452a76fe1d6201bc7d88b9455417bc40d8097c`.
Frozen candidate: `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`
(19,452 bytes).

## Deliverables

| Path | Purpose |
|---|---|
| [`../../spec/h5/requirements.md`](../../spec/h5/requirements.md) | Requirements and acceptance criteria |
| [`../../spec/h5/design.md`](../../spec/h5/design.md) | Topology, case matrix, campaign limits and analysis design |
| [`../../spec/h5/tasks.md`](../../spec/h5/tasks.md) | Task status |
| [`../../test/h5/h5-harness.sh`](../../test/h5/h5-harness.sh) | ER-X H5 setup/cleanup, iperf3 server and stats harness |
| [`../../scripts/h5/run-campaign.py`](../../scripts/h5/run-campaign.py) | Authoritative campaign controller (reuses the corrected H4 lifecycle) |
| [`../../scripts/h5/analyze.py`](../../scripts/h5/analyze.py) | Measurement parser, CSV/JSON and SVG curves |
| [`../../scripts/h5/test_h5_contract.py`](../../scripts/h5/test_h5_contract.py) | Contract/parser/lock/refusal tests |
| [`../../manifests/h5/campaign.json`](../../manifests/h5/campaign.json) | Public campaign plan and confirmation state |
| [`methodology.md`](methodology.md) | Measurement methodology |
| [`limitations.md`](limitations.md) | Known limitations and non-claims |
| [`results.md`](results.md) | Generated after the physical campaign |
| [`analysis-closure.md`](analysis-closure.md) | H5 closure: packet-size, PPS, goodput/throughput and SID-cost interpretation, generator and operational findings |
| [`plots/`](plots/) | Generated SVG performance curves |

## Campaign plan

- 99 cases: plain IPv6 over VXLAN baseline, SRv6 End.DT6 SID1, End.X + End.DT6
  multi-segment, End.DT6 SID3, ER-X-local encapsulation, optional End action,
  reverse SRv6, TCP and latency.
- UDP payload sizes 64, 512, 1280 bytes; offered rates 10, 50, 100, 200, 400 Mbit/s;
  warm-up 3 s, measurement 10 s, two repetitions per point.
- Original matrix: maximum 400 Mbit/s and 100,000 pps; per-case watchdog 30 s. After the
  attempt-7 production-impact stop the owner approved a reduced matrix: 64 B, 512 B and
  1280 B capped at 10, 50 and 100 Mbit/s, a 20,000 pps backstop and a 50 Mbit/s TCP limit.
- Time-bounded campaign with a 10-minute restoration reserve; exclusive lock
  `~/edgeos-srv6-private/h5/campaign.lock`; one authoritative controller; retries for
  understood harness/measurement defects or the owner-approved safety reduction after
  verified restoration.
- Retained H4 memory policy: starting 80 MiB, pre-insertion 72 MiB, runtime warning
  64 MiB, hard abort 48 MiB; stop on resource pressure, sustained loss, management
  degradation, kernel diagnostics or watchdog.

## Preflight

Read-only H5 preflight **PASS** on the current ER-X state:

- candidate, H4 harness, H4 wrapper and H5 harness hashes match;
- module absent, `/tmp/h4` absent, no experiment namespaces, no H5 chain/route;
- target utilities verified; ER-X `/usr/bin/iperf3` 3.6;
- no HWNAT/hw_nat/mtk diagnostic module or `/proc` interface found (HWNAT comparison
  `NOT_TESTED`); no thermal zones (`UNAVAILABLE`);
- kernel taint 4097, forwarding 1; exclusive lock available.

## Campaign outcome

The renewed time-bounded campaign recorded ten attempts. The first six corrected
harness/path defects (PTY corruption, DAD readiness, neighbor and boundary policy, UDP
summary reconciliation, BGP invariant normalization and the client neighbor). Attempt 7
measured five 64-byte baseline cases and stopped when the independent observer recorded a
production internet-down interval at 64 B/100 Mbit/s; the owner then approved a reduced
safety matrix. Attempts 8-10 corrected the SRv6 decap/client-address defects and collected
30 valid cases: 14 native IPv6/VXLAN baseline and 16 SRv6 SID1/multi-segment, including
TCP, latency and CPU/resource observations. Attempt 10 stopped on the management-plane
watchdog at SRv6 multi-segment 512 B/50 Mbit/s; the independent production observer
remained up. Teardown, post-checks and restoration passed on every attempt. See
[`results.md`](results.md), [`../../manifests/h5/measurements.json`](../../manifests/h5/measurements.json)
and the attempt records in [`../../manifests/h5/campaign.json`](../../manifests/h5/campaign.json).

## Decision gate

H5 is **PARTIAL — MEASURED AND SAFETY-LIMITED**. The valid baseline, SID1 and
multi-segment measurements, curves and limitations are published. The remaining SRv6
paths and higher-rate SRv6 points were not executed under the safety envelope. No H6
execution, persistent installation, production deployment, firmware change, security
waiver, merge, tag or release follows; the stock-core validator residual remains
unwaived.
