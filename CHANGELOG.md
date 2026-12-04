# Changelog

No releases, tags or binary distributions exist. This file records research phases and
qualification changes only.

## H7 physical execution — 2026-12-04

- Executed the FRR-domain protection boundary on the ER-X: 26/26 PASS with
  actual packet evidence for authorized delivery, untrusted containment,
  aggregate limiting, fail-closed withdrawal, unregistered-state detection
  and complete removal.
- Corrected the physical harness: whole-command privilege (`sudo -n sh -c`),
  verified module staging/load diagnostics, veth service anchor, VXLAN-safe
  receiver port, SRv6 ingress sysctls and EdgeOS banner handling.
- Executed physical Option A: 46/46 PASS covering isolated FRR daemons
  (pathspace `h7`, bgpd 1179), native proto-99/FRR proto-196 coexistence,
  BGP locator reception as proto 186, SRv6 delivery, withdrawal/non-delivery,
  restoration, bgpd restart from the persisted pathspace config, boundary and
  aggregate limiting, and full removal.
- Added conflict prevention from actual proto-99 kernel state and refused
  cross-configuration boundary overwrites.
- Restored the router: production config hash unchanged, no module, routes,
  chains, packages, runtime tree or experiment files; vendor BGP untouched.
  One retry left the management plane unresponsive; the owner power-cycled the
  router and the final campaign ran from the clean boot.
- Modern RFC 9252 positive control, legacy transport and Option C were not
  executed this session and remain open.

## H6-P physical product qualification — 2026-12-03

- Installed the exact EdgeOS SRv6 kmod/config packages on the ER-X and verified
  installation did not load the module or activate routes, SIDs, firewall
  state or configuration.
- Corrected the vendor template hierarchy/container definitions, vendor API
  quote/whitespace parsing and configuration-session environment loading;
  native commits then succeeded with End, End.X and End.DT6 state.
- Demonstrated physical single-segment End.DT6 and multi-segment End.X +
  End.DT6 UDP delivery through native CLI-created state.
- Found the rate-limit `ipv6-route` match unsupported (zero enforcement
  counters); rate-limit qualification is **FAIL** and must be corrected.
- Security negative controls, extended lifecycle, package upgrade and reboot
  remain incomplete/not tested. H6-P is **PARTIAL**, not production-ready.
- Restored the production configuration (hash unchanged), removed and purged
  both packages, removed the experiment topology and restored host/network
  baselines. No save, reboot or external SID exposure.

## H6 native EdgeOS SRv6 extension — 2026-12-02

- Added the reviewed H6 specification, native `service srv6` and `show srv6`
  templates, a transactional Perl reconciler with owned state, and read-only
  `status`/`routes`/`sids`/`segment-lists`/`firewall`/`module`/`config`
  commands with health and exit codes.
- Added exact-artifact `edgeos-srv6-kmod` (`mipsel`) and `edgeos-srv6` (`all`)
  packages, deterministic build/validation tooling and `manifests/h6/package.json`.
- Added `docs/phase-h6/` architecture, configuration, security, packaging,
  operations, limitations and qualification records, plus `examples/h6/`.
- H6 is off-device qualified; physical installation, persistent configuration
  and external SID exposure are not authorized.

## H5 measured partial campaign — 2026-12-02

- Renewed the H5 campaign under time-bounded standing authorization and corrected the
  baseline path, harness, UDP summary, BGP invariant and SRv6 client-address defects.
- Collected 30 valid physical cases: native IPv6/VXLAN baseline (14) and SRv6
  SID1/multi-segment (16), with TCP, latency and CPU/resource observations.
- Attempt 7 stopped on a production internet-down observation at 64 B/100 Mbit/s; the
  owner approved a reduced matrix. Attempt 10 stopped on the management-plane watchdog
  at SRv6 multi-segment 512 B/50 Mbit/s; the independent production observer stayed up.
- Teardown, post-checks and restoration passed on every attempt; the candidate is
  unchanged.
