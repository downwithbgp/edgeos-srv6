# H4-R3 — independent review record

Status: **REVIEWED — blocking findings resolved.** The review covered the physical
execution controller, the checkpoint/resource enforcement, the EdgeOS compatibility
adapter, the session parser, the evidence/cleanup behaviour and the R3 records. No
physical execution was reviewed because none was performed.

## 1. Scope

- `scripts/h4/run-physical.py` — staging, preflight, resource gates, evidence collection,
  teardown, owner guard, production invariants.
- `scripts/h4/run-rehearsal.py` — `checkpoint_run`, `resource_gate`, injections, logging.
- `scripts/h4/physical_session.py` — CRLF/whole-line tokens, buffer framing, path rewrite,
  resource parsing.
- `test/h4/h4-ping6`, `test/h4/test-h4-ping6.sh`, `test/h4/h4-legacy.sh`.
- `manifests/h4-r3/*`, `manifests/h4/evidence/h4-legacy.physical.sh`,
  `scripts/ci/check-h4-manifests.py`.
- `docs/phase-h4-r3/*`, `spec/h4-r3/*`, and the preservation of the original physical FAIL.

## 2. Blocking findings and resolution

| Finding | Resolution |
|---|---|
| The staging hash check compared the expected constant against a value the guest echoed back, so any staged file passed | The guest now prints `sha256sum` of the three staged files and each line is matched by full path; `rc` is honoured (`run-physical.py`, staging hash verification) |
| The "module not present after insmod" guard could never fire because the echoed command contained the module name | The check now requires `rc == 0` and a line-anchored `/proc/modules` match |
| `make check` compared the immutable physical record's harness hash with the live, corrected harness | The executed harness is archived byte-exactly as `manifests/h4/evidence/h4-legacy.physical.sh` (`f46d16cc…`) and the checker binds the record to that archive; `physical.json` is not edited |
| Preflight used substring tests on guest output, so `MODULE_ABSENT`, `NS_ABSENT` and `CLEAN` matched the echoed command and the stale-state refusals were vacuous | All three now use the whole-line token helper; the regression that introduced the helper covers exactly this class |

## 3. Should-fix findings and resolution

| Finding | Resolution |
|---|---|
| `compare_erx()` could compare a previous run's evidence tar | It now takes the evidence path returned by this run's `collect_evidence()`, fails when it is `None`, and clears the extraction directory first |
| The physical session did not export `H4_TEST_PREFIX`, so cleanup deleted only the reference route | The prefix is exported in the root session and the harness removes `H4_TEST_PREFIX` from table 100 |
| The records claimed the staging "prunes unused runtime files" | No pruning is implemented; the records now state only the measured duplicate-tar removal (15,831,040 bytes) |
| Teardown on a guest exception skipped evidence collection and staging removal | Both are attempted in the exception path, so evidence survives exactly the failure the controller exists for |
| Resource gate treated missing ER-X storage as `NOT_APPLICABLE` | The exemption is now explicit and reference-only (`REFERENCE_GUEST`); the physical path fails closed |
| `df` parsing hard-coded mount names | `parse_erx_resource` parses by mount point and is pinned by a fixture test |
| Missing automated coverage of the abort, resource gate and owner guard | `scripts/h4/test_checkpoint_contract.py` (11 tests) is wired into `make check` |
| Documentation links pointed at records that did not exist | This record, `regression.md`, `runbook.md`, `authorization-package.md` and `manifests/h4-r3/regression.json` are published |

## 4. Nits addressed

- The driver's Malta module-removal check now uses the same whole-line token helper.
- The physical work directory is created only in the guarded entry points, not at import.
- Dead `--preserve` handling in the controller was removed.
- Test counts in the records were corrected.

## 5. Defect found by the regression, not the review

The first final-tree validation batch failed teardown with `name 'line_token' is not
defined` — the driver used the new helper without importing it. The import was added and
the entire batch (two complete runs plus five drills) was repeated on the corrected tree.
The failing batch is retained in the private work directory and is not used as evidence.

## 6. Residual risks

- The ER-X userspace cannot be fully reproduced off-device; the wrapper is qualified
  against the staged EdgeOS ping binary and the exact option set, and the physical
  preflight re-checks the staged wrapper hash.
- Raw-injection and extension-header observations remain classified, not security PASS.
- The stock-core validator residual remains unwaived.
- No physical retry, kernel change, transport change, waiver or persistent installation is
  part of R3; the next step is the renewed owner authorization gate.

Reviewer: independent review subagent (deepseek-flash, maximum effort), run on the full
uncommitted R3 diff. Two review passes were used: the first found the blocking items above,
the second was folded into the final verification described in
[`regression.md`](regression.md).
