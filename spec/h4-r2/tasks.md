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
- [x] Independent plan review; resolve all blocking findings.

## 3. Executable corrections

- [x] `test/h4/h4-legacy.sh`: reorder cleanup; stop processes; remove service/SID routes
      first; verify SID absence; remove remaining state; restore sysctls while boundaries
      remain; remove interfaces/namespaces; save/verify/delete exact boundary rules; verify
      module drain; production baseline comparison.
- [x] `test/h4/h4-legacy.sh`: env-driven sysctl matrix; skip the direct-mode transfer route
      when requested; exact route ownership; injected failures at setup/route/sysctl/
      boundary checkpoints.
- [x] `scripts/h4/run-rehearsal.py`: macvlan/VXLAN transport mode; `h4host`
      VXLAN+macvlan; no initial-ns forwarding/default routes/H4_HOSTFWD; host `FORWARD`
      sentinel; ordered host teardown; host invariant capture; failure-injection/preserve
      args; sentinel checks. Full A–G: 131 pass / 0 fail / 4 classified observations
      (`manifests/h4/evidence/r2-qualify-full-1.log`).
- [x] `scripts/h4/run-vxlan-attachment.py`: committed disposable macvlan/IPvlan lab
      qualification (45 pass / 0 fail); recorded IPvlan L2 as unsuited.
- [x] `scripts/h4/run-transport-selection.py`: scoped-counter transit-delivery comparison
      that rejected IPvlan and selected macvlan `private`.
- [x] Run `scripts/h4/run-sysctl-matrix.py`: four `seg6_enabled` combinations plus
      forwarding/`tunsrc` matrix; capture results. S0–S3 46/0 each; F00 33/8; F11-T1 and
      F11-T0 41/0 (`manifests/h4/evidence/r2-sysctl-matrix.log`).
- [x] Correct `docs/phase-h4/security-boundary.md`, `runbook.md`, `topology.md`,
      `transport-reassessment.md` for the macvlan/no-host-chain design, exact rules and
      corrected teardown.
- [x] Create `manifests/h4/mutations.json`; validate it in `scripts/ci/check-h4-manifests.py`.

### Review amendments (design §11) — implemented

- [x] Boundary/inner installed and verified before SID/service routes; setup failure before
      and after the boundary install (`H4_FAIL_SETUP_AT=after_sysctls|after_topology|
      after_boundary|after_routes`).
- [x] Source-scoped final containment rule (counted) replacing the broad doc-drop.
- [x] ~~IPvlan `addrgenmode none`/distinct LL and initial-ns LL preflight; `ipvlan` module
      prior/load/unload in the manifest.~~ **Superseded:** the selected macvlan has a
      distinct MAC; its prior state and lifecycle are in the manifest instead.
- [x] ~~macvlan fallback marked unqualified; no automatic selection.~~ **Superseded:** the
      transport re-selection made macvlan `private` the selected transport.
- [x] S1/S2 per-interface `seg6_enabled` exposure/restoration documented; the matrix shows
      neither is required.
- [x] Matrix labelled reference-build; exact-artifact residual carried into the owner
      package (§5).
- [x] Sysctl-restoration-failure and boundary-set-mismatch drills; hardened receiver; clean
      environments for both full runs.
- [x] Overlay MTU restore and `vxlan900c`/ER-X production invariant captures.
- [x] Manifest `assertions` class; End.X `nh6` and outer-route retarget recorded against the
      selected macvlan underlay.
- [x] Physical counter/RETURN sentinel; H4-G source-counter attribution; recorded host
      forwarding baseline.

## 4. Qualification

- [x] Two clean full H4 rehearsals in the macvlan/VXLAN transport mode; H4-A..H4-G pass;
      four classified observations preserved (131 pass / 0 fail / 4 observations each;
      `manifests/h4/evidence/r2-qualify-full-1.log`, `r2-qualify-full-2.log`).
- [x] ER-X `seg6_enabled` matrix and forwarding/`tunsrc` matrix
      (`manifests/h4/evidence/r2-sysctl-matrix.log`): S0–S3 46/0 each with the observed
      values read back (S0 `SEG6_ALL=0 SEG6_UL=0`), F00-T1 33/8, F11-T1 and F11-T0 41/0
      (T0 observed `TUNSRC=::`).
- [x] Normal teardown, abort drill, preserve-mode drill (exit 3, state retained and
      snapshotted), partial-setup failure (before and after the boundary), route-removal,
      sysctl-restoration, boundary-set-mismatch and module-drain failures with boundary
      retention (`manifests/h4/evidence/r2-drill-*`).
- [x] Production-policy preservation checks: the `h4host` stand-in `FORWARD` policy DROP
      with the counted `h4-host-fwd-sentinel` never increments, `H4_HOSTFWD` is absent, and
      the nine recorded initial-namespace invariants (forwarding, `accept_ra`, default route,
      `H4_HOSTFWD`, `vxlan900c` state/address/promiscuity) compare unchanged in both full
      runs (`manifests/h4/evidence/r2-qualify-full-1.log`, `r2-qualify-full-2.log`).
- [x] Independent review of the final manifest, harness, rules, teardown and evidence:
      three passes; the final pass reported no blocking findings and its should-fix items
      (drill/matrix/selection evidence hash-binding, preserve exit-3 receipt, transport
      status strings, checker chain derivation and negated-ingress parsing, `GUEST_UL`
      substitution, stale run counts, runbook teardown wording, manifest placeholders) are
      resolved in this change set.

## 5. Publication and owner gate

- [x] Concise owner authorization package with every proposed mutation, exact rules and
      insertion points, ER-X globals, Jayne unchanged-status, cleanup order, limitations and
      required confirmations (`docs/phase-h4/authorization-package.md`).
- [x] Preserve H2/H3 and earlier H4 evidence; update H4 manifests/docs/CHANGELOG (pre-R2
      evidence retained; candidate/gates/rehearsal/mutations and the phase docs reconciled
      to the R2 runs; `CHANGELOG.md` H4-R2 section).
- [x] `make check`, publication audit, applicable CI; independent diff review.
- [x] Commit logically separated corrections and evidence; push without force to the draft
      PR; no merge, tag, release or binary publication (commits `da687a6`, `dfb4687` pushed
      to `origin/sr-iv-b/h2-readiness` as a fast-forward).
- [x] Stop at the corrected H4 authorization gate. No physical H4; no H5. The owner
      authorization package is prepared and awaiting the owner; nothing further is
      executed in this phase.