- Published `manifests/h5/measurements.json`, `manifests/h5/measurements.csv`, SVG
  curves and `docs/phase-h5/results.md`. H5 is **PARTIAL — MEASURED AND
  SAFETY-LIMITED**; no H6, merge, tag, release, persistent installation or production
  deployment.

## H5 physical campaign — NOT COMPLETED — 2026-12-02

- Execute the authorized three-attempt H5 physical campaign on the frozen candidate and
  existing topology. Every attempt stopped at the H5 baseline path precheck before any
  performance traffic; the campaign limit is exhausted and no fourth attempt was started.
- Attempt 1 exposed PTY corruption of the long ER-X server command and incomplete H5
  host-route cleanup; attempt 2 exposed an IPv6 DAD race in the baseline precheck and a
  missing `shutil` import in the H4 `compare_erx` teardown path; both were corrected.
- Attempt 3's baseline precheck returned 100% loss. The route lookup selected
  `2001:db8:4000::11` as the preferred source while the probe was bound to
  `2001:db8:4000::21`. This is classified as a harness/configuration defect, not a kernel
  fault or forwarding claim.
- Final teardown PASS: module absent, staging absent, no experiment namespaces, H5
  chain/route absent, forwarding 1, taint 4097, parent promiscuity 0, observer 0 outages,
  production invariants PASS.
- **No performance measurements were collected.** H5 is NOT COMPLETED; the decision gate
  is NOT_COMPLETED. No H6, persistent installation, production deployment, firmware change,
  security waiver, merge, tag or release. A new owner-authorized campaign is required after
  the baseline path/source-selection harness defect is corrected.

## H4 renewed physical execution — H4 PASS — 2026-12-02

- Execute the renewed authorized physical H4-A–H4-G qualification on execution commit
  `b99faaf` (published HEAD `6d0fb35`) with the unchanged candidate
  `25488f…`, macvlan/VXLAN VNI 900 transport, mutation manifest, firewall policy,
  80/72/64/48 MiB memory policy and corrected controller.
- Result: **H4 PASS** — 176 PASS / 0 FAIL / 6 classified (182 records); A 21, B 11,
  C 11, D 9, E 31, F 19, G 34 checkpoint PASS; 3 `OBSERVED` and 1 `NOT_QUALIFIED` G
  observations; 2 post-teardown `WARN` records for a direct-reclaim stall of +18 (the
  post-teardown resource gate passed).
- Resource and staging: starting `MemAvailable` 115,072 kB; pre-mutation 109,724 kB;
  runtime 101,716–107,572 kB; post-teardown 113,592 kB; no OOM or allocation-failure
  diagnostics. Staging allocated **5,240 kB**; Shmem delta **5,236 kB**, reported
  separately. The old 5 kB parser artifact did not recur.
- Automated teardown: `H4_LEGACY_CLEANUP PASS`, module references 0, normal `rmmod`,
  guest residual verification PASS, `/tmp/h4` removed only after guest and host teardown,
  production invariants PASS, residual state PASS.
- Independent observer: 0 router/internet outages; 119 up samples added during the
  window. Post-run state: module absent, staging absent, no experiment namespaces or
  routes, forwarding restored, taint 4097.
- One complete clean off-device A–G prerequisite passed 165/0/38, rc=0. Two independent
  review passes found no blocking defect after the lifecycle correction.
- The original physical FAIL and the previous R3 run remain unchanged and are not
  reclassified. No automatic retry, H5, kernel change, transport redesign, resource-policy
  revision, persistent installation, production deployment, waiver, merge, tag or release.

## H4-R3 execution-lifecycle correction — 2026-12-02

- Correct the lifecycle exposed by the authorized physical run: one authoritative staged
  harness path `/tmp/h4/h4-legacy.sh` for setup, checkpoint execution, cleanup and
  module-refs; the staging is retained on cleanup RETAIN/FAIL, undrained module
  references, failed normal `rmmod`, missing staging or an exception; evidence collection
  cannot delete it; removal happens only after guest and host teardown and residual
  verification succeed.
