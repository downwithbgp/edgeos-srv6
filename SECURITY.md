# Security policy

## Status

This is an experimental research repository. There is **no supported production
version**, no security waiver and no deployment approval. The stock-core SRv6 validator
residual remains unwaived. Do not deploy this code on a production router.

## Reporting a vulnerability

Use the repository's private security-advisory feature (GitHub **Security → Report a
vulnerability**). Do not open a public issue for a vulnerability, and do not include
production router configurations, credentials, addresses, packet captures or recovery
material in any report.

If private advisories are unavailable, contact the repository owner through their GitHub
profile and ask for a private channel. Do not send secrets in the first message.

Include:

- affected file/commit and the qualification layer (build, generic x86-64, Malta MIPS,
  FRR runtime, documentation);
- a minimal reproduction that uses synthetic addresses and lab fixtures;
- whether the issue is reachable through the restricted model (destination locator,
  ingress interface, inner forwarding) or only through an unsupported configuration.

## Known residual risks

These are documented limitations, not waivers:

- The stock Linux 4.14.54 SRv6 core contains post-release validation gaps. The local
  module adds hardening, but the stock core is not replaced.
- SRH-presence negation is not expressible with the stock `rt` matcher. The restricted
  model relies on destination-locator prefix and ingress-interface policy.
- SRH-less End.DT6 is accepted by the data plane. Firewall policy must drop locator-prefix
  traffic that is not explicitly permitted.
- Hop-by-Hop-before-SRH and some extension-header combinations are dropped by the native
  stack before the SID. They are not a firewall bypass, but they reduce observable
  coverage.
- First/non-first-fragment and fragmented-encapsulated-traffic coverage is incomplete.
- HMAC is out of scope for the constrained trusted-domain model.
- Namespace isolation does not protect against shared-kernel faults, panics or deadlocks.
- FRR 10.7.1 integration is incomplete; no SID route install has been demonstrated.
- Physical MT7621 execution has not been performed.

See [`docs/phase-sr-iii-c/g8-boundary.md`](docs/phase-sr-iii-c/g8-boundary.md),
[`docs/phase-sr-iii-c/g7-lifecycle.md`](docs/phase-sr-iii-c/g7-lifecycle.md) and
[`docs/architecture/ADR-0005-sr-iii-c-decision.md`](docs/architecture/ADR-0005-sr-iii-c-decision.md).

## Scope

In scope: the standalone module source, build scripts, test harnesses, manifests,
publication tooling and documentation in this repository.

Out of scope: the vendor firmware and kernel (report to the vendor), upstream Linux
(report upstream), FRR (report upstream), and any deployment that ignores the documented
constraints.

## Disclosure

There is no bug bounty. Good-faith reports that respect the private channel and avoid
production data will be acknowledged. Fixes are made on a research branch and are not
represented as production-ready.
