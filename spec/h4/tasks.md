# H4 tasks

Status: **PREPARATION IN PROGRESS — AUTHORIZATION GATE NOT YET REACHED.** No physical
mutation has been performed. The physical tasks below are not authorized.

## Phase 1 — Evidence preservation (complete)

- [x] Verify the H3 manifest checker, physical packet hashes, check counts and taint record.
- [x] Confirm the execution-to-evidence commit relationship (`032f489` → `e4dc4b8`).
- [x] Record taint as bitmask `0x1001` (`P|O`), distinguishing the pre-existing H2 taint from
  the module-specific `O` sysfs taint.
- [x] Account for all 151 H3 checks: 9 + 23 + 38 + 43 + 19 = 132 checkpoint checks,
  plus the 19 teardown/invariant checks recorded at the end of the physical log.
- [x] Do not repeat H3.

## Phase 2 — Read-only discovery (complete)

- [x] Inspect ER-X ports, switch membership, VLAN membership, management path, firewall
  hooks, VXLAN endpoints and route state with read-only commands.
- [x] Inspect Jayne's NIC, virtualization role, namespaces, bridges, VXLAN endpoints and
  route state with read-only commands.
- [x] Confirm the existing isolated lab VXLAN underlay is reachable in both directions.
- [x] Establish that the unused ports have no path to Jayne and that a new VLAN would need
  an Unraid change; select the existing lab overlay as the least invasive transport.
- [x] Confirm that the lab overlay has no interface firewall and that H4 boundary rules will
  be required.

## Phase 3 — Specification and design (complete)

- [x] Write `spec/h4/requirements.md`, `design.md` and `tasks.md`.
- [x] Record the transport selection rationale, the temporary-new-VXLAN fallback and the
  single-peer/source-trust assumption.
- [x] Record the two-service-network topology, overlapping prefix, main-table decoy,
  SID/table plan, global End.X next hops, non-reserved route protocol tag and
  documentation-prefix addressing.
- [x] Record the MTU budget (1430 overlay, 128-byte one-segment overhead, 1200-byte normal
  payload, 1280-byte PTB service link).
- [x] Record the boundary model, the PREROUTING-vs-INPUT/FORWARD distinction, the source
  restriction, the SRH-less and extension-header limitations, the SRH-less PASS criteria,
  the namespace containment assessment and the stock-core residual assessment.
- [x] Record the exact temporary ER-X firewall rule plan and the separate authorization it
  requires.
- [x] Address the independent review's blocking and should-fix findings.

## Phase 4 — Harness and rehearsal (PASS)

- [x] Adapt the H3 Malta runner and the SR-III-C connected harness into the H4 two-endpoint
  harness.
- [x] Build a separate `.work/h4/linux-malta-ubnt` tree with `CONFIG_LOCALVERSION="-UBNT"`
  and `CONFIG_LOCALVERSION_AUTO=n`; the exact artifact is rejected by the Malta loader with
  `relocation overflow`, so the H3 Malta reference build is used, not forced.
- [x] Add the IPv6 netfilter modules and the exact EdgeOS `ip6tables` runtime to the Malta
  initramfs; the boundary negatives run on MIPS.
- [x] Execute the full and focused rehearsals and preserve the evidence.
- [x] Record the `tunsrc`, dedicated `h4a0` anchor, per-device `seg6_enabled`, service-veth
  addressing and Jayne `H4_HOSTFWD` findings.
- [x] Root-cause the 37/27 failure: seg6 `ENCAP` input redirect before `FORWARD` plus the
  wrong service-egress hook; corrected the policy placement and the inner-chain ingress.
- [x] Re-run H4-A..H4-G to PASS: two hardened runs at 98 pass / 0 fail / 4 classified
  observations; 12 repeated H4-F checkpoints at 184 pass / 0 fail (180 H4-F records plus 4 teardown records); preserve the evidence.
- [x] Harden the H4-F negative receiver: readiness from the target namespace's UDP6 socket
  table, unique test IDs, a bounded lifetime watchdog, real exit-status collection and
  explicit outcome classification; missing output is never counted as non-delivery.
- [x] Reproduce the original flake signature with a deliberately delayed receiver start
  (`manifests/h4/evidence/rehearsal-flake-repro.log`).
- [x] Re-run the abort drill (`H4_ABORTED checkpoint=H4-B`, verified teardown) and normal
  removal; verify sysctls, tunsrc, routes, links, namespaces and module absence. Evidence:
  `manifests/h4/evidence/abort-drill.log`.
- [x] Re-review the harness and evidence.

## Phase 5 — Authorization package (PASS — AWAITING OWNER)

- [x] Write `docs/phase-h4/README.md`, `topology.md`, `security-boundary.md`, `rehearsal.md`,
  `root-cause.md`, `transport-reassessment.md`, `runbook.md` and `results.md`.
- [x] Write `manifests/h4/candidate.json`, `gates.json`, `rehearsal.json` and `README.md`.
- [x] Add `scripts/ci/check-h4-manifests.py` and wire it into `make check`.
- [x] Update the documentation index, root README and CHANGELOG.
- [x] Run `make check`, the publication audit and the independent diff review.
- [x] Commit and push the preparation work to the existing draft PR.
- [ ] **Stop at the H4 authorization gate.**

## Phase 6 — Owner authorization (blocking)

- [ ] Owner confirms the maintenance window and remains present.
- [ ] Owner confirms an independent production observer.
- [ ] Owner confirms the SR-IV-B portable recovery package and independent recovery access.
- [ ] Owner confirms no concurrent VXLAN, SADR, FRR or other qualification work.
- [ ] Owner approves temporary use of the existing isolated lab VXLAN as the H4 transport,
  with no VXLAN or SADR configuration change, or selects the temporary-new-VXLAN fallback.
- [ ] Owner confirms the overlay is a single-peer trusted segment and that no other host or
  experiment can inject VNI 900.
- [ ] Owner separately approves the exact temporary ER-X mangle/filter additions in the
  production firewall tables.
- [ ] Owner explicitly acknowledges that `all.seg6_enabled=1` on the ER-X is production-wide
  for the window and is scoped only by the H4 locator/source boundary.
- [ ] Owner explicitly acknowledges active SRv6 service with the unwaived stock-core
  validator residual; no security waiver is granted.
- [ ] Owner confirms the maximum duration, packet limits and abort authority.
- [ ] Record the authorization in `manifests/h4/gates.json`.

## Phase 7 — Physical execution (not authorized)

Execute sequentially, aborting at the first failure. Do not retry automatically.

- [ ] P0 read-only baseline and candidate/recovery verification.
- [ ] H4-A underlay.
- [ ] H4-B ER-X to Jayne.
- [ ] H4-C Jayne to ER-X.
- [ ] H4-D multi-segment End.X/End.DT6.
- [ ] H4-E service separation with overlapping prefixes.
- [ ] H4-F withdrawal, recovery, ICMPv6 unreachable, PTB and PMTUD.
- [ ] H4-G boundary enforcement, SRH-bearing/SRH-less, fragments and extension headers.
- [ ] Teardown, normal module removal, invariant comparison and private-log preservation.
- [ ] Decision gate: record PASS/FAIL for the isolated H4 scope. Do not proceed to H5.

## Hard stops

- No physical mutation before Phase 6 completes.
- No forced module loading or removal.
- No production route, BGP, Kubernetes, VXLAN, SADR or firmware change.
- No FRR activation during physical H4.
- No publication of private underlay addressing, credentials or raw production captures.
- No merge, release, tag or binary publication.