- `execute()` refuses to start over retained staging/module/namespace state and skips the
  automatic teardown on that refusal; a pre-mutation abort with no pre capture records
  `ER-X pre/post invariants` as `NOT_APPLICABLE` instead of retaining staging.
- Fix the staging measurement: unfiltered `du -sk /tmp/h4`, an anchored `<n> /tmp/h4`
  parser, and separate allocated-size (5,240 kB) and Shmem-delta (about 5,444 kB)
  fields.
- Reconcile the reported 167 PASS as 136 enumerated H4-A–G checkpoint assertions plus 31
  lifecycle assertions; the 3 teardown FAIL records and 4 classified H4-G records are
  separate (174 total).
- Off-device qualification: root E2E lifecycle 6/6 PASS; cleanup-path drill 52/0/10;
  clean A 50/0/10; undrained drill 45/3/8 with removal deferred and no `rmmod`;
  mandatory abort 50/2/10 with no B–G; resource abort 33/2/6 with no H4-A body;
  `make check` rc=0; publication audit rc=0 with 0 high findings.
- No physical execution, candidate change, transport change or resource-policy change.
  H4 remains FAIL at the original execution; the R3 run remains not a compliant pass. A
  renewed physical authorization request is prepared.

## H4-R3 authorized physical run — 2026-12-02

- Execute the single authorized H4-A–H4-G attempt under the owner-approved
  80/72/64/48 MiB experimental policy on HEAD `8d636d4`. All mandatory checkpoint
  assertions pass: A 21, B 11, C 11, D 9, E 31, F 19, G 34 (167 PASS / 0 checkpoint
  FAIL / 4 classified), including the corrected bidirectional underlay assertion.
- Runtime `MemAvailable` stayed at 108,472–108,576 kB with no warnings, OOM or
  allocation-failure diagnostics; the 5,376 kB staging budget was respected.
- The in-run teardown failed on a controller path defect (cleanup addressed
  `/test/h4/h4-legacy.sh` with an extra segment); evidence was collected and the
  residual module/namespaces/routes were cleaned afterwards by the qualified harness
  (`H4_LEGACY_CLEANUP PASS`, refs 0, normal `rmmod`, verified clean); production was
  uninterrupted (192 observer samples, 0 outages) and invariants unchanged.
- Correct the teardown path and the staging measurement in `0430f25` with tests.
- The run is **not a compliant H4 PASS** (the in-run teardown requirement failed);
  the original physical FAIL record is unchanged and no automatic retry follows.

## H4-R3 owner-approved resource policy revision — 2026-12-02

- Revise the experimental memory policy on owner approval: starting 81,920 kB,
  pre-insertion 73,728 kB, runtime warning 65,536 kB, runtime hard abort and
  post-teardown floor 49,152 kB. These are experimental guardrails, not production
  limits; the previous 96 MiB floor is not retained by any active phase, while the
  storage floors, load limit, measured experiment delta and safety margin remain.
- Reconcile the staging/headroom budget: pre-staging requirement 81,920 kB and
  pre-insertion 73,728 kB, each the maximum of the phase minimum and the
  staging+delta+margin budget (66,880/66,744 kB); the budget check leaves 64,192 kB,
  15,040 kB above the hard floor.
- Add memory-pressure and health monitoring: Shmem, Slab, SUnreclaim, oom_kill,
  summed allocstall/pgscan_direct/pgsteal_direct deltas, socket in-use counts and
  allocation-failure/OOM diagnostics. OOM or new diagnostics abort; sustained direct
  reclaim stalls escalate; unsupported counters are NOT_APPLICABLE.
- Correct the pre-staging abort classification: un-attempted operations are
  NOT_RUN/NOT_APPLICABLE, no module-removal failure is recorded without an insertion,
  no staged harness is required when nothing was staged, and residual state is
  independently verified.
- Verification: boundary-value tests for every revised threshold, abort-path tests,
  make check and the publication audit. The original physical FAIL is preserved and
  no physical retry is automatic.

## H4-R3 resource feasibility closure — 2026-12-02

