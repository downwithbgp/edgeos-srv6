# SR-III-C manifests

`gates.json` is the authoritative SR-III-C status. `artifacts.json` records the
candidate module hashes and evidence-log hashes. `traceability.csv` maps the
SR-III-C requirements to gates and evidence.

Status vocabulary: `PASS`, `FAIL`, `BLOCKED`, `NOT TESTED`. Test existence,
source inspection and a successful build are never recorded as runtime PASS.
The overall G8 PASS applies to the restricted PREROUTING/interface/inner-
FORWARD model; the subgate FAILs (SRH-presence negation, Hop-by-Hop delivery,
outer INPUT/FORWARD as a boundary) are explicit constraints, not a claim that
the model is complete for every packet form.

The stock-core security residual is unwaived. H2 is blocked and no hardware
level is authorized. The final decision is ADR-0005.
