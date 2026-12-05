# H5 tasks

Status: **MEASURED — PARTIAL CAMPAIGN (30 valid cases).** The renewed time-bounded
campaign corrected the baseline/harness defects and collected native IPv6/VXLAN, SID1
and multi-segment measurements. It stopped on the management-plane watchdog at SRv6
multi-segment 512 B/50 Mbit/s with the independent production observer up; the remaining
SRv6 paths are not executed under the safety envelope. H5 is safety-limited and partial;
no H6, merge, tag, release, persistent installation or production deployment.

## 1. Baseline and freeze

- [x] Verify published H4 PASS HEAD `91452a76fe1d6201bc7d88b9455417bc40d8097c`, branch
  `sr-iv-b/h2-readiness`, clean tree.
- [x] Retain candidate `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`
  (19,452 bytes), macvlan/VXLAN VNI 900 and the H4-qualified harness.
- [x] Read-only inventory: ER-X 4x MIPS 1004Kc, 253 MB RAM, `iperf3 3.6`, no
  ethtool/tc/nft, no HWNAT diagnostic interface, no thermal zones; Jayne 20-core host
  with `iperf3`, `tcpdump`, `tc`, `nft`, `ethtool`, `perf`.
- [x] Preserve the H4 PASS, previous R3 run and original physical FAIL records.

## 2. Specification and design

- [x] Write `spec/h5/requirements.md` covering the delegated scope, frozen implementation,
  campaign/retry limits, benchmark architecture, methodology, measurements, HWNAT,
  safety, lifecycle, analysis, deliverables and decision gate.
- [x] Write `spec/h5/design.md` with the topology, baseline path, case matrix, traffic
  matrix, campaign limits, controller/lifecycle, measurement and publication design.
- [x] Write this task list.

## 3. H5 harness and controller

- [x] Create `test/h5/h5-harness.sh` for H5 boundary/routes/addresses, iperf3 server
  helpers and ER-X stats samples; the H4 harness and boundary are not modified.
- [x] Create `scripts/h5/run-campaign.py` importing the corrected H4 controller.
- [x] Implement the exclusive campaign lock, campaign/restoration deadlines, per-case
  watchdog, rate/pps caps and attempt classification.
- [x] Implement H5 setup/cleanup and verify the H5 boundary/routes are removed before H4
  teardown. Attempt 3's final teardown passed and removed the staging.
- [x] Implement per-case iperf3 client/server orchestration, JSON capture and ER-X
  `/proc`/interface/resource samples.
- [x] Implement `scripts/h5/analyze.py` for measurements, curves and SVG plots.
- [x] Add `scripts/h5/test_h5_contract.py` for limits, lock, parser, CPU/softirq and
  teardown contracts.

## 4. Off-device qualification

- [x] Run H5 contract/parser tests and `make check`.
- [x] Run read-only controller preflight/plan with no physical mutation.
- [x] Validate H5 setup/cleanup through the physical attempts; H5 cleanup and H4 teardown
  passed on attempt 3 with no residual state.
- [x] Confirm the H5 campaign plan and limits; record the consolidated owner confirmation.

## 5. Physical campaign

- [x] Record the consolidated confirmation of maintenance window, recovery readiness and
  independent monitoring.
- [x] Attempt 1: preflight, H5 setup, precheck; stopped on a harness defect (PTY-corrupted
  server command and incomplete H5 host cleanup). Restoration verified.
- [x] Attempt 2: preflight, H5 setup, precheck; stopped on a harness defect (DAD race and
  missing `shutil` import in H4 teardown). Restoration verified.
- [x] Attempt 3: preflight, H5 setup, precheck; stopped on a harness defect (baseline path
  100% loss; route lookup selected the wrong preferred source). Final teardown PASS;
  restoration verified. Campaign limit exhausted; no fourth attempt.
- [x] Benchmark matrix: 30 valid cases (14 baseline, 16 SRv6 SID1/multi-seg); the
  remaining SRv6 paths and higher-rate points were not executed under the
  management-plane safety stop.
- [x] Verify complete restoration, module absence, no residual namespaces/routes and
  production invariants before releasing the lock.

## 6. Analysis and publication

- [x] Aggregate performance curves, maximum sustainable rate, loss onset, CPU cost per
  packet and SID cost from the 30 valid cases.
- [x] Publish the measured partial result in `docs/phase-h5/results.md`, methodology,
  limitations and machine-readable records.
- [x] Write `manifests/h5/campaign.json`, `measurements.json` and `measurements.csv` from
  the measured campaign.
- [x] Generate SVG performance plots from the measured points.
- [x] Run `make check`, publication audit and applicable CI.
- [x] Commit logically separated changes and push without force to draft PR #1.
- [x] Report the negative result and stop at the H5 decision gate; no H6, merge, tag,
  release, persistent installation or production deployment.
