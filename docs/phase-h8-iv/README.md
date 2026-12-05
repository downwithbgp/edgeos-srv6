# H8-IV — Linux SRv6 PMTUD correction and upstream preparation

This phase builds a technically defensible upstream Linux correction for the
SRv6 LWT PMTU defect established by H8-III, while preserving the H8-II
functional baseline and all published qualification evidence.

## Results

- [results.md](results.md) — baseline, reproduction, Condition A/B verdicts,
  selftest, regression status, risks and proposed patch series.
- `../manifests/h8-iv/verdicts.json` — machine-readable verdicts.
- `../manifests/h8-iv/patch-series.md` — candidate upstream series and
  submission-gate assessment.
- `../manifests/h8-iv/baseline.md` — exact Linux source, config and toolchain.
- `../manifests/h8-iv/evidence/` — H8-III verification closure, baseline
  defect, corrected Condition A/B and selftest evidence.

## Boundaries

The work is off-device. There is no production change, no ER-X mutation, no
kernel deployment on production systems, no release, tag or merge, and no
upstream submission or maintainer contact. D2 `RECOVERY_REQUIRED` remains
binding. The 1436-byte deployment mitigation remains documented until a
corrected configuration is qualified.
