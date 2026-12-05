# H6 — native EdgeOS SRv6 extension

Status: **OFF-DEVICE QUALIFIED; H6-P PHYSICAL CAMPAIGN PARTIAL.** Native package, CLI and forwarding passed physically; rate limit failed; security/lifecycle/reboot remain incomplete. See [`../phase-h6-p/`](../phase-h6-p/). H5 remains
PARTIAL — MEASURED AND SAFETY-LIMITED; H2, H3 and H4 remain PASS. H6 does not
authorize a physical package installation, persistent router configuration,
external SID exposure, H7, merge, release or tag.

## Deliverables

| Path | Purpose |
|---|---|
| [`../../spec/h6/requirements.md`](../../spec/h6/requirements.md) | Requirements and acceptance criteria |
| [`../../spec/h6/design.md`](../../spec/h6/design.md) | Architecture, lifecycle, firewall and package design |
| [`architecture.md`](architecture.md) | Implementation architecture |
| [`configuration.md`](configuration.md) | Native `service srv6` configuration model |
| [`security.md`](security.md) | Boundary ownership, ordering and residual risks |
| [`packaging.md`](packaging.md) | Two-package build and lifecycle |
| [`operations.md`](operations.md) | Status, reconcile, withdraw and diagnostics |
| [`qualification.md`](qualification.md) | Off-device evidence and deferred physical test |
| [`limitations.md`](limitations.md) | Explicit non-claims and limitations |
| [`../../examples/h6/`](../../examples/h6/) | Valid/invalid JSON examples and a config fragment |

## Implementation

- Native EdgeOS templates under `templates/service/srv6/` and
  `templates/op/show/srv6/`.
- A self-contained Perl reconciler at
  [`../../src/h6/vyatta-srv6`](../../src/h6/vyatta-srv6) with JSON and
  `my_cli_shell_api` configuration sources.
- Owned state, journal, snapshots and residue under `/var/lib/edgeos-srv6/`.
- A measured H4-derived `EDGEOS-SRV6-BOUNDARY` + `EDGEOS-SRV6-INNER` policy
  with head jumps and a commit post-hook.
- Separate `edgeos-srv6-kmod` (mipsel) and `edgeos-srv6` (all) Debian
  packages built by [`../../scripts/h6/build-package.sh`](../../scripts/h6/build-package.sh).

## Evidence

The off-device suites (`test/h6/`) currently cover validation,
idempotency, the H4 command graph, withdrawal, firewall ownership,
rollback, interrupted operations, module references, read-only
status/show commands and package lifecycle. They are implementation,
off-device, emulated-configuration and package-fixture evidence only.
The exact qualified artifact is size 19,452 and SHA-256
`25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32`.

No hardware qualification, production security readiness or general SRv6
standards compliance is claimed.
