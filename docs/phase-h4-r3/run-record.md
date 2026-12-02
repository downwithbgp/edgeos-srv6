# H4-R3 — authorized physical run record (revised policy)

Status: **EXECUTED — H4-A THROUGH H4-G MANDATORY ASSERTIONS PASS; THE IN-RUN TEARDOWN
FAILED ON A CONTROLLER DEFECT; RESIDUAL STATE WAS CLEANED BY THE QUALIFIED PROCEDURE AND
INDEPENDENTLY VERIFIED. THIS IS NOT A COMPLIANT H4 PASS.**

The run was authorized on published HEAD `8d636d4b688bf6c4eba3dd9b71e5b37c509acdfe` under
the owner-approved experimental policy (starting 80 MiB, pre-insertion 72 MiB, warning
64 MiB, hard abort 48 MiB). Machine-readable record:
[`../../manifests/h4-r3/physical-run.json`](../../manifests/h4-r3/physical-run.json).
Private evidence: `~/edgeos-srv6-private/h4/run` on Jayne.

## 1. Preflight and resource gates

- Preflight PASS: module absent, no experiment namespaces (ER-X or Jayne), `/tmp/h4`
  clean, target utilities hash-verified; `MemAvailable` 115,340 kB, `oom_kill` 0, no
  allocation-failure diagnostics.
- Starting gate PASS `mem=114,824 kB`; pre-staging headroom PASS (requirement 81,920 kB,
  the phase minimum was binding).
- Staging: estimate 5,376 kB; the measured Shmem rise was about 5,440 kB. The staging
  size parser reported 5 kB because it matched the echoed pty buffer instead of the `du`
  output line; the phase-minimum gate was binding, so the gate decision was unaffected.
  The parser is fixed and tested.
- Pre-mutation gate PASS `mem=109,744 kB`; pre-insertion headroom PASS (requirement
  73,728 kB). One normal `insmod`.
- Runtime `MemAvailable` 108,472–108,576 kB, always above the 64 MiB warning and the
  48 MiB hard floor; no warnings, no OOM, no allocation-failure diagnostics.

## 2. Checkpoint results (all mandatory assertions)

| Checkpoint | Result |
|---|---|
| H4-A | **21 PASS / 0 FAIL** — including the corrected bidirectional native IPv6 underlay assertion |
| H4-B | 11 PASS / 0 FAIL |
| H4-C | 11 PASS / 0 FAIL |
| H4-D | 9 PASS / 0 FAIL |
| H4-E | 31 PASS / 0 FAIL |
| H4-F | 19 PASS / 0 FAIL |
| H4-G | 34 PASS / 0 FAIL, plus 3 `OBSERVED` and 1 `NOT_QUALIFIED` (the preserved boundary observations) |
| **Total** | **167 PASS / 3 FAIL / 4 classified** — the three FAILs are teardown records |

## 3. Teardown failure and recovery

The in-run teardown failed because the cleanup and `module-refs` commands addressed
`/test/h4/h4-legacy.sh` as `/test/h4/h4-legacy.sh` with an extra `h4` segment; the
physical rewrite mapped that to `/tmp/h4/bin/h4/h4-legacy.sh`, which does not exist. The
controller then collected evidence (5,509,120 bytes) before removing the staging, recorded
`FAIL` for the guest cleanup, module removal and residual state, and left the module
(`srv6_core`, refcount 7), four experiment namespaces and table-100 routes loaded.

Immediately after the run the qualified recovery procedure was applied:

- the staged harness was restored from the evidence tar;
- `sh /tmp/h4/h4-legacy.sh cleanup` returned **`H4_LEGACY_CLEANUP PASS`**;
- the module references drained to 0, `rmmod srv6_core` returned 0, and the module is
  absent;
- 0 experiment namespaces, 0 experiment routes and no `/tmp/h4` remain; forwarding is 1
  and the taint is unchanged at 4097;
- the independent observer recorded 192 samples with **0** router/internet outages, and
  the production invariants were unchanged.

The host-side teardown records (routes, namespaces, promiscuity, boundary set, production
invariants) all passed within the run; only the ER-X guest cleanup path was affected.

## 4. Defects corrected after the run

Commit `0430f254738fbaba6799ed8c420fb7e5240bfb99`:

- the teardown and `module-refs` calls now use `/test/h4-legacy.sh` (mapping to the staged
  `/tmp/h4/h4-legacy.sh`), and the abort-path fixture uses the corrected path;
- the staging measurement is anchored to the `du` output line, ignoring the echoed
  buffer; tests pin both the parse and the committed path.

`make check` passes on the corrected tree.

## 5. Verdict and preservation

The functional qualification is complete: **every mandatory assertion in H4-A through
H4-G passed**, including the corrected bidirectional underlay assertion that failed in the
original physical execution. However, the H4 PASS criteria require one complete compliant
execution with the teardown requirement satisfied; the in-run teardown failed on the
controller defect, and the later qualified cleanup — although it restored the router and
verified the absence of residual state — is not part of that execution. **The run is
therefore not a compliant H4 PASS.**

The original physical H4 **FAIL** record (`manifests/h4/physical.json`) and the previous
pre-mutation abort record are unchanged; neither is reclassified. No automatic retry
follows. A further attempt requires renewed owner authorization and a controller build
from `0430f25` or later. No H5, merge, tag, release, persistent installation or production
deployment is authorized.
