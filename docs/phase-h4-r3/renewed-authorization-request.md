# H4-R3 — renewed physical authorization request

Status: **REQUESTED — awaiting explicit owner authorization. No physical execution is
authorized by this document.** The execution-lifecycle correction is complete and
off-device qualified. One complete physical H4 qualification is requested under the
unchanged candidate, transport, mutation manifest and resource policy.

## 1. Identity

| Item | Value |
|---|---|
| Execution commit | `b99faaf68ca76f1da79c6bba9cf8e9dd1ab6605a` |
| Candidate module | SHA-256 `25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`, 19,452 bytes |
| Candidate changed | **No** — the H2/H3-qualified artifact is unchanged |
| Transport | **Unchanged** — macvlan private attach on the existing isolated lab VXLAN |
| Mutation manifest | **Unchanged** — [`../../manifests/h4/mutations.json`](../../manifests/h4/mutations.json) |
| Resource policy | **Unchanged** — owner-approved 80/72/64/48 MiB experimental guardrails |
| Checkpoint enforcement | **Unchanged** — mandatory FAIL/resource abort prevents the next checkpoint |
| Firewall policy | **Unchanged** — exact H4_BOUNDARY/H4_INNER ownership and ordering |
| Teardown ordering | **Corrected and requalified** — fail-closed; staging retained on failure |
| Previous physical run | `8d636d4` → 167 PASS / 3 teardown FAIL / 4 classified; **not a compliant H4 PASS** |
| Original physical FAIL | `585d064` → H4-A FAIL; **unchanged and not reclassified** |

## 2. What changed since the authorized run

- The staged harness has one authoritative remote path, `/tmp/h4/h4-legacy.sh`, used by
  setup, checkpoint execution, cleanup and module-reference collection.
- The controller never removes `/tmp/h4` on a failed cleanup, undrained module-reference
  count, failed normal `rmmod`, missing staging or exception. Evidence collection is
  read-only with respect to staging.
- `/tmp/h4` is removed only after guest cleanup, module drainage, normal module removal,
  guest residual verification and host teardown succeed; the post-teardown resource gate
  follows removal.
- A new execution refuses to start over retained staging/module/namespace state and skips
  the automatic teardown on that refusal.
- The staging parser uses unfiltered `du -sk /tmp/h4` and an anchored `<n> /tmp/h4` line;
  allocated size and Shmem change are distinct measurements.
- The pre-mutation abort path records `ER-X pre/post invariants` as `NOT_APPLICABLE` when
  no pre capture exists; it does not falsely retain staging.

Qualification evidence: [`lifecycle-correction.md`](lifecycle-correction.md);
`make check` rc=0; publication audit rc=0 with 0 high findings; two independent review
passes with no blocking findings.

## 3. Requested scope

One complete physical H4 qualification on execution commit
`b99faaf68ca76f1da79c6bba9cf8e9dd1ab6605a`:

1. Read-only preflight (`--preflight`) PASS.
2. One normal `insmod` of the exact candidate.
3. H4-A through H4-G under the existing mandatory-checkpoint and resource gates.
4. The corrected automated teardown in the same execution.
5. No additional physical mutations, no candidate substitution, no transport redesign and
   no resource-policy change.

**H4 PASS requires every mandatory assertion and the automated teardown to succeed within
the same compliant execution. There is no automatic retry.** A failure stops at the H4
decision gate; the owner decides whether a new authorization is requested.

## 4. Required owner confirmations

Before `H4_PHYSICAL_AUTHORIZED=1` is set, the owner must confirm:

1. `owner_confirmed` — this exact execution commit is authorized.
2. `maintenance_window` — the agreed window is open.
3. `owner_present` — the owner is present for the run.
4. `local_power_access` — local power access is available.
5. `independent_wired_recovery` — wired recovery is available and tested.
6. `independent_observer` — an independent observer records the evidence.
7. `single_peer_overlay_confirmed` — the overlay has exactly one configured peer.
8. `recovery_package_verified` — the recovery package is verified.
9. `recovery_rehearsed` — must remain **false**; the recovery path is not rehearsed on
   production.
10. `current_recovery_confirmed` — the previous residual state remains cleaned and the
    controller's existing-state guard has been verified.

## 5. Execution command

```sh
python3 scripts/h4/run-physical.py --preflight

H4_PHYSICAL_AUTHORIZED=1 python3 scripts/h4/run-physical.py --execute \
  --execution-head b99faaf68ca76f1da79c6bba9cf8e9dd1ab6605a
```

`--preserve` is refused on the production path; the fail-closed teardown always runs.
`--summary-out` must stay outside the repository.

## 6. Stop conditions

- Any mandatory assertion or resource-gate failure stops before the next checkpoint and
  still runs the fail-closed teardown.
- Any cleanup failure retains `/tmp/h4` and the protective state; the run is reported as
  residual/failed, never as a compliant pass.
- No forced module removal, no reboot, no automatic retry.
- Stop at the H4 decision gate. No H5 execution, kernel change, persistent installation,
  production deployment, security waiver, merge, tag or release is part of this request.
