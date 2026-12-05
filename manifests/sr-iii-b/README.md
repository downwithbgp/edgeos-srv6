# SR-III-B manifests

`gates.json` is the authoritative status. `artifacts.json` records exact artifact and
evidence hashes. `traceability.csv` maps the SR-III-B requirements to tests/evidence.

The evidence logs under `evidence/` are raw serial/build output. Logs from failed FRR
bring-up attempts are retained because they distinguish environment/dependency failures
from the final runtime result.

Status vocabulary: `PASS`, `FAIL`, `BLOCKED`, `NOT TESTED`. A test existing or a package
building is never recorded as runtime PASS.
