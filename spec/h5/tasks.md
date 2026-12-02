# H5 tasks

Status: **IN PROGRESS — off-device design and harness preparation. No physical H5
execution before the consolidated campaign confirmation.**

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

- [ ] Create `test/h5/h5-harness.sh` for H5 boundary/routes/addresses, iperf3 server
  helpers and ER-X stats samples. It must not modify the H4 harness or its boundary.
- [ ] Create `scripts/h5/run-campaign.py` importing the corrected H4 controller.
- [ ] Implement the exclusive campaign lock, campaign/restoration deadlines, per-case
  watchdog, rate/pps caps and attempt classification.
- [ ] Implement H5 setup/cleanup and verify the H5 boundary/routes are removed before H4
  teardown.
- [ ] Implement per-case iperf3 client/server orchestration, JSON capture and ER-X
  `/proc`/interface/resource samples.
- [ ] Implement `scripts/h5/analyze.py` for measurements, curves and SVG plots.
- [ ] Add `scripts/h5/test_h5_contract.py` for limits, lock, parser, CPU/softirq and
  teardown contracts.

## 4. Off-device qualification

- [ ] Run H5 contract/parser tests and `make check`.
- [ ] Run a dry-run controller preflight/plan with no physical mutation.
- [ ] Verify the H5 boundary/routes setup and cleanup on the disposable lab or with a
  scripted session; verify H4 teardown remains intact.
- [ ] Confirm the H5 campaign plan and limits; prepare the consolidated owner
  confirmation.

## 5. Physical campaign

- [ ] Record the consolidated confirmation of maintenance window, recovery readiness and
  independent monitoring.
- [ ] Attempt 1: preflight, H5 setup, benchmark matrix, H5 cleanup, H4 teardown, evidence.
- [ ] Classify any failure; retry only for understood harness/measurement defects under
  the campaign rules (maximum 3 attempts).
- [ ] Verify complete restoration, module absence, no residual namespaces/routes and
  production invariants before releasing the lock.

## 6. Analysis and publication

- [ ] Aggregate measurements, compute maximum sustainable rate, loss onset, CPU cost per
  packet, SID cost, VXLAN/MTU effects, uncertainty and HWNAT finding.
- [ ] Write `docs/phase-h5/methodology.md`, `results.md`, `limitations.md` and
  `docs/phase-h5/README.md`.
- [ ] Write `manifests/h5/campaign.json`, `measurements.json` and `measurements.csv`.
- [ ] Generate SVG performance plots under `docs/phase-h5/plots/`.
- [ ] Run `make check`, publication audit and applicable CI.
- [ ] Commit logically separated changes and push without force to draft PR #1.
- [ ] Report results and stop at the H5 decision gate; no H6, merge, tag, release,
  persistent installation or production deployment.
