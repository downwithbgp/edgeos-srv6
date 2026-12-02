# H4 tasks

Status: **PHYSICAL EXECUTED — H4 DECISION FAIL AT H4-A; B–G PASS; DECISION GATE REACHED.**
No H5. The exact candidate was inserted once and removed normally; teardown and production
invariants passed. See `docs/phase-h4/results.md`.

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

## Phase 6 — Owner authorization (complete)

- [x] Owner confirmed the maintenance window and remained physically present.
- [x] Owner confirmed an independent production observer.
- [x] Owner confirmed the SR-IV-B portable recovery package and independent wired recovery
  access.
- [x] Owner confirmed no concurrent VXLAN, SADR, FRR or other qualification work.
- [x] Owner approved temporary use of the existing isolated lab VXLAN, with no VXLAN or
  SADR configuration change.
- [x] Owner confirmed the overlay is a single-peer trusted segment and that no other host or
  experiment can inject VNI 900.
- [x] Owner separately approved the exact temporary ER-X mangle/filter additions in the
  production firewall tables.
- [x] Owner confirmed the `seg6_enabled` pinning/restoration and that IPv6 forwarding
  (`all` and the overlay) was the authorized change.
- [x] Owner explicitly acknowledged active SRv6 service with the unwaived stock-core
  validator residual; no security waiver was granted.
- [x] Owner confirmed the maximum duration, packet limits and abort authority.
- [x] Recorded the authorization in `manifests/h4/gates.json` and
  `manifests/h4/candidate.json`.

## Phase 7 — Physical execution (complete; H4 FAIL at H4-A)

Executed sequentially under the committed runbook; no automatic retry.

- [x] P0 read-only baseline and candidate/recovery verification: exact candidate hash and
  size; portable recovery package `sha256sum -c` PASS; no concurrent qualification;
  resources recorded.
- [x] H4-A underlay: **FAIL** — 16 pass / 1 fail. The ER-X→Jayne ICMPv6 check's `ping6 -W`
  form was rejected by the EdgeOS userland (`Invalid command`); the reverse direction and
  the other 16 checks passed.
- [x] H4-B ER-X→Jayne: PASS 7/0 (UDP/TCP, outer SRH, inner capture, allow counter).
- [x] H4-C Jayne→ER-X: PASS 7/0.
- [x] H4-D multi-segment End.X/End.DT6: PASS 5/0.
- [x] H4-E service separation: PASS 27/0.
- [x] H4-F withdrawal/recovery/PTB/PMTUD/unreachable: PASS 15/0.
- [x] H4-G boundary: PASS 30/0 + 4 classified observations.
- [x] Teardown, one normal `rmmod`, invariant comparison and private-log preservation:
  PASS 25/25; module removed; ER-X pre/post INVARIANTS PASS; no h4 state; private evidence
  on Jayne.
- [x] Decision gate: **FAIL** recorded for the isolated H4 scope. No H5; no merge, tag,
  release, persistent installation or production deployment.

## Hard stops

- No physical mutation before Phase 6 completes.
- No forced module loading or removal.
- No production route, BGP, Kubernetes, VXLAN, SADR or firmware change.
- No FRR activation during physical H4.
- No publication of private underlay addressing, credentials or raw production captures.
- No merge, release, tag or binary publication.
