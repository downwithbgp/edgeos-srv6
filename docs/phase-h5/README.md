# H5 — physical performance characterization

Status: **OFF-DEVICE PREPARED — physical campaign awaiting the consolidated owner
confirmation.** No physical H5 traffic has been generated. The H4 PASS and all prior
records are preserved.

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
| [`plots/`](plots/) | Generated SVG performance curves |

## Campaign plan

- 99 cases: plain IPv6 over VXLAN baseline, SRv6 End.DT6 SID1, End.X + End.DT6
  multi-segment, End.DT6 SID3, ER-X-local encapsulation, optional End action,
  reverse SRv6, TCP and latency.
- UDP payload sizes 64, 512, 1280 bytes; offered rates 10, 50, 100, 200, 400 Mbit/s;
  warm-up 3 s, measurement 10 s, two repetitions per point.
- Maximum offered load 400 Mbit/s and 100,000 pps; per-case watchdog 30 s; campaign
  duration 120 minutes with a 10-minute restoration reserve.
- Exclusive lock `~/edgeos-srv6-private/h5/campaign.lock`; one authoritative controller;
  maximum three physical attempts, and only for understood harness/measurement defects
  after verified restoration and off-device regression.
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

## Decision gate

The physical campaign starts only after the consolidated owner confirmation of the
current maintenance window, recovery readiness and independent monitoring. It stops at
the H5 decision gate; no H6, persistent installation, production deployment, firmware
change, security waiver, merge, tag or release follows.
