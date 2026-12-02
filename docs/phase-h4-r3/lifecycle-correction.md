# H4-R3 — execution-lifecycle correction and off-device requalification

Status: **OFF-DEVICE QUALIFICATION PASS. The staging-retention and authoritative-path
defects exposed by the authorized physical run are corrected and requalified. H4 remains
FAIL at the original execution, and the authorized R3 run remains not a compliant H4 PASS.
A renewed physical authorization request is prepared; no physical execution is performed
by this record.**

Execution commit: `b99faaf68ca76f1da79c6bba9cf8e9dd1ab6605a`. The exact candidate remains
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32` (19,452 bytes).
Machine-readable record:
[`../../manifests/h4-r3/lifecycle-correction.json`](../../manifests/h4-r3/lifecycle-correction.json).

## 1. Defects closed

1. **Authoritative harness path.** Setup, checkpoint execution, cleanup and
   module-reference collection now resolve the staged harness through one constant,
   `/tmp/h4/h4-legacy.sh` (`PHYSICAL_HARNESS` in `scripts/h4/physical_session.py`,
   `REMOTE_HARNESS` in `scripts/h4/run-physical.py`, and one `HARNESS` constant in
   `scripts/h4/run-rehearsal.py`). The extra-segment path
   `/test/h4/h4-legacy.sh` that produced `/tmp/h4/bin/h4/h4-legacy.sh` is gone.
2. **Staging retention.** `cleanup_guest()` never removes the staging. A cleanup
   RETAIN/FAIL, undrained module references, a failed normal `rmmod`, missing staging or
   an exception records `RETAINED` and preserves `/tmp/h4` as recovery tooling. Evidence
   collection is read-only with respect to staging.
3. **Ordered removal.** `cleanup_all()` removes `/tmp/h4` only after guest cleanup,
   module-reference drain, normal module removal, guest residual verification and host
   teardown have all succeeded; the post-teardown resource gate runs after removal. Any
   failure retains the staging and reports residual state.
4. **Existing-state guard.** `execute()` refuses to start when `/tmp/h4`, a loaded
   `srv6_core` or an experiment namespace is present, and skips the automatic teardown on
   that refusal. A failed run's retained recovery tooling cannot be overwritten or
   deleted by a retry.
5. **Parser and measurement.** The controller runs unfiltered `du -sk /tmp/h4` and the
   parser accepts only a complete `<n> /tmp/h4` line after CRLF handling. The allocated
   staging size and the total Shmem change are separate measurements.
6. **Abort classification.** A pre-mutation abort with no pre capture records
   `ER-X pre/post invariants` as `NOT_APPLICABLE` instead of a false comparison failure;
   the staging is removed normally when no cleanup failure occurred.

## 2. Fail-closed teardown order

1. Guest cleanup: experimental SID/service routes, protective boundary, namespaces,
   interfaces and temporary settings. `H4_LEGACY_CLEANUP PASS` is required.
2. Module-reference drain; `rmmod srv6_core` is attempted only at zero references.
3. Normal module removal verified; forced removal is never attempted.
4. Independent guest residual verification: no module, no `h4` namespace, no experiment
   route, and the staged harness still present.
5. ER-X post-invariants capture; evidence tar to Jayne; pre/post comparison when a pre
   capture exists.
6. Host teardown: exact SID/service routes, settings, interfaces, boundary set and
   protective boundary, then namespace removal.
7. Staging removal (`/tmp/h4`) only after steps 1–6 succeed.
8. Post-teardown resource gate after the staging is gone.

If any step fails, the staging and protective state are retained and the run is not a
compliant pass. Evidence collection does not authorize deletion.

## 3. Staging allocation versus Shmem

- Allocated staging size: **5,240 kB** (page-allocated package budget; planning estimate
  5,376 kB, tolerance 512 kB).
- Total Shmem change in the authorized run: approximately **5,444 kB** (5,036 → 10,480 kB
  in the recorded sample; a few kB variation exists between samples).
- The old command filtered `du` through `awk`, leaving a bare number, and the old parser
  matched a digit in the echoed pty buffer and reported 5 kB. The corrected parser is
  pinned by realistic echoed-terminal fixtures: CRLF output, the echoed `du` command, a
  bare `awk` output correctly refused, and a `Shmem:` line correctly refused.

## 4. Assertion accounting

The reported **167 PASS** is **136 enumerated H4-A through H4-G checkpoint assertions**
plus **31 lifecycle assertions** recorded outside the checkpoint bodies. The 3 teardown
FAIL records and 4 classified H4-G records are separate; 167 + 3 + 4 = 174.
See [`assertion-accounting.md`](assertion-accounting.md).

## 5. Off-device qualification

| Check | Result |
|---|---|
| Root end-to-end lifecycle test against the exact `/tmp/h4` layout | **6/6 PASS** — authoritative path, cleanup failure retention, recovery, undrained refs, evidence read-only, host-failure retention, nothing-staged |
| Malta cleanup-path drill (`--inject guest-cleanup-path`, A only) | **52 PASS / 0 FAIL / 10 classified**, rc=0 — invalid path rc=127, harness preserved, subsequent cleanup PASS, refs 0, normal `rmmod`, teardown PASS |
| Clean A-only reference run | **50 PASS / 0 FAIL / 10 classified**, rc=0 — normal drain and removal |
| Undrained-reference drill (`--inject guest-drain`, A only) | **45 PASS / 3 FAIL / 8 classified**, rc=1 — refs 1, removal deferred, no `rmmod` |
| Mandatory-checkpoint abort (`--inject-mandatory A`) | **50 PASS / 2 FAIL / 10 classified**, rc=1 — only H4-A started, teardown PASS |
| Resource-gate abort (`--inject-resource A`) | **33 PASS / 2 FAIL / 6 classified**, rc=1 — pre-A violation, no H4-A body, teardown PASS |
| Parser / session / staging / checkpoint / accounting tests | **28 + 36 + 17 + 6 = 87 tests PASS**; the root E2E adds 6 |
| `make check` | **rc=0** |
| Publication audit | **rc=0**, 0 high-severity findings |
| Independent review | Two passes; no blocking findings; should-fix items resolved |

The previous full A–G regression records remain unchanged; this phase did not rerun the
full A–G rehearsal. The targeted A-only runs exercise the corrected teardown path and the
existing checkpoint/resource guards.

## 6. Preservation and verdict

- The original physical H4 FAIL record (`manifests/h4/physical.json`) is unchanged.
- The authorized R3 run record (`manifests/h4-r3/physical-run.json`) and its private
  evidence are unchanged; the assertion accounting adds a new record only.
- No physical mutation, candidate change, transport change, resource-policy change,
  kernel change, persistent installation or production deployment was performed.
- H4 remains **FAIL** at the original execution; the R3 run remains **not a compliant H4
  PASS**. A single complete physical qualification may be requested under renewed owner
  authorization; see [`renewed-authorization-request.md`](renewed-authorization-request.md).