- Resolve the remaining staging-feasibility question without a physical retry. The
  previous package duplicated a 15,831,040-byte runtime tar and a 15,400 kB extracted
  runtime in tmpfs (measured Shmem attribution 31,392 kB against a 96 MB floor).
- Itemize the package, measure the real ELF closure (11 files, 2,917 kB) and reduce
  the planned peak from 36,068 kB to 5,376 kB by reusing the target's own EdgeOS 3.0.1
  userspace (`/sbin/ip`, `/bin/ping6`, `/sbin/ip6tables`, BusyBox `df`/`cut`) under
  sha256 verification, staging only the experiment's files and keeping the static
  bounded `timeout` only because EdgeOS has none.
- Enforce the required headroom before staging (116,032 kB) and immediately before
  insertion (110,656 kB) against the measured 117,364 kB baseline, with a post-staging
  `du -sk` budget check; the runtime floor is unchanged and no threshold is relaxed.
- Account for all 38 classified observations (34 Malta storage-floor exemptions, 0
  warnings, 4 packet-behaviour limitations) and reconcile the physical `OBSERVED`
  deliveries with the reference `UNSUPPORTED`/`NATIVE_REJECTION` outcomes without
  promoting anything to a security PASS.
- Verification: 12 staging-budget tests including a scripted staging rehearsal, make
  check, publication audit and a complete clean rehearsal at 148/0/38 on the reduced
  tree. No physical mutation, module insertion, threshold change, waiver or H5.

## H4-R3 off-device remediation — 2026-12-02

- Correct the physical FAIL without a physical retry. The EdgeOS root shell `ping6` alias
  rejects `-W`; the committed wrapper uses the absolute `/bin/ping6` (iputils-s20161105)
  with explicit interface/count/destination and a bounded external timeout, and
  distinguishes invocation failure, timeout, no reply, partial reply and delivery.
- Enforce the execution contract: `checkpoint_run` aborts on any new mandatory FAIL or
  collector/resource failure before the next checkpoint; the injected H4-A failure proves
  H4-B–H4-G are not started and teardown still runs fail-closed. The resource gates
  (starting, pre-mutation, runtime warning/abort, post-teardown) are actively enforced
  against the existing approved floors.
- Physical controller: owner-guarded, staging hashes verified against computed
  `sha256sum` output, line-anchored preflight refusals, ER-X pre/post invariants, evidence
  collected before staging removal, no `--preserve` on the production path.
- Evidence: the harness pinned by the immutable physical record is archived byte-exactly;
  `physical.json` and the H4 FAIL verdict are untouched. The physical memory timeline is
  attributed (31.4 MB staging tmpfs/Shmem plus ~10 MB experiment delta); unavailable
  measurements are classified as unavailable, and no leak is claimed.
- Verification: two complete clean-environment rehearsals at **148 pass / 0 fail / 38
  classified** each, injected mandatory and resource aborts, preserve and host-route
  failure drills, 27 new regression tests, independent review with all blocking findings
  resolved, `make check` and the publication audit.
- Decision gate: overall H4 remains **FAIL**; **no physical retry is authorized** by R3.
  A renewed owner authorization package is published; no H5, merge, tag, release,
  persistent installation or production deployment.

## H4 physical execution — 2026-12-02

