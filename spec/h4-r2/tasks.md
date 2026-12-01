# H4-R2 tasks

Status: **OFF-DEVICE CORRECTION IN PROGRESS. PHYSICAL H4 NOT AUTHORIZED.**

## 1. Read-only discovery — complete

- [x] Verify baseline `6544781f7854ae051cfef82108aa3a517b3de21a`, clean worktree.
- [x] Read-only Jayne transport discovery: `vxlan900c` VNI 900, MTU 1430, single remote,
      lab ULA/link-local only, no bridge membership; Route64 VXLAN out of scope.
- [x] Audit `seg6_enabled` in the standalone module and stock reference source.
- [x] Disposable lab comparison: IPvlan L2 (parent promiscuity 0; 3/3 ND/ping with
      `nodad`), macvlan private/bridge (parent promiscuity 1; distinct MAC).
- [x] Confirm H2/H3 evidence and production invariants remain preserved.
- [x] No physical mutation, module load, SSH mutation or production change.

## 2. Corrected design — in review

- [x] Freeze the exact candidate and H3 Malta reference.
- [x] ~~Select IPvlan L2 as the primary namespace-confined Jayne architecture; macvlan as
      fallback.~~ **Superseded on runtime evidence:** IPvlan L2 cannot deliver
      SID-addressed transit frames (`ipvlan_handle_mode_l2` dispatches by destination L3
      address); macvlan `private` delivers them. Re-selected macvlan `private`; see design
      §2.1/§2.2 and `scripts/h4/run-transport-selection.py`.
- [x] Define the corrected teardown order and fail-closed boundary retention.
- [x] Define the ER-X `seg6_enabled`/forwarding/`tunsrc` matrix.
- [x] Define the firewall review, sentinel checks, exact rule ownership and host-chain
      elimination.
- [x] Define the machine-readable mutation manifest and physical-plan equivalence rules.
- [x] Define the qualification, review and owner-package sequence.
- [ ] Independent plan review; resolve all blocking findings.

## 3. Executable corrections

- [ ] `test/h4/h4-legacy.sh`: reorder cleanup; stop processes; remove service/SID routes
      first; verify SID absence; remove remaining state; restore sysctls while boundaries
      remain; remove interfaces/namespaces; save/verify/delete exact boundary rules; verify
      module drain; production baseline comparison.
- [ ] `test/h4/h4-legacy.sh`: env-driven sysctl matrix; skip the direct-mode transfer route
      when requested; exact route ownership; injected failures at setup/route/sysctl/
      boundary checkpoints.
- [x] `scripts/h4/run-rehearsal.py`: macvlan/VXLAN transport mode; `h4host`
      VXLAN+macvlan; no initial-ns forwarding/default routes/H4_HOSTFWD; host `FORWARD`
      sentinel; ordered host teardown; host invariant capture; failure-injection/preserve
      args; sentinel checks. Full A–G: 131 pass / 0 fail / 4 classified observations
      (`manifests/h4/evidence/r2-full-macvlan.log`).
- [x] `scripts/h4/run-vxlan-attachment.py`: committed disposable macvlan/IPvlan lab
      qualification (45 pass / 0 fail); recorded IPvlan L2 as unsuited.
- [x] `scripts/h4/run-transport-selection.py`: scoped-counter transit-delivery comparison
      that rejected IPvlan and selected macvlan `private`.
- [ ] Run `scripts/h4/run-sysctl-matrix.py`: four `seg6_enabled` combinations plus
      forwarding/`tunsrc` matrix; capture results.
- [ ] Correct `docs/phase-h4/security-boundary.md`, `runbook.md`, `topology.md`,
      `transport-reassessment.md` for the IPvlan/no-host-chain design, exact rules and
      corrected teardown.
- [ ] Create `manifests/h4/mutations.json`; validate it in `scripts/ci/check-h4-manifests.py`.

### Review amendments (design §11) to implement

- [ ] Boundary/inner installed and verified before SID/service routes; setup failure before
      and after the boundary install.
- [ ] Source-scoped final containment rule (counted) replacing the broad doc-drop.
- [ ] IPvlan `addrgenmode none`/distinct LL and initial-ns LL preflight; `ipvlan` module
      prior/load/unload in the manifest.
- [ ] macvlan fallback marked unqualified; no automatic selection.
- [ ] S1/S2 per-interface `seg6_enabled` exposure/restoration documented.
- [ ] Matrix labelled reference-build; exact-artifact residual in the owner package.
- [ ] Sysctl-restoration-failure and boundary-set-mismatch drills; hardened receiver; clean
      environments for both full runs.
- [ ] Overlay MTU restore and `vxlan900c`/ER-X production invariant captures.
- [ ] Manifest `assertions` class; End.X `nh6` and outer-route retarget to IPvlan underlay.
- [ ] Physical counter/RETURN sentinel; H4-G source-counter attribution; recorded host
      forwarding baseline.

## 4. Qualification

- [ ] Two clean full H4 rehearsals in the IPvlan/VXLAN transport mode; H4-A..H4-G pass;
      four classified observations preserved.
- [ ] ER-X `seg6_enabled` matrix and forwarding/`tunsrc` matrix.
- [ ] Normal teardown, abort drill, preserve-mode drill, partial-setup failure, route-removal
      failure with boundary retention.
- [ ] Production-policy sentinel checks and host forwarding/default-route invariant checks.
- [ ] Independent review of the final manifest, harness, rules, teardown and evidence;
      resolve blocking findings.

## 5. Publication and owner gate

- [ ] Concise owner authorization package with every proposed mutation, exact rules and
      insertion points, ER-X globals, Jayne unchanged-status, cleanup order, limitations and
      required confirmations.
- [ ] Preserve H2/H3 and earlier H4 evidence; update H4 manifests/docs/CHANGELOG.
- [ ] `make check`, publication audit, applicable CI; independent diff review.
- [ ] Commit logically separated corrections and evidence; push without force to the draft
      PR; no merge, tag, release or binary publication.
- [ ] Stop at the corrected H4 authorization gate. No physical H4; no H5.
