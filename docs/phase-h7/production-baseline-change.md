# H7 production baseline change observed during the continuation session

Status: **OBSERVED, NOT PERFORMED BY THIS SESSION; PHYSICAL MUTATION STOPPED.**

The physical H7 work in this continuation was bounded by the recorded
production baseline `/config/config.boot` SHA-256 `92aaf640…74cd`. At
2026-12-04 04:47:30 UTC the router's configuration was committed with a new
hash:

`de58ca9955423d733c7d5a84f8f80f1c73751e66191c6bab4947fc681089a2cc`

The file metadata and the presence of
`/config/config.boot.pre-legacyless-20261204T044522Z` show that the commit
was a `legacyless` configuration transaction by another actor, not an H7
harness mutation. The changed configuration contains no
`srv6`, `segment-routing` or `edgeos-frr` stanzas in a keyword scan; the
change appears unrelated to the SRv6 control plane.

No physical mutation was performed by this session after the change:

- the read-only receive-matrix preflight detected the baseline mismatch and
  failed closed before staging a module or installing a SID;
- no module, route, chain, package or runtime tree was installed by the
  receive-matrix attempt;
- the router's read-only state at the time of this record is: `all`,
  `default` and the underlay `seg6_enabled` all 0; no interface enabled; no
  `srv6_core`; no `seg6local`/proto-99 route; no H7 chain.

The earlier physical 26/26 boundary and 46/46 Option A verdicts remain valid
for the old baseline and are not retroactively changed. The router is **not**
at the recorded H7 baseline now. Any further physical work must re-baseline
with the owner, confirm the new configuration is intentional, and re-run the
resource/ownership preflight against the new hash.

This session does not revert the new configuration: it is not ours, it is
outside the H7 authorization boundary, and it may be an intentional
production deployment. The H7 receive-matrix physical execution is therefore
recorded as **NOT EXECUTED / BLOCKED BY BASELINE CHANGE**, not as a failure
of the receive mechanism.