- Execute the authorized bounded H4 experiment on the production ER-X with the exact
  candidate (`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452
  bytes) and the committed `test/h4/h4-legacy.sh` (`f46d16cc…`): one ordinary `insmod`,
  H4-A through H4-G, one normal `rmmod`, fail-closed teardown and production-invariant
  comparison.
- Result: **132 pass / 1 fail / 4 classified observations**. H4-B through H4-G pass with
  bidirectional SRv6 traffic on the physical MT7621 hardware. H4-A fails one mandatory
  assertion because the EdgeOS `ping6` rejected the harness `-W` option (`Invalid
  command`); the reverse ICMPv6 direction and the other H4-A checks pass. `MemAvailable`
  also fell below the 96 MB H3 starting floor (minimum 74,072 kB) without an OOM or kernel
  diagnostic.
- Decision gate: **H4 FAIL**; H4 is not PASS. No automatic retry. No H5, merge, tag,
  release, persistent installation or production deployment. The stock-core validator
  residual remains unwaived.
- Execution HEAD `d95587805bb66e4237f650fd93df0473aae15bbd`; the evidence HEAD is the
  commit that adds this record. Raw packet captures, private underlay addressing and
  monitoring logs remain on Jayne under `/home/vadim/edgeos-srv6-private/h4/`.

## H4-R2 — 2026-12-01

- Correct the H4 physical plan after independent review: eliminate the Jayne
  initial-namespace forwarding/`accept_ra`/`H4_HOSTFWD` change in favour of a
  namespace-confined `macvlan private` attach on the existing isolated lab VXLAN, correct
  the teardown ordering (boundary retained until the protected state is gone, exact rule
  deletion, drain before one normal `rmmod`), and add the machine-readable mutation manifest
  `manifests/h4/mutations.json`.
- Transport re-selected on runtime evidence: IPvlan L2 cannot deliver SID-addressed transit
  frames (it dispatches ingress by destination L3 address); macvlan `private` is selected.
  The VXLAN configuration is unchanged; the attach raises the parent `promiscuity` to 1
  while present and it returns to 0.
- ER-X matrix: `seg6_enabled` and `tunsrc` are **not required** (S0 0/0 and unset pass every
  path); IPv6 forwarding is. Two clean R2 macvlan/VXLAN full rehearsals pass at **131 pass /
  0 fail / 4 classified observations** each, plus the abort, preserve (exit 3), partial-setup
  (before/after boundary), route-removal, sysctl-restoration, boundary-set-mismatch and
  module-drain drills with fail-closed boundary retention.
- The owner authorization package is prepared in
  `docs/phase-h4/authorization-package.md`. Physical H4 is **not** authorized and is not
  executed; the stock-core validator residual remains unwaived and no security waiver is
  granted.

## H4 — 2026-12-01

- Prepare the ER-X to modern Linux SRv6 interoperability phase off-device: read-only
  transport discovery, the two-endpoint/two-service topology, the boundary design and the
  authorization runbook.
- The existing isolated lab VXLAN is selected; no Unraid, VLAN, switch, VXLAN/SADR, BGP,
  Kubernetes or FRR configuration is changed. The H4-R1 reassessment is read-only.
- The exact vendor artifact is rejected by the Malta loader with `relocation overflow`; the
  H3-qualified Malta reference module is used for the rehearsal, not forced.
- H4-R1 root cause: the original 37/27 failure was a **harness policy-placement defect**.
  The kernel's seg6 `ENCAP` input redirect encapsulates a forwarded service packet before
  netfilter `FORWARD`; the service-egress policy is now in mangle `PREROUTING` with
  ND/MLD/link-local allowances, and the post-decap inner chain uses the real ingress.
  No SRv6 implementation change was made.
- Two hardened full off-device rehearsals pass at **98 pass / 0 fail / 4 classified
  observations** each, and 12 repeated H4-F checkpoints pass at **184 pass / 0 fail
  (180 H4-F records plus 4 teardown records)**. The
  minimal reproduction is T0 **5/0** (SR-III-C positive control) and T1 **7/0** (minimal
  H4). The abort/preserve drill records `H4_ABORTED checkpoint=H4-B` with verified teardown;
  the inheritance probe is 6/0. The observations are two raw-injection `UNSUPPORTED` tool
  limitations, one `NATIVE_REJECTION` and one `NOT_QUALIFIED` extension-header case; none
  is counted as a security PASS. The original intermediate final-harness attempt remains
  preserved and classified as an H4-F negative-receiver/serial flake (the PTB/unreach
  ICMPv6 controls passed); it is not a PASS. The readiness/output residual is resolved:
  READY is published only after bind, IDs are unique, lifetime is bounded, exit status is
  recorded and outcomes are classified explicitly; a negative PASS requires an explicit
  TIMEOUT/exit 1 plus an independent ICMPv6 capture. A deliberately delayed-start
  reproduction confirms the old mechanism. The correction is harness-only; the candidate
  and SRv6 implementation are unchanged.
- Physical execution is not authorized; the owner gate is **prepared — awaiting owner**.
  No physical mutation; the stock-core validator residual remains unwaived; no security
  waiver, production-readiness or interoperability claim is made.

## H3 — 2026-12-01

- Execute the isolated physical H3 qualification on the production ER-X with the exact
  H2-qualified candidate: one insertion and one normal removal; H3-A to H3-E 151 pass /
  0 fail / 0 skip; actual SRH, End.DT6, End.X, TCP/UDP, isolation, PMTUD and ICMPv6
  evidence.
- Every checkpoint and post-removal production invariant comparison PASS; independent
  observer zero DOWN intervals; no severe kernel diagnostics; BGP 2/1 and both VXLAN
  interfaces intact; no persistent module or autoload; `/tmp/h3` staging removed.
- **H3 PASS for the isolated experiment.** Production readiness is false; the stock-core
  validator residual remains unwaived; recovery was not rehearsed; H4 was not started.
- The off-device harness, exact EdgeOS `ip` compatibility, Malta rehearsal, preserve-mode
  drill, invariant tooling and publication-safe evidence are recorded in `docs/phase-h3/`
  and `manifests/h3/`.

## Unreleased — SR-IV

- Establish the official repository structure, publication audit, licensing/provenance
  records, CI separation and publish the audited branches.
- Capture a read-only production baseline and a private recovery package; recovery
  readiness remains **PARTIAL** (live Ubiquiti documentation blocked, independent local
  recovery not verified, no rehearsal).
- Freeze the exact H2 candidate and refresh lifecycle evidence (18/18 KASAN, 18/18 debug);
  allocation-failure injection **NOT TESTED**.
- Record the insertion-only security scope and bounded H2 runbook; H2 remains
  unauthorized and blocked.
- Root-cause the missing FRR `mgmtd` process (shipped; the SR-III-C probe started only
  zebra/staticd); the FRR management runtime and SID programming remain **BLOCKED**.
- Record the SID anchor matrix (dummy available but unqualified) and that the
  restricted-firewall gap tests were **NOT EXECUTED**.
- Strategy B remains not selected and unqualified.

## SR-III-C — 2026-11-30

- Root-cause G6 route recovery as a harness ordering/source-pinning defect; corrected
  isolation 12/12 and independent reproduction 13/13.
- Root-cause G10 `-ENETUNREACH` as the 4.14 loopback route promotion stored in
  `dst.error`; End.DT6 with `dev eth0` forwards, Malta 11/11.
- Complete connected legacy/modern interop (G5) and expand lifecycle coverage under
  KASAN and lockdep/RCU-debug/kmemleak (G7 18/18 each; allocation-failure injection not
  tested).
- Measure the restricted firewall boundary (G8): locator/interface/inner-FORWARD model
  effective; SRH-presence negation not expressible; HBH native drop; SRH-less locator
  drop not separately measured.
- Trace FRR 10.7.1 SID programming (G9 BLOCKED): staticd-side model, empty SID table,
  missing `mgmtd`, unresolved management/northbound path.
- Compare Strategy B and define the H0-H6 single-device plan; H2 BLOCKED; ADR-0005.

## SR-III-B — 2026-11-30

- Build the exact vendor ABI artifact and instrumented kernels; execute gate-closure
  candidates. Main gates remain blocked; ADR-0004.

## SR-III — 2026-11-30

- Build instrumented legacy kernels, expand lifecycle/netfilter/functional evidence and
  close the gate with open security and FRR items; ADR-0003.

## SR-II — 2026-11-30

- Add the hardened standalone module, legacy/modern runtime harness and initial
  qualification evidence; 19/19 legacy suite; ADR-0002.

## SR-I — 2026-11-30

- Source-level feasibility, vendor ABI/provenance audit, symbol analysis and Strategy A/B/C
  evaluation; ADR-0001.
