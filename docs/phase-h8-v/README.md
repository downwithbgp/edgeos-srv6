# H8-V — upstream SRv6 PMTUD candidate qualification

This phase turns the H8-IV SRv6 LWT PMTU corrections into a maintainable,
independently reviewable upstream submission candidate, and stops at the
owner's submission-review gate.

The submission candidate is **Condition A only**, with its own standalone
regression test.  Condition B is **experimental and is not submitted**: the
supplementary review found an unresolved routing-context ambiguity when
identical inner addresses, first SID and tunnel source exist across VRFs.
The experimental B record is preserved separately.

The work is off-device.  There is no production change, no ER-X mutation, no
kernel deployment on production systems, no release, tag, merge or security
waiver, and no upstream submission or maintainer contact.  D2
`RECOVERY_REQUIRED` remains binding.

## Results

- [results.md](results.md) — A-only verdicts, final series, selftest
  before/after, regression status, historical attribution and known
  limitations.
- `../manifests/h8-v/upstream-refresh.md` — refreshed upstream survey,
  exact H8-IV before/after and the remaining blockers.
- `../manifests/h8-v/evidence/h8iv-exact-summary.txt` — exact H8-IV
  kernel/test identities and before/after results.
- `../manifests/h8-v/baseline.md` — exact target trees, configs and toolchain.
- `../manifests/h8-v/patch-series.md` — final A-only two-patch series,
  recipients and submission-gate assessment.
- `../manifests/h8-v/review.md` — independent review, supplementary findings
  and resolutions.
- `../manifests/h8-v/selftest.md` — standalone A results and the experimental
  combined A/B records.
- `../manifests/h8-v/experimental-condition-b.md` — experimental Condition B
  design and the open issues that keep it out of the submission.
- `../manifests/h8-v/verdicts.json` — machine-readable verdicts.
- `../manifests/h8-v/evidence/` — sanitized logs and command records.

Kernel patches remain outside the EdgeOS source tree under
`/home/vadim/linux-devel/patches-h8v-a3/`; they are not committed here.
