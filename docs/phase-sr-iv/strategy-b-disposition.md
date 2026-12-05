# SR-IV Strategy B disposition

Status: **Strategy A remains preferred; Strategy B is not selected and remains
unqualified.**

## Decision

- Strategy A — the standalone GPL module against the exact vendor kernel, leaving the
  vendor kernel and `ipv6.ko` in place — remains the reference architecture.
- Strategy B — rebuilding or replacing the vendor `ipv6.ko` with a hardened integrated
  implementation — is **not selected**.
- No new Strategy B feasibility study was performed in SR-IV. The SR-III-C comparison is
  the evidence of record; repeating it without new evidence is out of scope.
- No vendor IPv6 module replacement, no physical `ipv6.ko` swap and no new ABI/consumer
  qualification were performed.

## Reasons

1. The single production ER-X is the only physical target. Replacing `ipv6.ko` changes the
   kernel's IPv6 core for every protocol, not just SRv6, and increases the shared-kernel
   blast radius.
2. The stock-core residual concerns the vendor `ipv6.ko`; a replacement would need its own
   full ABI, consumer, lifecycle, recovery and security qualification before it could be
   considered safer.
3. Strategy A has exact-candidate reproducibility, fresh lifecycle evidence and a bounded
   insertion-only path. Strategy B has no equivalent H2-ready artifact.
4. The vendor kernel lacks VRF and other networking features that a modern integrated
   implementation would assume; replacing the module does not by itself supply them.

## Elevation condition

Strategy B is elevated to the implementation track only if a demonstrated security or
correctness requirement cannot be met by Strategy A. No such requirement has been
demonstrated. Any future elevation requires a new ADR, a separate build/ABI/consumer
qualification and explicit authorization; it must not be inferred from this record.

## Non-claims

- The modern 6.8 native SRv6 reference is not a substitute for a hardened vendor
  `ipv6.ko` prototype.
- Strategy B remains explicitly unqualified.
- No production deployment, security waiver or binary package is created.
