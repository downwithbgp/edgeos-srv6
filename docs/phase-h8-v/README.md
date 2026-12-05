# H8-V — upstream SRv6 PMTUD candidate qualification

This phase turns the H8-IV SRv6 LWT PMTU corrections into a maintainable,
independently reviewable upstream submission candidate, and stops at the
owner's submission-review gate.

The work is off-device.  There is no production change, no ER-X mutation, no
kernel deployment on production systems, no release, tag, merge or security
waiver, and no upstream submission or maintainer contact.  D2
`RECOVERY_REQUIRED` remains binding.

## Results

- [results.md](results.md) — verdicts, final series, selftest before/after,
  regression status, historical attribution and known limitations.
- `../manifests/h8-v/baseline.md` — exact target trees, configs and toolchain.
- `../manifests/h8-v/patch-series.md` — final three-patch series, recipients
  and submission-gate assessment.
- `../manifests/h8-v/review.md` — independent review, findings and resolutions.
- `../manifests/h8-v/selftest.md` — exact selftest runs and results.
- `../manifests/h8-v/verdicts.json` — machine-readable verdicts.
- `../manifests/h8-v/evidence/` — sanitized logs and command records.

Kernel patches remain outside the EdgeOS source tree under
`/home/vadim/linux-devel/patches-h8v/`; they are not committed here.
